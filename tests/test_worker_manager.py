
import asyncio

from app.core.worker_manager import WorkerManager


class FakeOrchestrator:
    def __init__(self):
        self.call_count = 0
        self.active_tasks = 0
        self.maximum_active_tasks = 0
        self.lock = asyncio.Lock()

    async def execute_next_task(self):
        async with self.lock:
            self.call_count += 1

            task_number = self.call_count

            if task_number > 4:
                return None

            self.active_tasks += 1

            self.maximum_active_tasks = max(
                self.maximum_active_tasks,
                self.active_tasks,
            )

        try:
            await asyncio.sleep(0.1)

            return {
                "id": f"test-task-{task_number}"
            }

        finally:
            async with self.lock:
                self.active_tasks -= 1


async def main():
    orchestrator = FakeOrchestrator()

    worker = WorkerManager(
        orchestrator=orchestrator,
        worker_count=2,
        poll_interval=0.05,
        restart_delay=0.05,
    )

    original_run_worker = worker._run_worker
    simulated_failure = False

    async def fail_first_worker_once(worker_number):
        nonlocal simulated_failure

        if worker_number == 1 and not simulated_failure:
            simulated_failure = True

            raise RuntimeError(
                "Simulated unexpected worker failure."
            )

        await original_run_worker(worker_number)

    worker._run_worker = fail_first_worker_once

    print("===== TEST WORKER POOL START =====")

    await worker.start()

    assert worker.is_running
    assert len(worker._worker_tasks) == 2

    print("Two workers started: PASSED")

    print("\n===== TEST CONCURRENT EXECUTION =====")

    await asyncio.sleep(0.4)

    assert orchestrator.maximum_active_tasks == 2

    print(
        "Maximum simultaneous executions: "
        f"{orchestrator.maximum_active_tasks}"
    )

    print("Concurrent execution: PASSED")

    print("\n===== TEST WORKER FAILURE RECOVERY =====")

    assert simulated_failure

    assert worker.worker_restart_counts[1] >= 1

    assert worker._worker_tasks[0].done() is False

    assert worker._worker_tasks[1].done() is False

    print(
        "Worker 1 restart count: "
        f"{worker.worker_restart_counts[1]}"
    )

    print("Failed worker restarted: PASSED")
    print("Other worker remained operational: PASSED")

    print("\n===== TEST DUPLICATE START =====")

    original_workers = list(worker._worker_tasks)

    await worker.start()

    assert worker._worker_tasks == original_workers

    print("Duplicate worker pool prevented: PASSED")

    print("\n===== TEST WORKER SHUTDOWN =====")

    await worker.stop()

    assert not worker.is_running
    assert len(worker._worker_tasks) == 0

    print("All workers stopped: PASSED")

    print("\n===== TEST WORKER RESTART =====")

    await worker.start()

    assert worker.is_running
    assert len(worker._worker_tasks) == 2

    await worker.stop()

    print("Worker pool restarted successfully: PASSED")

    print(
        "\n===== ALL WORKER SUPERVISION TESTS PASSED ====="
    )


if __name__ == "__main__":
    asyncio.run(main())
