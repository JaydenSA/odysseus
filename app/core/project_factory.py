"""Create starter projects from reviewed, local templates.

Project generation writes files only into a newly created ODYSSEUS workspace.
It never installs dependencies or executes generated code.
"""

import json
import shutil
from datetime import datetime, timezone

from app.core.workspace_manager import WorkspaceManager


TEMPLATES = {
    "empty": {"name": "Empty workspace", "description": "A clean project folder with metadata and a README.", "language": "Any", "framework": "None"},
    "python-cli": {"name": "Python CLI", "description": "A Python command-line application with tests and packaging metadata.", "language": "Python", "framework": "Standard library"},
    "fastapi": {"name": "FastAPI service", "description": "A small HTTP API with a health endpoint and test starter.", "language": "Python", "framework": "FastAPI"},
    "static-web": {"name": "Static website", "description": "A responsive HTML, CSS and JavaScript website.", "language": "HTML, CSS, JavaScript", "framework": "Browser-native"},
    "node-cli": {"name": "Node.js CLI", "description": "A Node.js command-line application with a test script.", "language": "JavaScript", "framework": "Node.js"},
    "dotnet-console": {"name": ".NET console app", "description": "A .NET console application with a project file.", "language": "C#", "framework": ".NET"},
    "dotnet-webapi": {"name": ".NET Web API", "description": "An ASP.NET Core minimal API starter.", "language": "C#", "framework": "ASP.NET Core"},
    "python-library": {"name": "Python library", "description": "A packaged Python library with a unit test starter.", "language": "Python", "framework": "Standard library"},
    "react-vite": {"name": "React + Vite", "description": "A React and TypeScript frontend starter.", "language": "TypeScript", "framework": "React, Vite"},
    "nextjs": {"name": "Next.js app", "description": "A Next.js and TypeScript application starter.", "language": "TypeScript", "framework": "Next.js"},
    "nextjs-tailwind": {"name": "Next.js + Tailwind", "description": "A Next.js App Router, TypeScript and Tailwind CSS v4 starter.", "language": "TypeScript", "framework": "Next.js, Tailwind CSS"},
    "expo-mobile": {"name": "Expo mobile app", "description": "A React Native and Expo mobile application starter.", "language": "TypeScript", "framework": "React Native, Expo"},
    "godot-game": {"name": "Godot game", "description": "A minimal Godot 4 project with a main scene and script.", "language": "GDScript", "framework": "Godot 4"},
    "go-cli": {"name": "Go CLI", "description": "A Go command-line application with a module file.", "language": "Go", "framework": "Go standard library"},
}


