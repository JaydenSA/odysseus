"""Atlas chat: attachments, PDF text, web search, history trimming, project files, task switch."""

import base64
import os
import tempfile
import unittest
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import app.api.chat as chat_module
from app.agents.jarvis import Jarvis
from app.api.chat import router as chat_router
from app.api.control_center import router as control_router
from app.core.capabilities import get_capabilities
from app.core.project_factory import ProjectFactory
from app.core.web_search import _result_url
from app.core.workspace_manager import WorkspaceManager


def tiny_pdf(text: str) -> bytes:
    """A minimal one-page PDF whose page shows `text` (built by hand, no writer library)."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


class FakeAtlas:
    name = "Jarvis"
    display_name = "Atlas"

    def __init__(self):
        self.received = None
        self.history = None

    def set_capability_catalogue(self, catalogue):
        pass

    async def run_with_history(self, user_message, history):
        self.received, self.history = user_message, history
        return "Answer"


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.atlas = FakeAtlas()
        self.saved = AsyncMock()
        self.stored_history = []
        app = FastAPI()
        app.include_router(chat_router, prefix="/api")
        app.state.agent_manager = SimpleNamespace(get=lambda name: self.atlas, agents={"jarvis": self.atlas})
        app.state.conversation_manager = SimpleNamespace(
            get_history=AsyncMock(side_effect=lambda *a: list(self.stored_history)),
            save_message=self.saved,
        )
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    def post(self, **body):
        return self.client.post("/api/chat", json={"message": "Summarise this", **body})

    def saved_user_message(self):
        return next(c.kwargs["content"] for c in self.saved.call_args_list if c.kwargs["role"] == "user")

    def test_text_attachment_reaches_model_but_not_history(self):
        response = self.post(attachments=[{"name": "notes.md", "text": "SECRET-PLAN alpha"}])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["agent"], "Atlas")
        self.assertIn("ATTACHED DOCUMENT: notes.md", self.atlas.received)
        self.assertIn("SECRET-PLAN alpha", self.atlas.received)
        saved = self.saved_user_message()
        self.assertIn("[Attached: notes.md]", saved)
        self.assertNotIn("SECRET-PLAN", saved)

    def test_long_attachment_is_cut_with_a_note(self):
        response = self.post(attachments=[{"name": "big.txt", "text": "x" * (chat_module.ATTACHMENT_CHARS + 500)}])
        notes = response.json()["notes"]
        self.assertTrue(any("big.txt" in n and "cut" in n for n in notes), notes)
        self.assertIn("cut here to fit", self.atlas.received)

    def test_pdf_text_is_extracted(self):
        pdf = base64.b64encode(tiny_pdf("Quarterly revenue grew")).decode()
        response = self.post(attachments=[{"name": "report.pdf", "pdf_base64": pdf}])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("Quarterly revenue grew", self.atlas.received)

    def test_docx_text_is_extracted(self):
        from docx import Document
        document = Document()
        document.add_paragraph("Quarterly plan from Word")
        stream = __import__("io").BytesIO()
        document.save(stream)
        encoded = base64.b64encode(stream.getvalue()).decode()
        response = self.post(attachments=[{"name": "plan.docx", "docx_base64": encoded}])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("Quarterly plan from Word", self.atlas.received)

    def test_xlsx_cells_are_extracted(self):
        from openpyxl import Workbook
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Forecast"
        sheet.append(["Month", "Revenue"])
        sheet.append(["January", 12500])
        stream = __import__("io").BytesIO()
        workbook.save(stream)
        encoded = base64.b64encode(stream.getvalue()).decode()
        response = self.post(attachments=[{"name": "forecast.xlsx", "xlsx_base64": encoded}])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("WORKSHEET: Forecast", self.atlas.received)
        self.assertIn("January | 12500", self.atlas.received)

    def test_pptx_text_is_extracted(self):
        from pptx import Presentation
        from pptx.util import Inches
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[5])
        shape = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(1))
        shape.text = "Launch plan for next quarter"
        stream = __import__("io").BytesIO()
        presentation.save(stream)
        encoded = base64.b64encode(stream.getvalue()).decode()
        response = self.post(attachments=[{"name": "slides.pptx", "pptx_base64": encoded}])
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("Launch plan for next quarter", self.atlas.received)

    def test_broken_pdf_is_a_clear_400(self):
        response = self.post(attachments=[{"name": "bad.pdf", "pdf_base64": base64.b64encode(b"not a pdf").decode()}])
        self.assertEqual(response.status_code, 400)
        self.assertIn("bad.pdf", response.json()["detail"])

    def test_web_search_results_and_sources(self):
        results = [{"title": "Tailwind v4", "url": "https://tailwindcss.com/blog/tailwindcss-v4", "snippet": "CSS-first config"}]
        with patch.object(chat_module, "search_web", AsyncMock(return_value=results)) as search:
            response = self.post(web_search=True)
        search.assert_awaited_once()
        body = response.json()
        self.assertEqual(body["sources"], [{"title": "Tailwind v4", "url": "https://tailwindcss.com/blog/tailwindcss-v4"}])
        self.assertIn("[1] Tailwind v4", self.atlas.received)
        self.assertIn("[Web search attempted]", self.saved_user_message())

    def test_failed_search_does_not_break_chat(self):
        with patch.object(chat_module, "search_web", AsyncMock(side_effect=RuntimeError("blocked"))):
            response = self.post(web_search=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Web search failed: blocked", response.json()["notes"])
        self.assertIn("the search failed", self.atlas.received)

    def test_search_is_automatic_even_when_client_sends_false(self):
        with patch.object(chat_module, "search_web", AsyncMock(return_value=[])) as search:
            response = self.post(web_search=False)
        search.assert_awaited_once_with("Summarise this", chat_module.SEARCH_RESULTS)
        self.assertEqual(response.status_code, 200)
        self.assertIn("WEB SEARCH RESULTS: none found.", self.atlas.received)

    def test_history_is_trimmed_to_the_newest_messages(self):
        old = {"role": "user", "content": "o" * chat_module.HISTORY_CHARS}
        new = {"role": "assistant", "content": "recent"}
        self.stored_history = [old, new]
        self.post()
        self.assertEqual(self.atlas.history, [new])


class AtlasPromptTests(unittest.TestCase):
    def test_task_features_show_as_switched_off(self):
        atlas = Jarvis(model_client=object())
        atlas.set_capability_catalogue(get_capabilities({"task_engine_enabled": False}))
        self.assertIn("You are Atlas", atlas.system_prompt)
        self.assertIn("- coding: switched off", atlas.system_prompt)
        self.assertIn("- document_analysis: available_with_limits", atlas.system_prompt)
        self.assertLess(len(atlas.system_prompt), 4000)  # compact, unlike the old JSON catalogue
        atlas.set_capability_catalogue(get_capabilities({"task_engine_enabled": True}))
        self.assertIn("- coding: available_with_limits", atlas.system_prompt)


class ProjectFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        manager = WorkspaceManager(Path(self.tmp.name))
        root = Path(self.tmp.name) / "site"
        (root / "app").mkdir(parents=True)
        (root / "node_modules" / "pkg").mkdir(parents=True)
        (root / "app" / "page.tsx").write_text("export default function Page() {}")
        (root / "node_modules" / "pkg" / "index.js").write_text("x")
        (root / ".env").write_text("TOKEN=secret")
        app = FastAPI()
        app.include_router(control_router, prefix="/api")
        app.state.workspace_manager = manager
        app.state.project_factory = ProjectFactory(manager)
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.tmp.cleanup()

    def test_listing_skips_dependencies_and_secrets(self):
        files = self.client.get("/api/projects/site/files").json()["files"]
        self.assertEqual(files, ["app/page.tsx"])

    def test_reads_a_file_but_refuses_env_and_traversal(self):
        ok = self.client.get("/api/projects/site/file", params={"path": "app/page.tsx"})
        self.assertEqual(ok.json()["content"], "export default function Page() {}")
        self.assertEqual(self.client.get("/api/projects/site/file", params={"path": ".env"}).status_code, 400)
        self.assertEqual(self.client.get("/api/projects/site/file", params={"path": "../site/.env"}).status_code, 400)
        self.assertEqual(self.client.get("/api/projects/nope/files").status_code, 404)


class WebSearchUrlTests(unittest.TestCase):
    def test_duckduckgo_redirects_are_unwrapped(self):
        wrapped = "//duckduckgo.com/l/?uddg=https%3A%2F%2Ftailwindcss.com%2Fdocs&rut=abc"
        self.assertEqual(_result_url(wrapped), "https://tailwindcss.com/docs")
        self.assertEqual(_result_url("https://example.com/a"), "https://example.com/a")


class SearxngTests(unittest.IsolatedAsyncioTestCase):
    async def test_searxng_json_is_used_when_configured(self):
        from aiohttp import web
        from aiohttp.test_utils import TestServer
        from app.core.web_search import search_web

        async def handler(request):
            self.assertEqual(request.query["format"], "json")
            return web.json_response({"results": [
                {"title": "Result", "url": "https://example.com", "content": "snippet"},
                {"title": "Bad scheme", "url": "javascript:alert(1)", "content": ""},
            ]})

        app = web.Application()
        app.router.add_get("/search", handler)
        async with TestServer(app) as server:
            with patch.dict(os.environ, {"ODYSSEUS_SEARXNG_URL": str(server.make_url(""))}):
                results = await search_web("query", 5)
        self.assertEqual(results, [{"title": "Result", "url": "https://example.com", "snippet": "snippet"}])


class TaskEngineSwitchTests(unittest.TestCase):
    def test_workers_and_automations_stay_off_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"ODYSSEUS_ADMIN_TOKEN": "", "ODYSSEUS_ENABLE_TASKS": "false",
                   "ODYSSEUS_LOG_DIR": tmp, "ODYSSEUS_MODEL_URL": "http://127.0.0.1:9"}
            with patch.dict(os.environ, env):
                import app.main as main
                from app.database.database import Database
                with patch.object(main, "Database", partial(Database, Path(tmp) / "t.db")):
                    with TestClient(main.app) as client:
                        self.assertFalse(client.app.state.worker_manager.is_running)
                        caps = client.get("/api/capabilities").json()
                        self.assertFalse(caps["runtime"]["task_engine_enabled"])


if __name__ == "__main__":
    unittest.main()
