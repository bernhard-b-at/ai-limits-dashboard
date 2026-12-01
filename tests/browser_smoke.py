"""Browser compatibility checks for Chromium and WebKit."""

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def smoke_test(browser_type, base):
    with browser_type.launch() as browser:
        page = browser.new_page(locale="zh-TW", viewport={"width": 768, "height": 1024}, has_touch=True)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base + "/leitstand")
        expect(page.locator("html")).to_have_attribute("lang", "zh-Hant")
        picker = page.locator("#languagePicker")
        expect(picker.locator("option")).to_have_count(23)
        for code, direction, label in (
            ("es", "ltr", "Ajustes"), ("ja", "ltr", "設定"), ("ar", "rtl", "الإعدادات"),
        ):
            picker.select_option(code)
            expect(page.locator("html")).to_have_attribute("dir", direction)
            expect(page.get_by_role("link", name=label, exact=True).first).to_be_visible()
            expect(picker).to_be_enabled()
            assert page.request.get(base + "/api/state").json()["config"]["language"] == code
        page.goto(base + "/settings")
        expect(page.locator("html")).to_have_attribute("lang", "ar")
        expect(page.locator("#providerSettings input")).to_have_count(6)
        manifest = page.request.get(base + "/manifest.json").json()
        assert manifest["display"] == "standalone" and manifest["start_url"] == "/leitstand"
        assert not errors, errors
        print(f"{browser_type.name}: UI, persisted locale, RTL and standalone manifest passed")


def main():
    with tempfile.TemporaryDirectory() as folder:
        data = Path(folder) / "monitor"
        env = {key: val for key, val in os.environ.items()
               if not key.startswith("AI_LIMITS_") and key != "MAC_UPSTREAM_URL"}
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        env.update(AI_LIMITS_DATA_DIR=str(data), AI_LIMITS_PORT=str(port), AI_LIMITS_CLAUDE_SESSIONS="0")
        server = subprocess.Popen([sys.executable, "-B", "mac_server.py"], cwd=ROOT, env=env)
        base = f"http://127.0.0.1:{port}"
        try:
            deadline = time.monotonic() + 15
            while True:
                try:
                    with urlopen(base + "/api/state", timeout=1) as response:
                        assert json.load(response)["config"]["language"] == "auto"
                    break
                except OSError:
                    if server.poll() is not None or time.monotonic() >= deadline:
                        raise
                    time.sleep(0.1)
            with sync_playwright() as playwright:
                smoke_test(playwright.chromium, base)
                with urlopen(base + "/api/state", timeout=1) as response:
                    state = json.load(response)
                assert state["config"]["language"] == "ar"
                request = playwright.request.new_context(base_url=base)
                try:
                    assert request.post("/api/config", data={"language": "auto"}).ok
                finally:
                    request.dispose()
                smoke_test(playwright.webkit, base)
        finally:
            server.terminate()
            server.wait(timeout=8)


if __name__ == "__main__":
    main()
