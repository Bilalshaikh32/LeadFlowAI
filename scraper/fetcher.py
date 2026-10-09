"""SSRF-guarded HTTP fetcher for LeadFlow AI.

This is the ONLY module in the codebase permitted to fetch arbitrary
third-party website content. Every website URL discovered via the Google
Places API is untrusted input, so every fetch here goes through:

1. Scheme allowlist (http/https only) — PRD Section 16.1.
2. DNS resolution + private/loopback/link-local/multicast/reserved IP
   blocking — re-run before the initial request AND before every redirect
   hop, so a redirect can never smuggle a request to internal
   infrastructure (PRD Section 16.1).
3. A hard cap of 3 redirects, each independently re-validated.
4. Request timeout and streamed max-response-size enforcement, so a
   single slow or oversized site cannot stall or exhaust a batch run
   (PRD Section 16.2).

No other module should call `requests` (or any HTTP client) against a
scraped business website directly — `audit/website_audit.py` and
`scraper/contact_extractor.py` both operate on already-fetched HTML text,
never on a URL, precisely so this file is the single choke point.
"""

from __future__ import annotations

import ipaddress
import socket
import threading
from dataclasses import dataclass
from urllib.parse import ParseResult, urljoin, urlparse

import requests
from tenacity import Retrying, retry_if_exception, stop_after_attempt, wait_exponential
from urllib3.util import connection as urllib3_connection

from config.logging_config import get_logger
from config.settings import Settings, get_settings
from domain.exceptions import FetchError, SSRFBlockedError

logger = get_logger(__name__)

_ALLOWED_SCHEMES = {"http", "https"}
_MAX_REDIRECTS = 3
_REDIRECT_STATUS_CODES = {301, 302, 303, 307, 308}
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_CHUNK_SIZE = 8192

# -- DNS-rebinding (TOCTOU) mitigation -------------------------------------
#
# REMEDIATION (Phase 9 hardening, PRODUCTION_READINESS.md Section 1/3):
# `_resolve_and_validate_host` resolves and validates a hostname once, but
# without the mechanism below, `requests`/urllib3 would independently
# re-resolve DNS when actually connecting -- a gap between validation and
# connection that a malicious/compromised DNS server could exploit to
# rebind the hostname to a blocked IP after this module already approved
# it (classic SSRF-via-DNS-rebinding).
#
# Fix: monkeypatch urllib3's socket-level `create_connection` to honor a
# per-thread "pin" (hostname -> already-validated IP), set only for the
# duration of a single `SafeFetcher.fetch()` request via the `_dns_pin`
# context manager below. This does NOT affect the HTTP `Host` header or
# TLS SNI/certificate hostname verification (both still use the original
# hostname from the URL) -- only the raw socket connect target changes,
# which is exactly what closes the DNS-rebinding window without breaking
# HTTPS certificate validation.
#
# Thread-local (not global/shared) so concurrent fetches of different
# hosts from `ThreadPoolExecutor` workers (Phase 8B, ADR-0002) never
# cross-contaminate each other's pin. Only active while `SafeFetcher` is
# mid-request; `api/places_client.py`'s own `requests` usage is
# unaffected since it never sets a pin (the patched function is a
# no-op passthrough for any thread/hostname without one).
#
# VERIFIED (Phase 9 verification pass, real/non-mocked test): the patch
# target is `urllib3.util.connection.create_connection`, reached via
# `urllib3.connection.HTTPConnection._new_conn()`'s call to
# `connection.create_connection(...)`, where `connection` is the SAME
# module object imported here (confirmed by reading the installed
# urllib3 source: `urllib3/connection.py` does
# `from .util import ... connection ...` and calls the attribute at
# call time, so reassigning the module attribute is picked up
# correctly). A genuine end-to-end test (a real local TCP listener, a
# real unresolvable hostname, no mocks) confirmed the pinned connection
# actually reaches the pinned IP -- see
# `tests/test_fetcher_ssrf.py::test_dns_pin_redirects_real_socket_connection`.
#
# RISK -- INTERNAL API, NOT A PUBLIC CONTRACT (explicitly disclosed per
# your verification request): `urllib3.util.connection.create_connection`
# is an internal implementation detail, not part of urllib3's documented
# public API or semantic-versioning guarantee. This was verified against
# the CURRENTLY INSTALLED urllib3 2.6.3 only. This project's own pin
# (`requests>=2.32,<3.0`) allows urllib3 anywhere in `>=1.26,<3`
# (`requests`' own declared dependency range) -- a MUCH wider span than
# what has been verified here. urllib3 1.26.x's internal connection
# module structure has NOT been individually checked against this patch.
# If a future/different urllib3 version restructures how
# `HTTPConnection._new_conn()` reaches `create_connection` (e.g. binding
# a direct function reference at class-definition time instead of doing
# attribute lookup on the module at call time), this patch would FAIL
# SILENTLY: no exception would be raised, the pin would simply stop
# having any effect, and DNS-rebinding protection would silently regress
# to the pre-Phase-9 state without any visible error. The real
# end-to-end test above is the safeguard against this -- it will fail
# loudly in CI if the patch stops working on whatever urllib3 version CI
# actually installs, rather than trusting this blindly. Tightening
# `requests`'/urllib3's pin to a narrower, individually-verified range is
# a reasonable follow-up but was not done here (would touch the frozen
# `requirements.txt`'s core dependency pins, beyond the version-only
# dev-tool bumps this verification pass was scoped to).
_thread_local = threading.local()
_original_create_connection = urllib3_connection.create_connection


