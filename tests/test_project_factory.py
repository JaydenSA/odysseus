import json
import tempfile
import tomllib
import xml.etree.ElementTree as ET
import unittest
from pathlib import Path

from app.core.project_factory import ProjectFactory
from app.core.workspace_manager import WorkspaceManager


class TestProjectFactory(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.manager = WorkspaceManager(Path(self.temp_dir.name) / "projects")
        self.factory = ProjectFactory(self.manager)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_lists_supported_templates(self):
        templates = self.factory.list_templates()
        ids = {item["id"] for item in templates}
        self.assertEqual(ids, {"empty", "python-cli", "fastapi", "static-web", "node-cli", "dotnet-console", "dotnet-webapi", "python-library", "react-vite", "nextjs", "nextjs-tailwind", "expo-mobile", "godot-game", "go-cli"})

    def test_creates_python_cli_starter(self):
        result = self.factory.create_project("sample-cli", "python-cli")
        root = Path(result["path"])
        self.assertTrue((root / "src/main.py").is_file())
        self.assertTrue((root / "tests/test_main.py").is_file())
        self.assertTrue((root / ".gitignore").is_file())
        metadata = json.loads((root / "odysseus-project.json").read_text())
        self.assertEqual(metadata["template"], "python-cli")

    def test_creates_each_template_without_executing_it(self):
        for template in ("fastapi", "static-web", "node-cli", "dotnet-console", "empty", "dotnet-webapi", "python-library", "react-vite", "nextjs", "nextjs-tailwind", "expo-mobile", "godot-game", "go-cli"):
            with self.subTest(template=template):
                name = template.replace("-", "_")
                result = self.factory.create_project(name, template)
                self.assertGreater(len(result["files_created"]), 1)
                self.assertTrue(Path(result["path"]).is_dir())

    def test_rejects_unknown_template_without_creating_project(self):
        with self.assertRaises(ValueError):
            self.factory.create_project("unknown-template", "unknown")
        self.assertNotIn("unknown-template", self.manager.list_projects())

    def test_refuses_to_overwrite_existing_project(self):
        self.factory.create_project("existing", "empty")
        with self.assertRaises(FileExistsError):
            self.factory.create_project("existing", "python-cli")

    def test_reads_project_metadata(self):
        self.factory.create_project("metadata-test", "fastapi")
        metadata = self.factory.get_metadata("metadata-test")
        self.assertEqual(metadata["template_name"], "FastAPI service")
        self.assertEqual(metadata["language"], "Python")

    def test_generated_metadata_and_python_files_parse(self):
        for template in ("python-cli", "python-library", "fastapi", "node-cli", "react-vite", "nextjs", "expo-mobile", "dotnet-console", "dotnet-webapi", "godot-game", "go-cli"):
            with self.subTest(template=template):
                name = "parse_" + template.replace("-", "_")
                root = Path(self.factory.create_project(name, template)["path"])
                metadata = json.loads((root / "odysseus-project.json").read_text())
                self.assertEqual(metadata["template"], template)
                for json_file in root.rglob("*.json"):
                    json.loads(json_file.read_text(encoding="utf-8"))
                for toml_file in root.rglob("*.toml"):
                    tomllib.loads(toml_file.read_text(encoding="utf-8"))
                for project_file in root.glob("*.csproj"):
                    ET.fromstring(project_file.read_text(encoding="utf-8"))
                for python_file in root.rglob("*.py"):
                    compile(python_file.read_text(encoding="utf-8"), str(python_file), "exec")

    def test_project_files_do_not_include_real_environment_files(self):
        result = self.factory.create_project("safe-files", "fastapi")
        files = {p.relative_to(result["path"]).as_posix() for p in Path(result["path"]).rglob("*") if p.is_file()}
        self.assertNotIn(".env", files)
        self.assertNotIn(".env.local", files)



class TestNextTailwindTemplate(unittest.TestCase):
    def test_wires_tailwind_v4_through_postcss(self):
        with tempfile.TemporaryDirectory() as tmp:
            factory = ProjectFactory(WorkspaceManager(Path(tmp) / "projects"))
            root = Path(factory.create_project("web_app", "nextjs-tailwind")["path"])
            package = json.loads((root / "package.json").read_text())
            self.assertIn("tailwindcss", package["devDependencies"])
            self.assertIn("@tailwindcss/postcss", package["devDependencies"])
            self.assertEqual(package["scripts"]["build"], "next build")
            self.assertIn("@tailwindcss/postcss", (root / "postcss.config.mjs").read_text())
            self.assertIn("@import 'tailwindcss'", (root / "app/globals.css").read_text())
            self.assertIn("import './globals.css'", (root / "app/layout.tsx").read_text())


if __name__ == "__main__":
    unittest.main()
