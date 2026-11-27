"""Persistent project notes and searchable knowledge snippets."""
from datetime import datetime, timezone
from uuid import uuid4


class MemoryManager:
    def __init__(self, database, max_results: int = 20):
        self.database = database
        self.max_results = max_results

    async def add(self, content: str, project: str = "default", category: str = "note") -> dict:
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Memory content cannot be empty.")
        if len(content) > 20000:
            raise ValueError("Memory content exceeds 20,000 characters.")
        if not project.strip() or len(project) > 100:
            raise ValueError("Invalid project name.")
        if not category.strip() or len(category) > 50:
            raise ValueError("Invalid memory category.")
        item = {
            "id": str(uuid4()), "project": project, "category": category,
            "content": content.strip(),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        await self.database.execute(
            """INSERT INTO project_memory (id, project, category, content, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (item["id"], item["project"], item["category"], item["content"], item["created_at"]),
        )
        return item

    async def search(self, query: str, project: str | None = None) -> list[dict]:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Search query cannot be empty.")
        words = [word for word in query.strip().split() if len(word) > 1][:8]
        clauses = []
        params = []
        for word in words:
            clauses.append("content LIKE ?")
            params.append(f"%{word}%")
        if not clauses:
            raise ValueError("Search query must contain a term with at least two characters.")
        where = "(" + " OR ".join(clauses) + ")"
        if project:
            where += " AND project = ?"
            params.append(project)
        params.append(self.max_results)
        return await self.database.fetch_all(
            f"""SELECT id, project, category, content, created_at
                FROM project_memory WHERE {where}
                ORDER BY created_at DESC LIMIT ?""",
            tuple(params),
        )

    async def list(self, project: str | None = None) -> list[dict]:
        if project:
            return await self.database.fetch_all(
                """SELECT id, project, category, content, created_at
                   FROM project_memory WHERE project = ? ORDER BY created_at DESC LIMIT ?""",
                (project, self.max_results),
            )
        return await self.database.fetch_all(
            """SELECT id, project, category, content, created_at
               FROM project_memory ORDER BY created_at DESC LIMIT ?""",
            (self.max_results,),
        )

    async def delete(self, memory_id: str) -> bool:
        existing = await self.database.fetch_one(
            "SELECT id FROM project_memory WHERE id = ?", (memory_id,)
        )
        if existing is None:
            return False
        await self.database.execute(
            "DELETE FROM project_memory WHERE id = ?", (memory_id,)
        )
        return True


    async def export_markdown(self, project: str = "default", destination: str | None = None) -> dict:
        """Export one project's notes as a Markdown file for Obsidian."""
        import os
        import re
        from pathlib import Path

        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", project):
            raise ValueError("Project name must contain only letters, numbers, hyphens or underscores.")
        root = Path(
            destination or os.getenv(
                "ODYSSEUS_MEMORY_DIR",
                str(Path(__file__).resolve().parents[2] / "memory"),
            )
        ).expanduser().resolve()
        root.mkdir(parents=True, exist_ok=True)
        rows = await self.database.fetch_all(
            """SELECT category, content, created_at FROM project_memory
               WHERE project = ? ORDER BY created_at ASC""",
            (project,),
        )
        lines = [f"# {project} — ODYSSEUS Memory", ""]
        for row in rows:
            lines.extend([
                f"## {row['category']}",
                f"_{row['created_at']}_",
                "",
                row["content"],
                "",
            ])
        target = root / "ODYSSEUS" / f"{project}.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        marker = "<!-- ODYSSEUS MANAGED MEMORY -->"
        content = marker + "\n\n" + "\n".join(lines)
        if target.exists():
            existing = target.read_text(encoding="utf-8")
            if not existing.startswith(marker):
                raise FileExistsError(
                    f"Refusing to overwrite an unmanaged Obsidian note: {target}"
                )
        temporary = target.with_suffix(".md.tmp")
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(target)
        return {"project": project, "path": str(target), "entries": len(rows)}
