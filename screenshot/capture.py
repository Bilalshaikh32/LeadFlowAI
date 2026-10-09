"""Playwright-based screenshot engine (sync API per ADR-0002).

Launches a fresh headless Chromium browser per call (no shared/persistent
browser state), so this class is safe to invoke concurrently from
multiple `ThreadPoolExecutor` worker threads — the pool itself lives in
`app.py` (Phase 8, per ADR-0002); this module just needs to be a safe,
stateless-per-call unit of work for that pool.

SECURITY NOTE (see ADR-0007, updated by Phase 9 remediation per
PRODUCTION_READINESS.md Section 1/3, and CORRECTED by a Phase 9
verification pass — see the note below before trusting the earlier
claim): Playwright's browser makes its own network requests, entirely
outside `scraper/fetcher.py`'s SSRF protection. This module
re-implements the scheme + DNS/IP-range check (duplicated logic, not a
cross-module import — `screenshot/` and `scraper/` are siblings and may
not import each other per the architecture rules). Every request the
browser makes during the page's lifetime — the main navigation, every
redirect hop, and every sub-resource (images, scripts, XHR/fetch,
fonts) — is intercepted via Playwright's `page.route()` API, and its
*declared target hostname* is validated the same way before being
allowed to proceed.

WHAT THIS ACTUALLY CLOSES vs. DOES NOT CLOSE (corrected wording,
verification pass): this closes the case where a redirect or
sub-resource points at a *different, declared* malicious
hostname/IP — that target is resolved and checked by our own Python
code (`socket.getaddrinfo`) before Chromium is ever told to proceed, so
an attacker redirecting to `http://internal-service.local/` (or loading
a sub-resource from it) is correctly blocked. **This does NOT close true
DNS-rebinding**: our Python-side check resolves the hostname once, but
Chromium — a separate OS process with its own network stack — performs
its OWN independent DNS resolution when it actually connects, moments
later. There is no mechanism analogous to `scraper/fetcher.py`'s
`_dns_pin` here, because Playwright's `route.continue_()` API does not
offer a safe way to pin a browser-level TCP connection to a specific IP
without either breaking TLS certificate validation (if the URL's host
were naively swapped for an IP) or requiring a materially riskier
implementation not attempted here. If a hostname resolves safely when
our Python code checks it, but an attacker's DNS server flips the answer
to a malicious IP by the time Chromium connects (a short-TTL
DNS-rebinding attack against the *same, already-validated* hostname),
that connection would NOT be caught by this mechanism. This residual gap
is real and unresolved — see PRODUCTION_READINESS.md and the Phase 9
Remediation Acceptance Report for the full, current risk assessment.
"""

from __future__ import annotations

import ipaddress
import socket
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Route, ViewportSize, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from config.logging_config import get_logger
from config.retry import build_retryer
from config.settings import Settings, get_settings
from domain.exceptions import ScreenshotError, SSRFBlockedError
from screenshot.base import BaseScreenshotEngine

logger = get_logger(__name__)

_ALLOWED_SCHEMES = {"http", "https"}
_DEFAULT_VIEWPORT: ViewportSize = {"width": 1280, "height": 800}
# Schemes Playwright/Chromium may request internally that carry no SSRF
# risk (no real network I/O involved) -- always allowed through the
# route handler without a DNS/IP check.
_NO_NETWORK_SCHEMES = {"data", "blob", "about", "chrome-error", "chrome-extension"}