def _files_for(template: str, project_name: str) -> dict[str, str]:
    title = project_name.replace("-", " ").replace("_", " ").title()
    common = {
        "README.md": f"# {title}\n\nCreated with ODYSSEUS.\n\n## Getting started\n\nReview the project files and install dependencies only when you are ready.\n",
        ".gitignore": "__pycache__/\n*.py[cod]\n.venv/\nvenv/\n.env\n.env.*\n!.env.example\nnode_modules/\n.next/\nbin/\nobj/\n.DS_Store\n",
    }
    templates = {
        "empty": {},
        "python-cli": {
            "pyproject.toml": f"[project]\nname = \"{project_name.lower().replace('_', '-')}\"\nversion = \"0.1.0\"\ndescription = \"{title}\"\nrequires-python = \">=3.11\"\n",
            "src/__init__.py": "",
            "src/main.py": "\"\"\"Command-line entry point.\"\"\"\n\n\ndef main() -> None:\n    print('Hello from your ODYSSEUS project!')\n\n\nif __name__ == '__main__':\n    main()\n",
            "tests/test_main.py": "import unittest\n\n\nclass TestProject(unittest.TestCase):\n    def test_project_starts(self):\n        self.assertTrue(True)\n\n\nif __name__ == '__main__':\n    unittest.main()\n",
        },
        "fastapi": {
            "requirements.txt": "fastapi\nuvicorn[standard]\nhttpx\n",
            "app/__init__.py": "",
            "app/main.py": "from fastapi import FastAPI\n\napp = FastAPI(title='ODYSSEUS Project API')\n\n\n@app.get('/health')\nasync def health():\n    return {'status': 'ok'}\n",
            "tests/test_health.py": "from fastapi.testclient import TestClient\nfrom app.main import app\n\n\ndef test_health():\n    response = TestClient(app).get('/health')\n    assert response.status_code == 200\n    assert response.json() == {'status': 'ok'}\n",
        },
        "static-web": {
            "index.html": "<!doctype html>\n<html lang=\"en\">\n<head>\n  <meta charset=\"utf-8\">\n  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n  <title>" + title + "</title>\n  <link rel=\"stylesheet\" href=\"styles.css\">\n</head>\n<body>\n  <main><h1>" + title + "</h1><p>Your project starts here.</p></main>\n  <script src=\"app.js\"></script>\n</body>\n</html>\n",
            "styles.css": "* { box-sizing: border-box; }\nbody { margin: 0; min-height: 100vh; display: grid; place-items: center; font: 16px system-ui, sans-serif; background: #f4f5f7; color: #20232a; }\nmain { max-width: 720px; padding: 3rem; }\n",
            "app.js": "console.log('Project ready.');\n",
        },
        "node-cli": {
            "package.json": json.dumps({"name": project_name.lower().replace("_", "-"), "version": "1.0.0", "private": True, "type": "module", "scripts": {"start": "node src/index.js", "test": "node --test"}}, indent=2) + "\n",
            "src/index.js": "console.log('Hello from your ODYSSEUS project!');\n",
            "test/basic.test.js": "import test from 'node:test';\nimport assert from 'node:assert/strict';\n\ntest('basic project test', () => {\n  assert.equal(1 + 1, 2);\n});\n",
        },
        "dotnet-console": {
            f"{project_name}.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\">\n  <PropertyGroup>\n    <OutputType>Exe</OutputType>\n    <TargetFramework>net8.0</TargetFramework>\n    <ImplicitUsings>enable</ImplicitUsings>\n    <Nullable>enable</Nullable>\n  </PropertyGroup>\n</Project>\n",
            "Program.cs": f"Console.WriteLine(\"Hello from {title}!\");\n",
        },
        "dotnet-webapi": {
            f"{project_name}.csproj": "<Project Sdk=\"Microsoft.NET.Sdk.Web\">\n  <PropertyGroup>\n    <TargetFramework>net8.0</TargetFramework>\n    <Nullable>enable</Nullable>\n    <ImplicitUsings>enable</ImplicitUsings>\n  </PropertyGroup>\n</Project>\n",
            "Program.cs": "var builder = WebApplication.CreateBuilder(args);\nvar app = builder.Build();\napp.MapGet(\"/health\", () => Results.Ok(new { status = \"ok\" }));\napp.Run();\n",
        },
        "python-library": {
            "pyproject.toml": f"[build-system]\nrequires = [\"setuptools>=68\"]\nbuild-backend = \"setuptools.build_meta\"\n\n[project]\nname = \"{project_name.lower().replace('_', '-')}\"\nversion = \"0.1.0\"\ndescription = \"{title}\"\nrequires-python = \" >=3.11\"\n",
            f"src/{project_name.lower().replace('-', '_')}/__init__.py": "def hello() -> str:\n    return 'Hello from your library'\n",
            "tests/test_library.py": f"from {project_name.lower().replace('-', '_')} import hello\n\n\ndef test_hello():\n    assert hello() == 'Hello from your library'\n",
        },
        "react-vite": {
            "package.json": json.dumps({"name": project_name.lower().replace("_", "-"), "version": "0.1.0", "private": True, "type": "module", "scripts": {"dev": "vite", "build": "tsc -b && vite build", "preview": "vite preview"}, "dependencies": {"react": "^19.0.0", "react-dom": "^19.0.0"}, "devDependencies": {"@vitejs/plugin-react": "^4.3.0", "typescript": "~5.7.0", "vite": "^6.0.0", "@types/react": "^19.0.0", "@types/react-dom": "^19.0.0"}}, indent=2) + "\n",
            "index.html": "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"UTF-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\"><title>" + title + "</title></head><body><div id=\"root\"></div><script type=\"module\" src=\"/src/main.tsx\"></script></body></html>\n",
            "src/main.tsx": "import React from 'react';\nimport { createRoot } from 'react-dom/client';\nimport './style.css';\n\nfunction App() { return <main><h1>" + title + "</h1><p>Your React project is ready.</p></main>; }\n\ncreateRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);\n",
            "src/style.css": "body { margin: 0; font-family: system-ui, sans-serif; background: #f5f6f8; color: #20232a; }\nmain { max-width: 760px; margin: 10vh auto; padding: 2rem; }\n",
            "tsconfig.json": json.dumps({"compilerOptions": {"target": "ES2020", "useDefineForClassFields": True, "lib": ["ES2020", "DOM", "DOM.Iterable"], "module": "ESNext", "skipLibCheck": True, "moduleResolution": "Bundler", "allowImportingTsExtensions": True, "verbatimModuleSyntax": True, "moduleDetection": "force", "noEmit": True, "jsx": "react-jsx", "strict": True}, "include": ["src"]}, indent=2) + "\n",
            "vite.config.ts": "import { defineConfig } from 'vite';\nimport react from '@vitejs/plugin-react';\nexport default defineConfig({ plugins: [react()] });\n",
        },
        "nextjs": {
            "package.json": json.dumps({"name": project_name.lower().replace("_", "-"), "version": "0.1.0", "private": True, "scripts": {"dev": "next dev", "build": "next build", "start": "next start"}, "dependencies": {"next": "^15.0.0", "react": "^19.0.0", "react-dom": "^19.0.0"}, "devDependencies": {"typescript": "^5.7.0", "@types/node": "^22.0.0", "@types/react": "^19.0.0", "@types/react-dom": "^19.0.0"}}, indent=2) + "\n",
            "app/layout.tsx": "import type { ReactNode } from 'react';\n\nexport default function RootLayout({ children }: { children: ReactNode }) { return <html lang=\"en\"><body>{children}</body></html>; }\n",
            "app/page.tsx": "export default function Home() { return <main><h1>" + title + "</h1><p>Your Next.js project is ready.</p></main>; }\n",
            "tsconfig.json": json.dumps({"compilerOptions": {"target": "ES2017", "lib": ["dom", "dom.iterable", "esnext"], "allowJs": True, "skipLibCheck": True, "strict": True, "noEmit": True, "esModuleInterop": True, "module": "esnext", "moduleResolution": "bundler", "resolveJsonModule": True, "isolatedModules": True, "jsx": "preserve", "incremental": True, "plugins": [{"name": "next"}]}, "include": ["next-env.d.ts", ".next/types/**/*.ts", "**/*.ts", "**/*.tsx"], "exclude": ["node_modules"]}, indent=2) + "\n",
        },
        "nextjs-tailwind": {
            "package.json": json.dumps({"name": project_name.lower().replace("_", "-"), "version": "0.1.0", "private": True, "scripts": {"dev": "next dev", "build": "next build", "start": "next start"}, "dependencies": {"next": "^15.0.0", "react": "^19.0.0", "react-dom": "^19.0.0"}, "devDependencies": {"typescript": "^5.7.0", "@types/node": "^22.0.0", "@types/react": "^19.0.0", "@types/react-dom": "^19.0.0", "tailwindcss": "^4.0.0", "@tailwindcss/postcss": "^4.0.0"}}, indent=2) + "\n",
            "postcss.config.mjs": "export default { plugins: { '@tailwindcss/postcss': {} } };\n",
            "app/globals.css": "@import 'tailwindcss';\n",
            "app/layout.tsx": "import type { ReactNode } from 'react';\nimport './globals.css';\n\nexport default function RootLayout({ children }: { children: ReactNode }) { return <html lang=\"en\"><body className=\"bg-slate-50 text-slate-900\">{children}</body></html>; }\n",
            "app/page.tsx": "export default function Home() { return <main className=\"mx-auto max-w-2xl p-8\"><h1 className=\"text-3xl font-bold\">" + title + "</h1><p className=\"mt-2 text-slate-600\">Your Next.js + Tailwind project is ready.</p></main>; }\n",
            "tsconfig.json": json.dumps({"compilerOptions": {"target": "ES2017", "lib": ["dom", "dom.iterable", "esnext"], "allowJs": True, "skipLibCheck": True, "strict": True, "noEmit": True, "esModuleInterop": True, "module": "esnext", "moduleResolution": "bundler", "resolveJsonModule": True, "isolatedModules": True, "jsx": "preserve", "incremental": True, "plugins": [{"name": "next"}], "paths": {"@/*": ["./*"]}}, "include": ["next-env.d.ts", ".next/types/**/*.ts", "**/*.ts", "**/*.tsx"], "exclude": ["node_modules"]}, indent=2) + "\n",
        },
        "expo-mobile": {
            "package.json": json.dumps({"name": project_name.lower().replace("_", "-"), "version": "1.0.0", "private": True, "main": "expo-router/entry", "scripts": {"start": "expo start", "android": "expo start --android", "ios": "expo start --ios"}, "dependencies": {"expo": "~52.0.0", "expo-router": "~4.0.0", "react": "18.3.1", "react-native": "0.76.0"}, "devDependencies": {"typescript": "~5.3.3"}}, indent=2) + "\n",
            "app/index.tsx": "import { Text, View } from 'react-native';\n\nexport default function HomeScreen() { return <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center' }}><Text>" + title + "</Text></View>; }\n",
            "app/_layout.tsx": "import { Stack } from 'expo-router';\n\nexport default function RootLayout() { return <Stack />; }\n",
            "app.json": json.dumps({"expo": {"name": title, "slug": project_name.lower().replace("_", "-"), "scheme": project_name.lower().replace("_", "-"), "plugins": ["expo-router"]}}, indent=2) + "\n",
        },
        "godot-game": {
            "project.godot": "config_version=5\n\n[application]\nconfig/name=\"" + title + "\"\nrun/main_scene=\"res://scenes/main.tscn\"\n\n[rendering]\nrenderer/rendering_method=\"gl_compatibility\"\n",
            "scenes/main.tscn": "[gd_scene load_steps=2 format=3]\n\n[ext_resource type=\"Script\" path=\"res://scripts/main.gd\" id=\"1_main\"]\n\n[node name=\"Main\" type=\"Node2D\"]\nscript = ExtResource(\"1_main\")\n",
            "scripts/main.gd": "extends Node2D\n\nfunc _ready() -> void:\n    print(\"" + title + " is running.\")\n",
        },
        "go-cli": {
            "go.mod": "module " + project_name.lower().replace("_", "-") + "\n\ngo 1.22\n",
            "main.go": "package main\n\nimport \"fmt\"\n\nfunc main() {\n    fmt.Println(\"Hello from " + title + "!\")\n}\n",
        },
    }
    return {**common, **templates[template]}


