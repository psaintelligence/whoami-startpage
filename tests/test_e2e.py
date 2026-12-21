"""End-to-end headless browser smoke tests (opt-in via `pytest -m e2e` / `make test-e2e`)."""

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Generator
from pathlib import Path

import pytest


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _launch_chrome(playwright):
    try:
        return playwright.chromium.launch(channel="chrome", headless=True)
    except Exception:
        return playwright.chromium.launch(headless=True)


@pytest.fixture
def live_server(tmp_path: Path) -> Generator[tuple[str, Path]]:
    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    env = os.environ.copy()
    env.update(
        {
            "STATE_DIR": str(tmp_path),
            "STATE_ENABLED": "true",
            "HLID_SECRET": "e2e-test-secret-at-least-16-chars",
            "ALLOWED_HOSTS": "127.0.0.1,localhost",
            "IPINFO_TOKEN": "",
        }
    )
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        ready = False
        for _ in range(40):
            try:
                with urllib.request.urlopen(f"{base_url}/healthz", timeout=1) as resp:
                    if resp.status == 200:
                        ready = True
                        break
            except Exception:
                time.sleep(0.1)
        assert ready, "Uvicorn test server did not become ready"
        yield base_url, tmp_path
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.mark.e2e
def test_e2e_dashboard_batching_and_export(live_server: tuple[str, Path]) -> None:
    """Verify full client rendering, batched /api/receive, and JSON export offline."""
    from playwright.sync_api import sync_playwright  # pyright: ignore[reportMissingImports]

    base_url, state_dir = live_server

    with sync_playwright() as p:
        browser = _launch_chrome(p)
        context = browser.new_context(permissions=["clipboard-read", "clipboard-write"])
        page = context.new_page()

        page_errors: list[str] = []
        receive_calls: list[dict[str, object]] = []

        page.on("pageerror", lambda err: page_errors.append(str(err)))
        page.on(
            "request",
            lambda req: (
                receive_calls.append(json.loads(req.post_data or "{}"))
                if req.method == "POST" and req.url.endswith("/api/receive")
                else None
            ),
        )

        # Abort external HTTPS probes so all 16 login targets resolve deterministically offline
        page.route("https://**/*", lambda route: route.abort())

        page.goto(base_url, wait_until="domcontentloaded")
        page.wait_for_function(
            "() => document.querySelectorAll('.skeleton').length === 0",
            timeout=15000,
        )
        page.wait_for_timeout(300)

        assert page_errors == [], f"Uncaught page errors: {page_errors}"

        summary_text = page.locator("#summary-card").inner_text()
        for label in ("FOOTPRINT", "LOCATION", "IP INTEL", "AUTOMATION", "STORAGE", "OPSEC LEAKS", "XS-LEAKS"):
            assert label in summary_text.upper(), f"Missing summary row {label}"

        leaks_text = page.locator("#leaks-card").inner_text()
        for label in ("WEBRTC", "WEBGL", "CANVAS", "AUDIO", "FONTS", "STORAGE QUOTA", "UA CONSISTENCY", "TZ VS GEOIP"):
            assert label in leaks_text.upper(), f"Missing leak check row {label}"

        xsleak_text = page.locator("#xsleak-grid").inner_text()
        assert xsleak_text.upper().count("NO LEAK") == 7, f"Expected 7 No Leak badges, got: {xsleak_text!r}"

        assert len(receive_calls) == 1, f"Expected 1 batched /api/receive call, got {len(receive_calls)}"
        assert receive_calls[0].get("type") == "batch"

        # Verify only the Copy button exists and copies the full JSON report
        assert page.locator("#btn-export-json").count() == 0
        copy_btn = page.locator("#btn-copy-json")
        assert copy_btn.inner_text().strip() == "Copy"
        copy_btn.click()
        page.wait_for_timeout(100)
        copied_text = page.evaluate("() => navigator.clipboard.readText()")
        report = json.loads(copied_text)
        for key in (
            "phase1",
            "browser_observables",
            "privacy_signals",
            "storage_counters",
            "thumbmark",
            "leak_checks",
            "xsleak_exposures",
        ):
            assert key in report, f"Missing copied report key: {key}"

        # Verify persisted batch record under STATE_DIR
        fp_files = list((state_dir / "cookie").rglob("fingerprints.json"))
        assert len(fp_files) == 1
        fp_records = json.loads(fp_files[0].read_text(encoding="utf-8"))
        assert fp_records[-1]["type"] == "batch"

        browser.close()


@pytest.mark.e2e
def test_e2e_etag_cache_revalidation(live_server: tuple[str, Path]) -> None:
    """Verify /api/probe/etag flips from New to Returning across visits without route interception."""
    from playwright.sync_api import sync_playwright  # pyright: ignore[reportMissingImports]

    base_url, _ = live_server

    with sync_playwright() as p:
        browser = _launch_chrome(p)
        # Do NOT call page.route() here — Playwright route interception disables Chrome's HTTP cache.
        context = browser.new_context()
        page = context.new_page()

        page.goto(base_url, wait_until="domcontentloaded")
        page.wait_for_function(
            "() => document.getElementById('storage-card')?.innerText.includes('New')",
            timeout=10000,
        )

        page.goto(base_url, wait_until="domcontentloaded")
        page.wait_for_function(
            "() => document.getElementById('storage-card')?.innerText.includes('Returning')",
            timeout=10000,
        )

        browser.close()
