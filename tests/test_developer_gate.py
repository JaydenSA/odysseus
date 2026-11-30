import json
import os
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from app.core.developer_executor import DeveloperExecutor
from tests.test_completeness import PACKAGE, LAYOUT


def call(**kwargs):
    return json.dumps(kwargs)


class ScriptedModel:
    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []

    async def chat(self, **kwargs):
        self.requests.append(
            {**kwargs, "messages": [dict(m) for m in kwargs["messages"]]}
        )
        return self.replies.pop(0)


def new_repo():
    tmp = tempfile.TemporaryDirectory()
    subprocess.run(["git", "init", "-q", "-b", "main", tmp.name], check=True)
    return tmp


def make_task(description="Build a Next.js app"):
    return SimpleNamespace(
        id="t1", title="T", description=description, git_repository_path=None
    )


BAD_PAGE = "import { useState } from 'react';\nexport default function P(){const [a]=useState(1);return <div>{a}</div>}\n"
GOOD_PAGE = "'use client';\n" + BAD_PAGE


class FinishGateTests(unittest.IsolatedAsyncioTestCase):
    async def test_gate_sends_model_back_to_fix_use_client(self):
        model = ScriptedModel([
            call(action="write_files", files=[
                {"path": "package.json", "content": PACKAGE},
                {"path": "tsconfig.json", "content": "{}"},
                {"path": "app/layout.tsx", "content": LAYOUT},
            ]),
            call(action="write_files", files=[
                {"path": "app/page.tsx", "content": BAD_PAGE},
                {"path": "app/globals.css", "content": "body{margin:0}"},
                {"path": ".gitignore", "content": "node_modules\n.next\n"},
            ]),
            call(action="finish", summary="All done and fully functional"),
            # repair round
            call(action="write_file", path="app/page.tsx", content=GOOD_PAGE),
            call(action="finish", summary="Added use client"),
        ])
        with new_repo() as tmp:
            result = await DeveloperExecutor(model).execute(make_task(), tmp)
        self.assertTrue(result["gate"]["passed"])
        self.assertIn("Repair round 1", result["summary"])
        self.assertIn("Static completeness review: passed", result["report"])
        self.assertIn("unverified claims", result["report"])
        self.assertIn("fully functional", result["report"])
        self.assertIsNotNone(result["commit"])
        repair_prompt = model.requests[3]["messages"][1]["content"]
        self.assertIn("COMPLETENESS REVIEW FAILED", repair_prompt)
        self.assertIn("use client", repair_prompt)

    async def test_unresolved_problems_are_reported_not_hidden(self):
        replies = [
            call(action="write_files", files=[
                {"path": "package.json", "content": PACKAGE},
                {"path": "app/page.tsx", "content": BAD_PAGE},
            ]),
            call(action="finish", summary="done"),
        ]
        for _ in range(2):
            replies += [call(action="finish", summary="still done")]
        replies += [call(action="finish", summary="really done")]
        model = ScriptedModel(replies)
        with mock.patch.dict(os.environ, {"ODYSSEUS_GATE_ROUNDS": "2", "ODYSSEUS_VERIFY_ROUNDS": "0"}):
            with new_repo() as tmp:
                result = await DeveloperExecutor(model).execute(make_task(), tmp)
        self.assertFalse(result["gate"]["passed"])
        self.assertIn("UNRESOLVED", result["report"])
        self.assertIn("do not merge", result["report"])


class PlannerTests(unittest.IsolatedAsyncioTestCase):
    async def test_long_task_is_planned_and_run_in_fresh_contexts(self):
        plan = {"steps": [
            {"title": "Config", "goal": "manifests", "files": ["package.json"]},
            {"title": "UI", "goal": "page", "files": ["app/page.tsx"]},
        ]}
        model = ScriptedModel([
            json.dumps(plan),
            call(action="write_file", path="notes.txt", content="config"),
            call(action="finish", summary="config done"),
            call(action="write_file", path="more.txt", content="ui"),
            call(action="finish", summary="ui done"),
        ])
        with new_repo() as tmp:
            result = await DeveloperExecutor(model).execute(
                make_task("Build a thing. " + "detail " * 100), tmp
            )
        self.assertEqual(result["plan"], ["Config", "UI"])
        self.assertIn("Step 1 (Config): config done", result["summary"])
        self.assertIn("Step 2 (UI): ui done", result["summary"])
        step2 = model.requests[3]["messages"][1]["content"]
        self.assertIn("CURRENT STEP 2 of 2", step2)
        self.assertIn("notes.txt", step2)
        self.assertEqual(len(model.requests[3]["messages"]), 2)

    async def test_bad_plan_falls_back_to_single_step(self):
        model = ScriptedModel([
            "this is not json",
            call(action="write_file", path="a.txt", content="x"),
            call(action="finish", summary="ok"),
        ])
        with new_repo() as tmp:
            result = await DeveloperExecutor(model).execute(
                make_task("Build a thing. " + "detail " * 100), tmp
            )
        self.assertIsNone(result["plan"])
        self.assertEqual(result["summary"], "ok")

    async def test_planner_can_be_disabled(self):
        model = ScriptedModel([call(action="finish", summary="ok")])
        with mock.patch.dict(os.environ, {"ODYSSEUS_PLANNER": "off"}):
            with new_repo() as tmp:
                result = await DeveloperExecutor(model).execute(
                    make_task("x " * 400), tmp
                )
        self.assertIsNone(result["plan"])