def _is_blocked_ip(ip_str: str) -> bool:
    """Check whether a resolved IP address falls in a disallowed range.

    Duplicated from `scraper/fetcher.py` by design — see module docstring
    and ADR-0007 for why this can't be a shared cross-module import.

    Args:
        ip_str: A resolved IPv4 or IPv6 address string.

    Returns:
        True if the IP is loopback, private, link-local, multicast,
        reserved, or unspecified.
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


def _is_request_safe(request_url: str) -> bool:
    """Validate a single request URL's scheme and resolved IP.

    Shared by the pre-navigation fast-fail check and the per-request
    route handler below, so both use identical logic (Phase 9
    remediation).

    Args:
        request_url: The URL of the request being considered.

    Returns:
        True if the request should be allowed to proceed.
    """
    parsed = urlparse(request_url)
    scheme = parsed.scheme.lower()
    if scheme in _NO_NETWORK_SCHEMES:
        return True
    if scheme not in _ALLOWED_SCHEMES:
        logger.warning(
            "screenshot_request_blocked_scheme",
            extra={"url": request_url, "scheme": scheme},
        )
        return False
    if not parsed.hostname:
        return False

    try:
        addr_info = socket.getaddrinfo(parsed.hostname, None)
    except socket.gaierror:
        logger.warning("screenshot_request_dns_failed", extra={"url": request_url})
        return False

    resolved_ips = {str(info[4][0]) for info in addr_info}
    if any(_is_blocked_ip(ip) for ip in resolved_ips):
        logger.warning(
            "screenshot_request_blocked_ip",
            extra={"url": request_url, "host": parsed.hostname},
        )
        return False

    return True


def _validate_url_safety(url: str) -> None:
    """Validate scheme and resolved IP of the initial navigation target.

    A fast pre-check before even launching a browser, so an obviously
    blocked URL never pays the cost of a Chromium launch. The
    `page.route()` handler installed in `capture()` re-validates this
    same URL (and everything else the page requests) again during actual
    navigation — this function is a fast-fail optimization, not the only
    line of defense (Phase 9 remediation; previously it was the *only*
    check, see module docstring).

    Args:
        url: The URL Playwright is about to navigate to.

    Raises:
        SSRFBlockedError: If the scheme is disallowed or any resolved IP
            is in a blocked range.
        ScreenshotError: If DNS resolution fails entirely.
    """
    parsed = urlparse(url)
    if parsed.scheme.lower() not in _ALLOWED_SCHEMES:
        raise SSRFBlockedError(f"Blocked screenshot URL with disallowed scheme: {url!r}")
    if not parsed.hostname:
        raise SSRFBlockedError(f"Screenshot URL has no resolvable host: {url!r}")

    try:
        addr_info = socket.getaddrinfo(parsed.hostname, None)
    except socket.gaierror as exc:
        raise ScreenshotError(
            f"DNS resolution failed for screenshot host {parsed.hostname!r}: {exc}"
        ) from exc

    resolved_ips = {str(info[4][0]) for info in addr_info}
    blocked = [ip for ip in resolved_ips if _is_blocked_ip(ip)]
    if blocked:
        raise SSRFBlockedError(
            f"Blocked screenshot host {parsed.hostname!r}: resolves to disallowed IP(s) {blocked}"
        )


def _route_handler(route: Route) -> None:
    """Playwright request-interception handler (Phase 9 remediation).

    Registered via `page.route("**/*", _route_handler)` in `capture()`,
    this runs for EVERY request the page makes for its entire lifetime —
    the main navigation, every redirect hop, and every sub-resource
    (images, scripts, XHR/fetch, fonts). This closes the redirect/sub-
    resource-to-a-different-declared-target gap ADR-0007 originally
    accepted as a limitation. It does NOT close true DNS-rebinding
    against an already-validated hostname (Chromium performs its own
    independent DNS resolution when actually connecting) — see the
    module docstring's SECURITY NOTE for the precise, verified scope.

    Args:
        route: The Playwright `Route` object for the intercepted request.
    """
    if _is_request_safe(route.request.url):
        route.continue_()
    else:
        route.abort()


def _is_retryable_error(exc: BaseException) -> bool:
    """Only navigation timeouts are treated as transient/retryable.

    A generic PlaywrightError (e.g. a JS crash, unsupported content) is
    not retried, since retrying it is unlikely to succeed and wastes time
    in a batch run.

    Args:
        exc: The exception raised by the failed capture attempt.

    Returns:
        True if the capture should be retried.
    """
    return isinstance(exc, PlaywrightTimeoutError)


class PlaywrightScreenshotEngine(BaseScreenshotEngine):
    """Captures full-page screenshots using Playwright's sync Chromium API."""

    def __init__(self, settings: Settings | None = None) -> None:
        """Initialize the engine.

        Args:
            settings: Validated application settings. Defaults to
                `get_settings()` if not provided.
        """
        self._settings = settings or get_settings()

    def capture(self, url: str, output_path: Path) -> Path | None:
        """Capture a full-page PNG screenshot of `url`.

        Args:
            url: The URL to screenshot.
            output_path: Where to save the PNG screenshot. Parent
                directories are created if they don't exist.

        Returns:
            `output_path` on success.

        Raises:
            SSRFBlockedError: If the initial URL's scheme or resolved IP
                is disallowed (fast pre-check, before a browser launches).
                Redirects/sub-resources pointing at a different,
                declared malicious host are also blocked via the
                `page.route()` handler, but surface as a
                `ScreenshotError` (navigation failure), not this
                exception directly -- Playwright reports a
                routed-and-aborted request as a failed navigation.
                NOTE: this does not protect against true DNS-rebinding
                against an already-validated hostname -- see the module
                docstring's SECURITY NOTE for the precise, verified
                scope of this protection.
            ScreenshotError: If DNS resolution fails, the page times out
                (after retries), fails to load (including because a
                request was blocked by the route handler), or the
                screenshot cannot be saved.
        """
        _validate_url_safety(url)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        def _do_capture() -> Path:
            timeout_ms = self._settings.request_timeout_seconds * 1000
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                try:
                    page = browser.new_page(
                        viewport=_DEFAULT_VIEWPORT,
                        user_agent=self._settings.user_agent,
                    )
                    page.route("**/*", _route_handler)
                    page.goto(url, timeout=timeout_ms, wait_until="load")
                    page.screenshot(path=str(output_path), full_page=True)
                finally:
                    browser.close()
            return output_path

        try:
            result: Path = build_retryer(self._settings, _is_retryable_error)(_do_capture)
        except PlaywrightTimeoutError as exc:
            logger.error("screenshot_timeout", extra={"url": url})
            raise ScreenshotError(f"Timed out capturing screenshot of {url!r}: {exc}") from exc
        except PlaywrightError as exc:
            logger.error("screenshot_playwright_error", extra={"url": url})
            raise ScreenshotError(f"Failed to capture screenshot of {url!r}: {exc}") from exc
        except OSError as exc:
            logger.error(
                "screenshot_save_error",
                extra={"url": url, "output_path": str(output_path)},
            )
            raise ScreenshotError(f"Could not save screenshot to {output_path!r}: {exc}") from exc

        logger.info("screenshot_captured", extra={"url": url, "output_path": str(output_path)})
        return result