class ProjectFactory:
    """Provision new project folders from a fixed set of starter templates."""

    def __init__(self, workspace_manager: WorkspaceManager):
        self.workspace_manager = workspace_manager

    @staticmethod
    def list_templates() -> list[dict]:
        return [{"id": key, **value} for key, value in TEMPLATES.items()]

    def create_project(self, name: str, template: str = "empty") -> dict:
        if template not in TEMPLATES:
            raise ValueError(f"Unknown project template: {template}")
        project_path = self.workspace_manager.create_project(name)
        try:
            metadata = {
                "name": name,
                "template": template,
                "template_name": TEMPLATES[template]["name"],
                "language": TEMPLATES[template]["language"],
                "framework": TEMPLATES[template]["framework"],
                "created_at": datetime.now(timezone.utc).isoformat(),
                "version": 1,
            }
            files = _files_for(template, name)
            files["odysseus-project.json"] = json.dumps(metadata, indent=2) + "\n"
            for relative_name, content in files.items():
                target = self.workspace_manager.validate_path(name, relative_name)
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists() or target.is_symlink():
                    raise FileExistsError(f"Refusing to overwrite project file: {relative_name}")
                target.write_text(content, encoding="utf-8")
            return {"name": name, "path": str(project_path), "template": template, "files_created": sorted(files)}
        except Exception:
            shutil.rmtree(project_path, ignore_errors=True)
            raise

    def get_metadata(self, name: str) -> dict:
        self.workspace_manager.get_project_path(name)
        metadata_path = self.workspace_manager.validate_path(name, "odysseus-project.json")
        if not metadata_path.is_file() or metadata_path.is_symlink():
            return {"name": name, "template": "unknown", "template_name": "Existing project"}
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"name": name, "template": "unknown", "template_name": "Existing project"}
        if metadata.get("name") != name:
            return {"name": name, "template": "unknown", "template_name": "Existing project"}
        return metadata
