"""Playwright browser controller. Gemini plans the actions as a JSON list."""
import json

from playwright.async_api import async_playwright, Browser, Page, Playwright

from clients import llm
from config import settings

BROWSER_SYSTEM_PROMPT = """You control a web browser via Playwright. Given an instruction, return a JSON array of actions.

Actions:
- {"type": "navigate", "url": str}
- {"type": "click", "selector": str}
- {"type": "type", "selector": str, "text": str}
- {"type": "wait", "ms": int}
- {"type": "screenshot"}
- {"type": "extract", "selector": str, "description": str}
- {"type": "scroll", "direction": "up" | "down", "amount": int}
- {"type": "press", "key": str}

Return ONLY the JSON array. No markdown, no explanation."""


class BrowserAgent:

    def __init__(self):
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self.page: Page | None = None

    async def start(self, headless: bool | None = None) -> None:
        if headless is None:
            headless = settings.browser_headless
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(
            headless=headless, args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        self.page = await self._browser.new_page()
        await self.page.set_viewport_size({"width": 1280, "height": 900})

    async def search(self, query: str) -> list[dict]:
        """Reliable search: navigate directly to a results URL and extract.
        No typing/selectors (which time out). Real browser fingerprint avoids most blocks."""
        from urllib.parse import quote
        if self.page is None:
            await self.start()
        url = f"https://html.duckduckgo.com/html/?q={quote(query)}"
        await self.page.goto(url, wait_until="domcontentloaded", timeout=20000)
        try:
            results = await self.page.evaluate("""() => {
                const out = [];
                const els = document.querySelectorAll('.result__a');
                for (let i = 0; i < els.length && i < 6; i++) {
                    const a = els[i];
                    const r = a.closest('.result');
                    const sn = r ? (r.querySelector('.result__snippet')||{}).innerText || '' : '';
                    out.push({title: a.innerText, url: a.href, snippet: sn});
                }
                return out;
            }""")
            return results or []
        except Exception:
            return []

    async def execute(self, instruction: str) -> str:
        if self.page is None:
            await self.start()

        # Fast path: if this is clearly a search/lookup, navigate straight to results.
        low = instruction.lower()
        search_triggers = ("search", "find", "look up", "lookup", "cheapest", "price of",
                           "how much", "best ", "buy ", "deals", "compare")
        if any(t in low for t in search_triggers) and " on " not in low[:12]:
            import re as _re
            q = _re.sub(r"(?i)^(search( for| the web for)?|find( me)?|look ?up|google)\s+", "", instruction).strip()
            results = await self.search(q or instruction)
            if results:
                lines = [f"Search results for '{q or instruction}':"]
                for r in results[:6]:
                    lines.append(f"- {r['title']} ({r['url']})\n  {r['snippet'][:160]}")
                return "\n".join(lines)
            # if search returned nothing, fall through to the planned-action path

        resp = await llm.chat.completions.create(
            model=settings.llm_model,
            max_tokens=1024,
            messages=[
                {"role": "system", "content": BROWSER_SYSTEM_PROMPT},
                {"role": "user", "content": instruction},
            ],
        )
        raw = (resp.choices[0].message.content or "").strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()

        try:
            actions: list[dict] = json.loads(raw)
        except json.JSONDecodeError as e:
            return f"Failed to parse action plan: {e}"

        results = []
        for i, action in enumerate(actions):
            atype = action.get("type", "")
            try:
                results.append(f"[{i+1}] {atype}: {await self._run(action)}")
            except Exception as e:
                shot = f"/tmp/jarvis_error_{i}.png"
                try:
                    await self.page.screenshot(path=shot)
                    results.append(f"[{i+1}] {atype} FAILED: {e} (screenshot: {shot})")
                except Exception:
                    results.append(f"[{i+1}] {atype} FAILED: {e}")
        return "\n".join(results) if results else "No actions executed."

    async def _run(self, action: dict) -> str:
        t = action.get("type", "")
        if t == "navigate":
            await self.page.goto(action["url"], wait_until="domcontentloaded", timeout=30_000)
            return f"navigated to {action['url']}"
        if t == "click":
            await self.page.wait_for_selector(action["selector"], timeout=10_000)
            await self.page.click(action["selector"])
            return f"clicked '{action['selector']}'"
        if t == "type":
            text = action.get("text", "")
            sel = action.get("selector", "")
            # Try the given selector, then common search-box selectors
            candidates = [sel, "textarea[name=q]", "input[name=q]", "input[type=search]",
                          "input[type=text]", "#search", "[role=searchbox]"]
            for c in candidates:
                if not c:
                    continue
                try:
                    await self.page.wait_for_selector(c, timeout=3000)
                    await self.page.fill(c, text)
                    await self.page.keyboard.press("Enter")
                    await self.page.wait_for_timeout(1500)
                    return f"typed '{text}' into '{c}' and submitted"
                except Exception:
                    continue
            # Last resort: go straight to a DuckDuckGo results page for the text
            from urllib.parse import quote
            await self.page.goto(f"https://html.duckduckgo.com/html/?q={quote(text)}",
                                 wait_until="domcontentloaded", timeout=20000)
            return f"could not find input; navigated to search results for '{text}'"
        if t == "wait":
            ms = int(action.get("ms", 1000)); await self.page.wait_for_timeout(ms)
            return f"waited {ms}ms"
        if t == "screenshot":
            await self.page.screenshot(path="/tmp/jarvis_screenshot.png"); return "screenshot saved"
        if t == "extract":
            await self.page.wait_for_selector(action["selector"], timeout=10_000)
            text = await self.page.inner_text(action["selector"]); return f"extracted: {text[:300]}"
        if t == "scroll":
            amount = int(action.get("amount", 500))
            delta = amount if action.get("direction", "down") == "down" else -amount
            await self.page.evaluate(f"window.scrollBy(0, {delta})"); return f"scrolled {delta}px"
        if t == "press":
            await self.page.keyboard.press(action["key"]); return f"pressed '{action['key']}'"
        return f"unknown action '{t}'"

    async def close(self) -> None:
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()
        self._browser = None; self._playwright = None; self.page = None


browser_agent = BrowserAgent()
