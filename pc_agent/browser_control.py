"""Persistent visible browser session for the PC agent.
Runs Playwright on Windows with headless=False so the user can watch it work.
Kept alive across Telegram commands.
"""
import threading
import time

_lock   = threading.Lock()
_pw     = None
_browser = None
_page   = None
_thread  = None


def _ensure_browser():
    global _pw, _browser, _page
    if _browser is not None and _browser.is_connected():
        return _page
    from playwright.sync_api import sync_playwright
    _pw      = sync_playwright().start()
    _browser = _pw.chromium.launch(
        headless=False,
        args=["--start-maximized"],
        channel="chrome",   # uses installed Chrome; falls back to bundled Chromium
    )
    ctx   = _browser.new_context(viewport=None)
    _page = ctx.new_page()
    return _page


def run(action: str, **kwargs) -> str:
    with _lock:
        try:
            page = _ensure_browser()
        except Exception as e:
            return f"Browser failed to open: {e}. Run: pip install playwright && playwright install chromium"

        try:
            if action == "go_to":
                url = kwargs.get("url", "")
                if not url.startswith("http"):
                    url = "https://" + url
                page.goto(url, timeout=20000)
                return f"Opened: {page.url}"

            elif action == "search":
                q = kwargs.get("query", "")
                page.goto(f"https://www.google.com/search?q={q}", timeout=15000)
                return f"Searched for: {q}"

            elif action == "click":
                text = kwargs.get("text", "")
                sel  = kwargs.get("selector", "")
                if text:
                    page.get_by_text(text, exact=False).first.click(timeout=8000)
                    return f"Clicked: {text}"
                elif sel:
                    page.click(sel, timeout=8000)
                    return f"Clicked selector: {sel}"
                return "Provide text or selector"

            elif action == "type":
                sel  = kwargs.get("selector", "")
                text = kwargs.get("text", "")
                if sel:
                    page.fill(sel, text)
                else:
                    page.keyboard.type(text)
                return f"Typed: {text[:40]}"

            elif action == "press":
                key = kwargs.get("key", "Enter")
                page.keyboard.press(key)
                return f"Pressed: {key}"

            elif action == "scroll":
                direction = kwargs.get("direction", "down")
                dy = 600 if direction == "down" else -600
                page.mouse.wheel(0, dy)
                return f"Scrolled {direction}"

            elif action == "get_text":
                text = page.inner_text("body")[:3000]
                return f"Page text:\n{text}"

            elif action == "screenshot":
                import tempfile, os
                path = os.path.join(tempfile.gettempdir(), "jarvis_browser.png")
                page.screenshot(path=path)
                return f"__SCREENSHOT__{path}"

            elif action == "title":
                return f"Page: {page.title()} — {page.url}"

            elif action == "back":
                page.go_back(); return "Went back"

            elif action == "forward":
                page.go_forward(); return "Went forward"

            elif action == "refresh":
                page.reload(); return "Refreshed"

            elif action == "close":
                _browser.close(); return "Browser closed"

            elif action == "new_tab":
                url = kwargs.get("url", "")
                ctx = _browser.new_context()
                p2  = ctx.new_page()
                if url: p2.goto(url)
                return f"New tab: {url or 'blank'}"

            else:
                return f"Unknown browser action: {action}"

        except Exception as e:
            return f"Browser error ({action}): {e}"
