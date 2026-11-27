
import asyncio
import tempfile
from pathlib import Path

from app.database.database import Database


async def main():
    with tempfile.TemporaryDirectory() as temp_dir:
        database_path = Path(temp_dir) / "test_cancellation.db"

        database = Database(database_path)
        await database.initialize()

        print("===== CREATE TEST TASKS =====")

        tasks = [
            ("pending-task", "Pending task", "pending"),
            ("running-task", "Running task", "in_progress"),
            ("completed-task", "Completed task", "completed"),
        ]

        for task_id, title, status in tasks:
            await database.execute(
                """
                INSERT INTO tasks (
                    id, title, description, priority,
                    assigned_to, status, result, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    title,
                    "Cancellation test",
                    "normal",
                    "Developer",
                    status,
                    None,
                    "2026-11-17",
                ),
            )

        print("Created 3 tasks.")

        print("\n===== CREATE EXECUTION HISTORY =====")

        await database.execute(
            """
            INSERT INTO task_executions (
                id, task_id, agent_name, status, started_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                "execution-1",
                "running-task",
                "Developer",
                "in_progress",
                "2026-11-17T10:00:00",
            ),
        )

        await database.execute(
            """
            INSERT INTO task_executions (
                id, task_id, agent_name, status, started_at,
                completed_at, result
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "execution-previous",
                "running-task",
                "Developer",
                "failed",
                "2026-11-17T09:00:00",
                "2026-11-17T09:01:00",
                "Previous attempt failed.",
            ),
        )

        print("Created active and previous execution records.")

        print("\n===== TEST PENDING TASK CANCELLATION =====")

        result = await database.cancel_task("pending-task")
        print(f"Cancellation result: {result}")

        task = await database.fetch_one(
            "SELECT status FROM tasks WHERE id = ?",
            ("pending-task",),
        )

        assert result is True
        assert task["status"] == "cancelled"

        print("Pending task cancelled successfully.")

        print("\n===== TEST RUNNING TASK CANCELLATION =====")

        result = await database.cancel_task("running-task")

        task = await database.fetch_one(
            "SELECT status FROM tasks WHERE id = ?",
            ("running-task",),
        )

        history = await database.fetch_all(
            """
            SELECT status, error, completed_at
            FROM task_executions
            WHERE task_id = ?
            ORDER BY started_at
            """,
            ("running-task",),
        )

        assert result is True
        assert task["status"] == "cancelled"
        assert history[0]["status"] == "failed"
        assert history[1]["status"] == "cancelled"
        assert history[1]["completed_at"] is not None

        print("Running task cancelled successfully.")
        print("Previous execution history preserved.")

        print("\n===== TEST COMPLETED TASK PROTECTION =====")

        result = await database.cancel_task("completed-task")

        assert result is False

        task = await database.fetch_one(
            "SELECT status FROM tasks WHERE id = ?",
            ("completed-task",),
        )

        assert task["status"] == "completed"

        print("Completed task correctly protected.")

        print("\n===== TEST MISSING TASK =====")

        result = await database.cancel_task("missing-task")

        assert result is False

        print("Missing task correctly rejected.")

        print("\n===== ALL DATABASE CANCELLATION TESTS PASSED =====")


if __name__ == "__main__":
    asyncio.run(main())

