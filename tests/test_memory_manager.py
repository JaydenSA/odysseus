import unittest

from app.core.memory_manager import MemoryManager


class FakeDatabase:
    def __init__(self):
        self.rows = []

    async def execute(self, query, params=()):
        if query.lstrip().startswith("INSERT INTO project_memory"):
            self.rows.append(dict(zip(
                ("id", "project", "category", "content", "created_at"), params
            )))
        elif query.lstrip().startswith("DELETE FROM project_memory"):
            self.rows = [row for row in self.rows if row["id"] != params[0]]

    async def fetch_all(self, query, params=()):
        rows = list(self.rows)
        if "WHERE project = ?" in query:
            rows = [row for row in rows if row["project"] == params[0]]
        if "content LIKE" in query:
            terms = [p.strip("%").lower() for p in params if isinstance(p, str) and p.startswith("%")]
            rows = [row for row in rows if any(t in row["content"].lower() for t in terms)]
        if "LIMIT ?" in query:
            rows = rows[:params[-1]]
        return rows

    async def fetch_one(self, query, params=()):
        return next((row for row in self.rows if row["id"] == params[0]), None)


class TestMemoryManager(unittest.IsolatedAsyncioTestCase):
    async def test_markdown_export_preserves_unmanaged_notes(self):
        import tempfile
        from pathlib import Path

        database = FakeDatabase()
        manager = MemoryManager(database)
        await manager.add("Keep the API local.", "my-project", "decision")
        with tempfile.TemporaryDirectory() as temp:
            exported = await manager.export_markdown("my-project", temp)
            target = Path(exported["path"])
            self.assertTrue(target.exists())
            self.assertIn("Keep the API local.", target.read_text(encoding="utf-8"))

            unmanaged = Path(temp) / "ODYSSEUS" / "other-project.md"
            unmanaged.write_text("# My existing note", encoding="utf-8")
            await manager.add("Another note.", "other-project")
            with self.assertRaises(FileExistsError):
                await manager.export_markdown("other-project", temp)
            self.assertEqual(unmanaged.read_text(encoding="utf-8"), "# My existing note")

    async def test_add_search_and_delete(self):
        database = FakeDatabase()
        manager = MemoryManager(database)
        item = await manager.add("Use PostgreSQL for production.", "learning-platform", "architecture")
        results = await manager.search("PostgreSQL", "learning-platform")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["id"], item["id"])
        self.assertTrue(await manager.delete(item["id"]))
        self.assertFalse(await manager.delete(item["id"]))
        self.assertEqual(await manager.list("learning-platform"), [])


if __name__ == "__main__":
    unittest.main()