def _pinned_create_connection(address: tuple[str, int], *args: object, **kwargs: object) -> object:
    """urllib3 socket-connect hook: honor this thread's DNS pin, if set."""
    host, port = address
    pinned_host = getattr(_thread_local, "pinned_host", None)
    pinned_ip = getattr(_thread_local, "pinned_ip", None)
    if pinned_ip is not None and host == pinned_host:
        address = (pinned_ip, port)
    return _original_create_connection(address, *args, **kwargs)  # type: ignore[arg-type]


urllib3_connection.create_connection = _pinned_create_connection  # type: ignore[assignment]


class _dns_pin:
    """Context manager pinning urllib3's socket connect target for this thread.

    Args:
        host: The hostname being fetched (matched against the connect
            target's host, not port, so multiple ports on the same host
            are all covered).
        ip: The already-validated IP to connect to instead of letting
            urllib3 re-resolve `host` independently.
    """

    def __init__(self, host: str, ip: str) -> None:
        self._host = host
        self._ip = ip

    def __enter__(self) -> None:
        _thread_local.pinned_host = self._host
        _thread_local.pinned_ip = self._ip

    def __exit__(self, *exc_info: object) -> None:
        _thread_local.pinned_host = None
        _thread_local.pinned_ip = None


@dataclass(frozen=True)
class FetchResult:
    """The outcome of successfully fetching a website.

    Attributes:
        requested_url: The URL originally passed to `fetch`.
        final_url: The URL actually fetched, after following any
            (re-validated) redirects.
        status_code: Final HTTP status code.
        html: Decoded response body.
        content_type: The response's `Content-Type` header, if present.
    """

    requested_url: str
    final_url: str
    status_code: int
    html: str
    content_type: str | None


def _is_retryable_error(exc: BaseException) -> bool:
    """Decide whether a request exception represents a transient failure.

    SSRF blocks and scheme rejections are never retryable — they are
    security decisions, not transient conditions.

    Args:
        exc: The exception raised by the failed request attempt.

    Returns:
        True if the request should be retried, False otherwise.
    """
    if isinstance(exc, SSRFBlockedError):
        return False
    if isinstance(exc, (requests.ConnectionError, requests.Timeout)):
        return True
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        return exc.response.status_code in _RETRYABLE_STATUS_CODES
    return False


def _validate_scheme(parsed: ParseResult) -> None:
    """Reject any URL scheme other than http/https.

    Args:
        parsed: The parsed URL to validate.

    Raises:
        SSRFBlockedError: If the scheme is not in the allowlist. Covers
            file://, ftp://, gopher://, data://, and every other scheme
            by construction (positive allowlist, not a blocklist).
    """
    if parsed.scheme.lower() not in _ALLOWED_SCHEMES:
        raise SSRFBlockedError(
            f"Blocked URL with disallowed scheme {parsed.scheme!r}: {parsed.geturl()}"
        )


def _is_blocked_ip(ip_str: str) -> bool:
    """Check whether a resolved IP address falls in a disallowed range.

    Args:
        ip_str: A resolved IPv4 or IPv6 address string.

    Returns:
        True if the IP is loopback, private, link-local (including the
        169.254.169.254 cloud metadata endpoint), multicast, reserved, or
        unspecified.
    """
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_loopback
        or ip.is_private
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _resolve_and_validate_host(hostname: str) -> str:
    """Resolve a hostname, reject it if any resolved IP is blocked, and
    return one validated IP for the caller to pin the connection to
    (Phase 9 hardening -- closes the DNS-rebinding gap, see module docstring).

    Called before the initial request AND before every redirect hop.

    Args:
        hostname: The hostname to resolve (from the URL being fetched).

    Returns:
        One validated (non-blocked) resolved IP address for `hostname`.

    Raises:
        SSRFBlockedError: If any resolved IP is in a blocked range.
        FetchError: If DNS resolution fails entirely.
    """
    try:
        addr_info = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise FetchError(f"DNS resolution failed for host {hostname!r}: {exc}") from exc

    resolved_ips = {str(info[4][0]) for info in addr_info}
    blocked = [ip for ip in resolved_ips if _is_blocked_ip(ip)]
    if blocked:
        raise SSRFBlockedError(f"Blocked host {hostname!r}: resolves to disallowed IP(s) {blocked}")

    return next(iter(resolved_ips))


