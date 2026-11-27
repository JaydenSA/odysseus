
import asyncio
import tempfile
from pathlib import Path

from app.database.database import Database
from app.core.task_manager import TaskManager


async def main():
    with tempfile.TemporaryDirectory() as temp_dir:

        database_path = Path(temp_dir) / "test_odysseus.db"

        database = Database(database_path)
        await database.initialize()

        task_manager = TaskManager(database)

        print("===== CREATE TEST TASK =====")

        task = await task_manager.create_task(
            title="Concurrent Task Claim Test",
            description="Verify that only one request can claim a task.",
            priority="high",
        )

        print(f"Task ID: {task.id}")
        print(f"Initial status: {task.status}")

        print("\n===== ATTEMPT TWO SIMULTANEOUS CLAIMS =====")

        results = await asyncio.gather(
            task_manager.claim_task(task.id),
            task_manager.claim_task(task.id),
        )

        successful_claims = [
            result for result in results
            if result is not None
        ]

        rejected_claims = [
            result for result in results
            if result is None
        ]

        print(f"Successful claims: {len(successful_claims)}")
        print(f"Rejected claims: {len(rejected_claims)}")

        assert len(successful_claims) == 1, (
            "Expected exactly one successful claim."
        )

        assert len(rejected_claims) == 1, (
            "Expected exactly one rejected claim."
        )

        print("\n===== VERIFY FINAL TASK STATUS =====")

        final_task = await task_manager.get_task(task.id)

        print(f"Final status: {final_task.status}")

        assert final_task.status == "in_progress", (
            "Expected task status to be in_progress."
        )

        print("\n===== VERIFY ADDITIONAL CLAIM IS REJECTED =====")

        third_claim = await task_manager.claim_task(task.id)

        print(f"Third claim accepted: {third_claim is not None}")

        assert third_claim is None, (
            "A task that is already in progress must not be claimed again."
        )

        print("\n===== ALL TASK LOCKING TESTS PASSED =====")


if __name__ == "__main__":
    asyncio.run(main())

