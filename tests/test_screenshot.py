"""Tests for screenshot.capture.PlaywrightScreenshotEngine.

Playwright is fully mocked — no real browser is launched in this test
module (PRD roadmap requirement: "tests with mocked Playwright").
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from pytest_mock import MockerFixture

from config.settings import Settings
from domain.exceptions import ScreenshotError, SSRFBlockedError
from screenshot.capture import PlaywrightScreenshotEngine


@pytest.fixture
def fast_settings() -> Settings:
    """Settings tuned for fast, deterministic tests (no real sleeping)."""
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        google_places_api_key="key",
        anthropic_api_key="key",
        retry_attempts=2,
        retry_multiplier=0.001,
        retry_max_wait=0.01,
        request_timeout_seconds=5,
    )


def _mock_sync_playwright(mocker: MockerFixture) -> tuple[MagicMock, MagicMock, MagicMock]:
    """Patch sync_playwright() and return (page, browser, getaddrinfo) mocks."""
    mock_page = MagicMock()
    mock_browser = MagicMock()
    mock_browser.new_page.return_value = mock_page

    mock_playwright_instance = MagicMock()
    mock_playwright_instance.chromium.launch.return_value = mock_browser

    mock_context_manager = MagicMock()
    mock_context_manager.__enter__.return_value = mock_playwright_instance
    mock_context_manager.__exit__.return_value = False

    mocker.patch("screenshot.capture.sync_playwright", return_value=mock_context_manager)
    mock_getaddrinfo = mocker.patch(
        "screenshot.capture.socket.getaddrinfo",
        return_value=[(2, 1, 6, "", ("93.184.216.34", 0))],
    )

    return mock_page, mock_browser, mock_getaddrinfo


def test_capture_saves_screenshot_and_returns_path(
    fast_settings: Settings, mocker: MockerFixture, tmp_path: Path
) -> None:
    """A successful capture should call page.goto/screenshot and return the path."""
    mock_page, mock_browser, _ = _mock_sync_playwright(mocker)
    engine = PlaywrightScreenshotEngine(settings=fast_settings)
    output_path = tmp_path / "shots" / "biz.png"

    result = engine.capture("https://example.com", output_path)

    assert result == output_path
    mock_page.goto.assert_called_once()
    assert mock_page.goto.call_args.args[0] == "https://example.com"
    mock_page.screenshot.assert_called_once_with(path=str(output_path), full_page=True)
    mock_browser.close.assert_called_once()


def test_capture_creates_parent_directories(
    fast_settings: Settings, mocker: MockerFixture, tmp_path: Path
) -> None:
    """Nonexistent parent directories should be created before saving."""
    _mock_sync_playwright(mocker)
    engine = PlaywrightScreenshotEngine(settings=fast_settings)
    output_path = tmp_path / "nested" / "dirs" / "shot.png"

    engine.capture("https://example.com", output_path)

    assert output_path.parent.exists()


def test_capture_passes_configured_timeout_and_user_agent(
    fast_settings: Settings, mocker: MockerFixture, tmp_path: Path
) -> None:
    """goto() must use the configured timeout; new_page() must use the shared User-Agent."""
    mock_page, mock_browser, _ = _mock_sync_playwright(mocker)
    engine = PlaywrightScreenshotEngine(settings=fast_settings)

    engine.capture("https://example.com", tmp_path / "shot.png")

    assert (
        mock_page.goto.call_args.kwargs["timeout"] == fast_settings.request_timeout_seconds * 1000
    )
    new_page_kwargs = mock_browser.new_page.call_args.kwargs
    assert new_page_kwargs["user_agent"] == fast_settings.user_agent


def test_capture_closes_browser_even_on_failure(
    fast_settings: Settings, mocker: MockerFixture, tmp_path: Path
) -> None:
    """browser.close() must be called even if page.goto() raises."""
    mock_page, mock_browser, _ = _mock_sync_playwright(mocker)
    mock_page.goto.side_effect = PlaywrightError("navigation failed")
    engine = PlaywrightScreenshotEngine(settings=fast_settings)

    with pytest.raises(ScreenshotError):
        engine.capture("https://example.com", tmp_path / "shot.png")

    mock_browser.close.assert_called_once()


def test_capture_retries_on_timeout_then_succeeds(
    fast_settings: Settings, mocker: MockerFixture, tmp_path: Path
) -> None:
    """A PlaywrightTimeoutError on the first attempt should be retried."""
    mock_page, _mock_browser, _ = _mock_sync_playwright(mocker)
    mock_page.goto.side_effect = [PlaywrightTimeoutError("timed out"), None]
    engine = PlaywrightScreenshotEngine(settings=fast_settings)
    output_path = tmp_path / "shot.png"

    result = engine.capture("https://example.com", output_path)

    assert result == output_path
    assert mock_page.goto.call_count == 2


def test_capture_raises_screenshot_error_when_timeout_retries_exhausted(
    fast_settings: Settings, mocker: MockerFixture, tmp_path: Path
) -> None:
    """Persistent timeouts should raise ScreenshotError after retry_attempts tries."""
    mock_page, _mock_browser, _ = _mock_sync_playwright(mocker)
    mock_page.goto.side_effect = PlaywrightTimeoutError("timed out")
    engine = PlaywrightScreenshotEngine(settings=fast_settings)

    with pytest.raises(ScreenshotError):
        engine.capture("https://example.com", tmp_path / "shot.png")

    assert mock_page.goto.call_count == fast_settings.retry_attempts


def test_capture_does_not_retry_generic_playwright_error(
    fast_settings: Settings, mocker: MockerFixture, tmp_path: Path
) -> None:
    """A generic PlaywrightError (e.g. crash) should NOT be retried."""
    mock_page, _mock_browser, _ = _mock_sync_playwright(mocker)
    mock_page.goto.side_effect = PlaywrightError("renderer crashed")
    engine = PlaywrightScreenshotEngine(settings=fast_settings)

    with pytest.raises(ScreenshotError):
        engine.capture("https://example.com", tmp_path / "shot.png")

    mock_page.goto.assert_called_once()


# -- SSRF pre-check -----------------------------------------------------


@pytest.mark.parametrize("scheme", ["file", "ftp", "gopher", "data"])
def test_capture_rejects_non_http_schemes(
    fast_settings: Settings, mocker: MockerFixture, tmp_path: Path, scheme: str
) -> None:
    """Only http/https navigation targets are allowed."""
    mock_sync_playwright_patch = mocker.patch("screenshot.capture.sync_playwright")
    engine = PlaywrightScreenshotEngine(settings=fast_settings)

    with pytest.raises(SSRFBlockedError):
        engine.capture(f"{scheme}://example.com/payload", tmp_path / "shot.png")

    mock_sync_playwright_patch.assert_not_called()


@pytest.mark.parametrize(
    "blocked_ip",
    ["127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254"],
)
def test_capture_blocks_disallowed_ip_ranges(
    fast_settings: Settings, mocker: MockerFixture, tmp_path: Path, blocked_ip: str
) -> None:
    """A navigation target resolving to a blocked IP range must be rejected."""
    mock_sync_playwright_patch = mocker.patch("screenshot.capture.sync_playwright")
    mocker.patch(
        "screenshot.capture.socket.getaddrinfo",
        return_value=[(2, 1, 6, "", (blocked_ip, 0))],
    )
    engine = PlaywrightScreenshotEngine(settings=fast_settings)

    with pytest.raises(SSRFBlockedError):
        engine.capture("http://malicious.example.com", tmp_path / "shot.png")

    mock_sync_playwright_patch.assert_not_called()


def test_capture_raises_screenshot_error_on_dns_failure(
    fast_settings: Settings, mocker: MockerFixture, tmp_path: Path
) -> None:
    """A hostname that fails to resolve should raise ScreenshotError, not SSRFBlockedError."""
    import socket as real_socket

    mock_sync_playwright_patch = mocker.patch("screenshot.capture.sync_playwright")
    mocker.patch(
        "screenshot.capture.socket.getaddrinfo",
        side_effect=real_socket.gaierror("Name or service not known"),
    )
    engine = PlaywrightScreenshotEngine(settings=fast_settings)

    with pytest.raises(ScreenshotError):
        engine.capture("http://nonexistent.invalid", tmp_path / "shot.png")

    mock_sync_playwright_patch.assert_not_called()


# -- Phase 9 remediation: page.route() redirect-chain + sub-resource SSRF checks --
# PRODUCTION_READINESS.md Section 1/3 -- closes the ADR-0007 gap.


def test_route_handler_allows_safe_public_request(mocker: MockerFixture) -> None:
    """A request to a public IP should call route.continue_()."""
    from screenshot.capture import _route_handler

    mocker.patch(
        "screenshot.capture.socket.getaddrinfo",
        return_value=[(2, 1, 6, "", ("93.184.216.34", 0))],
    )
    mock_route = MagicMock()
    mock_route.request.url = "https://public.example.com/style.css"

    _route_handler(mock_route)

    mock_route.continue_.assert_called_once()
    mock_route.abort.assert_not_called()


@pytest.mark.parametrize(
    "blocked_ip",
    ["127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254"],
)
def test_route_handler_blocks_request_to_disallowed_ip(
    mocker: MockerFixture, blocked_ip: str
) -> None:
    """A sub-resource or redirect request resolving to a blocked IP must be aborted."""
    from screenshot.capture import _route_handler

    mocker.patch(
        "screenshot.capture.socket.getaddrinfo",
        return_value=[(2, 1, 6, "", (blocked_ip, 0))],
    )
    mock_route = MagicMock()
    mock_route.request.url = "https://malicious.example.com/redirect-target"

    _route_handler(mock_route)

    mock_route.abort.assert_called_once()
    mock_route.continue_.assert_not_called()


@pytest.mark.parametrize("scheme", ["file", "ftp", "gopher"])
def test_route_handler_blocks_disallowed_schemes(mocker: MockerFixture, scheme: str) -> None:
    """A request with a non-http(s), non-inline scheme must be aborted."""
    from screenshot.capture import _route_handler

    mock_getaddrinfo = mocker.patch("screenshot.capture.socket.getaddrinfo")
    mock_route = MagicMock()
    mock_route.request.url = f"{scheme}://internal.example/secret"

    _route_handler(mock_route)

    mock_route.abort.assert_called_once()
    mock_getaddrinfo.assert_not_called()  # blocked before any DNS lookup


@pytest.mark.parametrize("scheme", ["data", "blob", "about"])
def test_route_handler_allows_no_network_schemes(mocker: MockerFixture, scheme: str) -> None:
    """Inline/no-network schemes (data:, blob:, about:) should pass through without a DNS check."""
    from screenshot.capture import _route_handler

    mock_getaddrinfo = mocker.patch("screenshot.capture.socket.getaddrinfo")
    mock_route = MagicMock()
    mock_route.request.url = f"{scheme}:some-inline-content"

    _route_handler(mock_route)

    mock_route.continue_.assert_called_once()
    mock_getaddrinfo.assert_not_called()


def test_route_handler_blocks_on_dns_failure(mocker: MockerFixture) -> None:
    """A request whose host fails to resolve should be aborted, not silently allowed."""
    import socket as real_socket

    from screenshot.capture import _route_handler

    mocker.patch(
        "screenshot.capture.socket.getaddrinfo",
        side_effect=real_socket.gaierror("unresolvable"),
    )
    mock_route = MagicMock()
    mock_route.request.url = "https://nonexistent.invalid/thing"

    _route_handler(mock_route)

    mock_route.abort.assert_called_once()


def test_capture_registers_route_handler_on_page(
    fast_settings: Settings, mocker: MockerFixture, tmp_path: Path
) -> None:
    """capture() must register the SSRF route handler before navigating."""
    mock_page, _mock_browser, _ = _mock_sync_playwright(mocker)
    engine = PlaywrightScreenshotEngine(settings=fast_settings)

    engine.capture("https://example.com", tmp_path / "shot.png")

    mock_page.route.assert_called_once()
    route_args = mock_page.route.call_args.args
    assert route_args[0] == "**/*"

    from screenshot.capture import _route_handler

    assert route_args[1] is _route_handler
