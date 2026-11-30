"""Static contract checks for dashboard/index.html (no browser needed)."""

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard" / "index.html"


def _script() -> str:
    html = DASHBOARD.read_text(encoding="utf-8")
    return html[html.index("<script>") + len("<script>"):html.rindex("</script>")]


def _route_paths() -> set[str]:
    from app.main import app
    return {p for p in set(app.openapi()["paths"]) | {getattr(r, "path", "") for r in app.routes} if p}


def _route_patterns() -> list[re.Pattern]:
    from app.main import app
    # The OpenAPI schema lists every included router's paths (app.routes wraps
    # included routers in recent FastAPI versions).
    paths = set(app.openapi()["paths"]) | {
        getattr(route, "path", "") for route in app.routes
    }
    return [
        re.compile("^" + re.sub(r"\{[^/]+\}", "[^/]+", path) + "$")
        for path in paths if path
    ]


class DashboardContractTests(unittest.TestCase):
    def test_every_api_path_used_by_the_dashboard_exists(self):
        script = re.sub(r"encodeURIComponent\(([^()]*)\)", r"\1", _script())
        # request('/x...') and request(`/x/${id}/...`) and request('/x/'+id+'/y')
        calls = re.findall(r"request\(\s*([`'][^,)]*)", script)
        self.assertGreaterEqual(len(calls), 6)
        routes = _route_paths()
        missing = []
        for raw in calls:
            path = re.sub(r"\$\{[^}]*\}", "\x00", raw)
            path = re.sub(r"'\s*\+\s*[^+]+?\s*\+\s*'", "\x00", path)   # '...'+x+'...'
            path = re.sub(r"'\s*\+\s*[^+']+$", "\x00", path)            # '...'+x
            path = path.strip("`'").split("?")[0]
            # A dynamic part may be an id or a fixed segment such as "run".
            wanted = re.compile("^/api" + re.escape(path).replace("\x00", "[^/]+") + "$")
            if not any(wanted.match(re.sub(r"\{[^/]+\}", "x", r)) for r in routes):
                missing.append(path.replace("\x00", "{}"))
        self.assertEqual(missing, [], f"Dashboard calls unknown API paths: {missing}")

    def test_chat_page_offers_attachments_search_and_history(self):
        html = DASHBOARD.read_text(encoding="utf-8")
        for marker in ('id="fileInput"', "web_search: true", "attachments",
                       "pdf_base64", "docx:'docx'", "xlsx:'xlsx'", "pptx:'pptx'",
                       "/conversations", "opencode"):
            self.assertIn(marker, html, marker)
        self.assertNotIn('id="searchToggle"', html)
        self.assertNotIn("searchOn", html)
        # Removed views must not come back by accident.
        for removed in ("view-automations", "view-plugins", "view-tasks", "Jarvis"):
            self.assertNotIn(removed, html, removed)

    def test_dynamic_values_are_escaped(self):
        script = _script()
        for field in ("a.name", "c.title", "p.name", "s.title", "s.url", "f)", "n)"):
            self.assertIn(f"escapeHtml({field}", script, field)
        # Model output is escaped before the Markdown renderer adds any HTML.
        self.assertIn("escapeHtml(text).split", script)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_markdown_renderer_never_emits_raw_html(self):
        script = _script()
        functions = script[script.index("function escapeHtml"):script.index("function welcome")]
        probe = functions.replace("function authHeaders", "function _unused") + r"""
const cases = {
  tag: renderMarkdown('<img src=x onerror=alert(1)> **bold**'),
  js: renderMarkdown('[click](javascript:alert(1))'),
  quote: renderMarkdown('see https://a.com/"onmouseover="alert(1)'),
  code: renderMarkdown('```html\n<script>alert(1)</script>\n```'),
};
console.log(JSON.stringify(cases));
"""
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as handle:
            handle.write(probe)
        try:
            result = subprocess.run(["node", handle.name], capture_output=True, text=True, timeout=30)
        finally:
            Path(handle.name).unlink(missing_ok=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        import json
        out = json.loads(result.stdout)
        self.assertIn("&lt;img", out["tag"])
        self.assertIn("<strong>bold</strong>", out["tag"])
        self.assertNotIn('href="javascript', out["js"])
        self.assertNotIn('"onmouseover', out["quote"])
        self.assertIn("&lt;script&gt;", out["code"])
        self.assertNotIn("<script>", out["code"])

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_script_parses(self):
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as handle:
            handle.write(_script())
        try:
            result = subprocess.run(["node", "--check", handle.name], capture_output=True,
                                    text=True, timeout=30)
        finally:
            Path(handle.name).unlink(missing_ok=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
