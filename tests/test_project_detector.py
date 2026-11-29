import json
import tempfile
import unittest
from pathlib import Path

from app.core.project_detector import ProjectDetector


class TestProjectDetector(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.detector = ProjectDetector()

    def tearDown(self):
        self.temp.cleanup()

    def write(self, name, content=""):
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def test_detects_python_project(self):
        self.write("pyproject.toml", "[project]\nname = 'example'\n")
        self.write("src/main.py", "print('hello')\n")

        result = self.detector.detect(self.root)

        self.assertEqual(result["primary_type"], "python")
        self.assertIn("Python", result["languages"])

    def test_detects_nextjs_typescript_project(self):
        self.write(
            "package.json",
            json.dumps({
                "dependencies": {
                    "next": "^15.0.0",
                    "react": "^19.0.0",
                    "react-dom": "^19.0.0",
                }
            }),
        )
        self.write("tsconfig.json", "{}")
        self.write("app/page.tsx", "export default function Page() {}")

        result = self.detector.detect(self.root)

        self.assertEqual(result["primary_type"], "nextjs")
        self.assertIn("Next.js", result["frameworks"])
        self.assertIn("TypeScript", result["languages"])
        self.assertIn("JavaScript", result["languages"])

    def test_detects_react_vite_project(self):
        self.write(
            "package.json",
            json.dumps({
                "dependencies": {
                    "react": "^19.0.0",
                    "react-dom": "^19.0.0",
                    "vite": "^6.0.0",
                }
            }),
        )
        self.write("src/main.tsx", "export default function App() {}")

        result = self.detector.detect(self.root)

        self.assertEqual(result["primary_type"], "vite")
        self.assertIn("React", result["frameworks"])
        self.assertIn("Vite", result["frameworks"])

    def test_detects_node_project(self):
        self.write("package.json", '{"name":"example"}')
        self.write("src/index.js", "console.log('hello');")

        result = self.detector.detect(self.root)

        self.assertEqual(result["primary_type"], "node")
        self.assertIn("JavaScript", result["languages"])

    def test_detects_expo_project(self):
        self.write(
            "package.json",
            json.dumps({"dependencies": {"expo": "~52.0.0"}}),
        )
        self.write("app.json", json.dumps({"expo": {"name": "Example"}}))

        result = self.detector.detect(self.root)

        self.assertEqual(result["primary_type"], "expo")
        self.assertIn("Expo", result["frameworks"])

    def test_detects_dotnet_project(self):
        self.write("Example.csproj", "<Project />")

        result = self.detector.detect(self.root)

        self.assertEqual(result["primary_type"], "dotnet")
        self.assertIn("C#", result["languages"])

    def test_detects_go_project(self):
        self.write("go.mod", "module example\n")
        self.write("main.go", "package main\n")

        result = self.detector.detect(self.root)

        self.assertEqual(result["primary_type"], "go")
        self.assertIn("Go", result["languages"])

    def test_detects_godot_project(self):
        self.write("project.godot", "config_version=5\n")

        result = self.detector.detect(self.root)

        self.assertEqual(result["primary_type"], "godot")
        self.assertIn("Godot", result["frameworks"])

    def test_detects_static_website(self):
        self.write("index.html", "<html></html>")
        self.write("styles.css", "body {}")
        self.write("app.js", "console.log('hello');")

        result = self.detector.detect(self.root)

        self.assertEqual(result["primary_type"], "static-web")
        self.assertIn("HTML", result["languages"])
        self.assertIn("CSS", result["languages"])

    def test_detects_multiple_project_types(self):
        self.write("pyproject.toml", "[project]\nname = 'example'\n")
        self.write("package.json", '{"name":"example"}')
        self.write("main.py", "print('hello')")

        result = self.detector.detect(self.root)

        self.assertEqual(result["primary_type"], "python")
        self.assertIn("python", result["project_types"])
        self.assertIn("node", result["project_types"])

    def test_ignores_node_modules(self):
        self.write(
            "node_modules/example/package.json",
            '{"dependencies":{"next":"15.0.0"}}',
        )
        self.write("README.md", "# Empty project")

        result = self.detector.detect(self.root)

        self.assertEqual(result["primary_type"], "unknown")
        self.assertNotIn("Next.js", result["frameworks"])

    def test_invalid_package_json_does_not_crash(self):
        self.write("package.json", "{invalid json")
        self.write("README.md", "# Example")

        result = self.detector.detect(self.root)

        self.assertEqual(result["primary_type"], "unknown")

    def test_rejects_non_directory(self):
        file_path = self.write("example.txt", "hello")

        with self.assertRaises(NotADirectoryError):
            self.detector.detect(file_path)


if __name__ == "__main__":
    unittest.main()
