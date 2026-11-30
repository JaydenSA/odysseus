import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from app.core.completeness import ProjectValidator, has_use_client
from app.core.stack_guard import check_repository_fit


def make_repo(files: dict) -> tempfile.TemporaryDirectory:
    tmp = tempfile.TemporaryDirectory()
    subprocess.run(["git", "init", "-q", "-b", "main", tmp.name], check=True)
    for name, content in files.items():
        path = Path(tmp.name) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return tmp


PACKAGE = json.dumps({
    "name": "x",
    "scripts": {"dev": "next dev", "build": "next build", "start": "next start"},
    "dependencies": {"next": "15.0.0", "react": "19.0.0", "react-dom": "19.0.0"},
    "devDependencies": {"typescript": "5.0.0", "@types/react": "19.0.0"},
})
LAYOUT = (
    "import './globals.css';\n"
    "export default function RootLayout({children}:{children:React.ReactNode}){"
    "return <html lang='en'><body>{children}</body></html>}\n"
)


class UseClientTests(unittest.TestCase):
    def test_directive_detection(self):
        self.assertTrue(has_use_client("'use client';\nimport x from 'y'"))
        self.assertTrue(has_use_client('// c\n"use client"\nconst a = 1'))
        self.assertFalse(has_use_client("import { useState } from 'react';\n'use client'"))


class NextValidationTests(unittest.TestCase):
    def validate(self, files, task=""):
        tmp = make_repo(files)
        self.addCleanup(tmp.cleanup)
        return ProjectValidator().validate(tmp.name, task)

    def test_reproduces_real_failure_missing_use_client(self):
        page = (
            "import { useState, useEffect } from 'react';\n"
            "export default function Page(){const [t,setT]=useState([]);"
            "return <button onClick={()=>setT([])}>x</button>}\n"
        )
        result = self.validate({
            "package.json": PACKAGE, "tsconfig.json": "{}",
            "app/layout.tsx": LAYOUT, "app/page.tsx": page,
            "app/globals.css": "body{}", ".gitignore": "node_modules\n",
        })
        self.assertFalse(result["passed"])
        self.assertTrue(any("use client" in p for p in result["problems"]))

    def test_complete_app_passes(self):
        page = (
            "'use client';\n"
            "import { useState } from 'react';\n"
            "import TaskList from './components/TaskList';\n"
            "export default function Page(){const [t]=useState([]);return <TaskList tasks={t}/>}\n"
        )
        comp = "export default function TaskList({tasks}:{tasks:string[]}){return <ul/>}\n"
        result = self.validate({
            "package.json": PACKAGE, "tsconfig.json": "{}",
            "app/layout.tsx": LAYOUT, "app/page.tsx": page,
            "app/components/TaskList.tsx": comp,
            "app/globals.css": "body{}", ".gitignore": "node_modules\n.next\n",
        })
        self.assertEqual(result["problems"], [])
        self.assertTrue(result["passed"])

    def test_missing_layout_and_scripts(self):
        pkg = json.dumps({"dependencies": {"next": "1", "react": "1", "react-dom": "1"}})
        result = self.validate({
            "package.json": pkg,
            "app/page.tsx": "export default function P(){return <div/>}",
        })
        joined = " ".join(result["problems"])
        self.assertIn("layout.tsx", joined)
        self.assertIn("'dev' script", joined)

    def test_broken_import_missing_export_and_undeclared_package(self):
        page = (
            "'use client';\n"
            "import Missing from './nope';\n"
            "import { a, b } from './lib';\n"
            "import dayjs from 'dayjs';\n"
            "export default function P(){return <div/>}\n"
        )
        result = self.validate({
            "package.json": PACKAGE, "tsconfig.json": "{}",
            "app/layout.tsx": LAYOUT, "app/page.tsx": page,
            "app/lib.ts": "export const a = 1;\n", "app/globals.css": "b{}",
        })
        joined = " ".join(result["problems"])
        self.assertIn("'./nope' but that file does not exist", joined)
        self.assertIn("'b' from './lib'", joined)
        self.assertIn("dayjs", joined)

    def test_ui_framework_constraint(self):
        pkg = json.loads(PACKAGE)
        pkg["dependencies"]["tailwindcss"] = "4"
        result = self.validate({
            "package.json": json.dumps(pkg), "tsconfig.json": "{}",
            "app/layout.tsx": LAYOUT,
            "app/page.tsx": "export default function P(){return <div/>}",
            "app/globals.css": "b{}",
        }, task="Use CSS for styling. Do not add a UI framework.")
        self.assertTrue(any("UI framework" in p for p in result["problems"]))

    def test_placeholder_and_empty_files(self):
        result = self.validate({
            "src/a.py": "def f():\n    # ... rest of the code\n",
            "src/b.py": "",
        })
        self.assertFalse(result["passed"])
        self.assertEqual(len(result["problems"]), 2)

    def test_empty_package_markers_are_allowed(self):
        # Reproduces the live !dev run: an empty tests/__init__.py was rejected
        # three times and burned every repair round.
        result = self.validate({
            "taskman.py": "def add(a, b):\n    return a + b\n",
            "tests/__init__.py": "",
            "src/pkg/py.typed": "",
            "static/.gitkeep": "",
        })
        self.assertTrue(result["passed"], result["problems"])
        still_flagged = self.validate({"tests/helpers.py": ""})
        self.assertIn("tests/helpers.py is empty.", still_flagged["problems"])

    def test_plain_python_change_passes(self):
        result = self.validate({"tool.py": "print('hi')\n"})
        self.assertTrue(result["passed"])


class StackGuardTests(unittest.TestCase):
    def test_nextjs_task_rejected_for_python_repo(self):
        tmp = make_repo({"bot.py": "x=1\n", "requirements.txt": "aiohttp\n"})
        self.addCleanup(tmp.cleanup)
        with self.assertRaisesRegex(ValueError, "Stack mismatch"):
            check_repository_fit(
                tmp.name, "Create a complete Next.js App Router application"
            )

    def test_empty_repository_accepts_any_stack(self):
        tmp = make_repo({"README.md": "# new\n", ".gitignore": "x\n"})
        self.addCleanup(tmp.cleanup)
        check_repository_fit(tmp.name, "Create a Next.js application")

    def test_matching_stack_and_override(self):
        tmp = make_repo({"bot.py": "x=1\n"})
        self.addCleanup(tmp.cleanup)
        check_repository_fit(tmp.name, "Build a python API service")
        check_repository_fit(
            tmp.name, "Create a Next.js application [allow-stack-mismatch]"
        )

    def test_edit_tasks_are_not_blocked(self):
        tmp = make_repo({"bot.py": "x=1\n"})
        self.addCleanup(tmp.cleanup)
        check_repository_fit(tmp.name, "Fix the typo in the README about Next.js")