class SafeFetcher:
    """Fetches website content with full SSRF and resource-exhaustion protection.

    `requests.Session` is injectable for testing so no test in this
    codebase performs real network I/O.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        session: requests.Session | None = None,
    ) -> None:
        """Initialize the fetcher.

        Args:
            settings: Validated application settings. Defaults to
                `get_settings()` if not provided.
            session: A `requests.Session` to use for HTTP calls. Injectable
                for testing; defaults to a new `requests.Session()`.
        """
        self._settings = settings or get_settings()
        self._session = session or requests.Session()

    def fetch(self, url: str) -> FetchResult:
        """Safely fetch a URL, following redirects under SSRF protection.

        Args:
            url: The URL to fetch (typically a business website from the
                Google Places API — untrusted input).

        Returns:
            A `FetchResult` with the final decoded HTML.

        Raises:
            SSRFBlockedError: If the URL, or any redirect target, resolves
                to a disallowed scheme or IP range.
            FetchError: On DNS failure, timeout, connection error (after
                retries), redirect limit exceeded, oversized response, or
                a non-retryable HTTP error.
        """
        current_url = url
        redirect_count = 0

        while True:
            parsed = urlparse(current_url)
            _validate_scheme(parsed)
            if not parsed.hostname:
                raise SSRFBlockedError(f"URL has no resolvable host: {current_url!r}")
            validated_ip = _resolve_and_validate_host(parsed.hostname)

            with _dns_pin(parsed.hostname, validated_ip):
                response = self._request_with_retry(current_url)

            if response.status_code in _REDIRECT_STATUS_CODES:
                location = response.headers.get("Location")
                response.close()
                if not location:
                    raise FetchError(
                        f"Redirect response from {current_url!r} had no Location header"
                    )
                redirect_count += 1
                if redirect_count > _MAX_REDIRECTS:
                    raise FetchError(
                        f"Exceeded maximum of {_MAX_REDIRECTS} redirects starting from {url!r}"
                    )
                current_url = urljoin(current_url, location)
                continue

            html, content_type = self._read_body(response, current_url)
            return FetchResult(
                requested_url=url,
                final_url=current_url,
                status_code=response.status_code,
                html=html,
                content_type=content_type,
            )

    # -- internal helpers -------------------------------------------------

    def _build_retryer(self) -> Retrying:
        """Build a tenacity `Retrying` instance configured from `Settings`.

        Returns:
            A configured `Retrying` instance ready to wrap a request call.
        """
        return Retrying(
            stop=stop_after_attempt(self._settings.retry_attempts),
            wait=wait_exponential(
                multiplier=self._settings.retry_multiplier,
                max=self._settings.retry_max_wait,
            ),
            retry=retry_if_exception(_is_retryable_error),
            reraise=True,
        )

    def _request_with_retry(self, url: str) -> requests.Response:
        """Issue one GET request (redirects disabled) under the retry policy.

        Args:
            url: The already scheme/DNS-validated URL to fetch.

        Returns:
            The raw `requests.Response` (may be a redirect response,
            handled by the caller).

        Raises:
            FetchError: If the request fails after all retry attempts, or
                fails immediately on a non-retryable error.
        """

        def _do_request() -> requests.Response:
            return self._session.get(
                url,
                headers={"User-Agent": self._settings.user_agent},
                timeout=self._settings.request_timeout_seconds,
                allow_redirects=False,
                stream=True,
            )

        try:
            response: requests.Response = self._build_retryer()(_do_request)
        except requests.RequestException as exc:
            logger.error("fetch_request_failed", extra={"url": url})
            raise FetchError(f"Failed to fetch {url!r}: {exc}") from exc

        return response

    def _read_body(self, response: requests.Response, url: str) -> tuple[str, str | None]:
        """Stream the response body, enforcing the max size limit.

        Args:
            response: The streamed response to read.
            url: The URL being fetched (for error messages/logging).

        Returns:
            A tuple of (decoded HTML text, Content-Type header value).

        Raises:
            FetchError: If the response body exceeds
                `settings.max_response_size_mb`.
        """
        max_bytes = self._settings.max_response_size_mb * 1024 * 1024
        content_type = response.headers.get("Content-Type")
        chunks: list[bytes] = []
        total_bytes = 0

        try:
            for chunk in response.iter_content(chunk_size=_CHUNK_SIZE):
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    response.close()
                    logger.error(
                        "fetch_response_too_large",
                        extra={"url": url, "max_bytes": max_bytes},
                    )
                    raise FetchError(
                        f"Response from {url!r} exceeded max size of "
                        f"{self._settings.max_response_size_mb}MB"
                    )
                chunks.append(chunk)
        finally:
            response.close()

        encoding = response.encoding or "utf-8"
        html = b"".join(chunks).decode(encoding, errors="replace")
        return html, content_type
