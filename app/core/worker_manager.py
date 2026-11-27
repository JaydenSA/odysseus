
import asyncio
import logging

from app.core.orchestrator import Orchestrator


logger = logging.getLogger(__name__)


class WorkerManager:
    """Manages and supervises a configurable pool of workers."""

    def __init__(
        self,
        orchestrator: Orchestrator,
        worker_count: int = 2,
        poll_interval: float = 2.0,
        restart_delay: float = 1.0,
    ):
        if worker_count < 1:
            raise ValueError(
                "Worker count must be at least one."
            )

        if poll_interval <= 0:
            raise ValueError(
                "Poll interval must be greater than zero."
            )

        if restart_delay <= 0:
            raise ValueError(
                "Restart delay must be greater than zero."
            )

        self.orchestrator = orchestrator
        self.worker_count = worker_count
        self.poll_interval = poll_interval
        self.restart_delay = restart_delay

        self._stop_event = asyncio.Event()

        self._worker_tasks: list[
            asyncio.Task
        ] = []

        self._worker_restart_counts = {
            worker_number: 0
            for worker_number in range(
                1,
                worker_count + 1,
            )
        }

    @property
    def is_running(self) -> bool:
        """Check whether at least one worker supervisor is running."""

        return any(
            not task.done()
            for task in self._worker_tasks
        )

    @property
    def worker_restart_counts(self) -> dict[int, int]:
        """Return the number of restarts for each worker."""

        return self._worker_restart_counts.copy()

    async def start(self) -> None:
        """Start the configured worker pool."""

        if self.is_running:
            return

        self._stop_event.clear()
        self._worker_tasks = []

        for worker_number in range(
            1,
            self.worker_count + 1,
        ):
            worker_task = asyncio.create_task(
                self._run_supervised_worker(worker_number),
                name=f"odysseus-worker-{worker_number}",
            )

            self._worker_tasks.append(worker_task)

        logger.info(
            "Started %s ODYSSEUS workers.",
            self.worker_count,
        )

    async def stop(self) -> None:
        """Stop all workers gracefully."""

        if not self._worker_tasks:
            return

        self._stop_event.set()

        await asyncio.gather(
            *self._worker_tasks,
            return_exceptions=True,
        )

        self._worker_tasks.clear()

        logger.info(
            "All ODYSSEUS workers stopped."
        )

    async def _wait_for_next_poll(self) -> None:
        """Wait for the next poll or a shutdown request."""

        try:
            await asyncio.wait_for(
                self._stop_event.wait(),
                timeout=self.poll_interval,
            )
        except asyncio.TimeoutError:
            pass

    async def _wait_for_restart(self) -> None:
        """Wait before restarting a failed worker."""

        try:
            await asyncio.wait_for(
                self._stop_event.wait(),
                timeout=self.restart_delay,
            )
        except asyncio.TimeoutError:
            pass

    async def _run_supervised_worker(
        self,
        worker_number: int,
    ) -> None:
        """Keep an individual worker alive."""

        while not self._stop_event.is_set():
            try:
                await self._run_worker(worker_number)

                if self._stop_event.is_set():
                    return

                logger.warning(
                    "Worker %s stopped unexpectedly.",
                    worker_number,
                )

            except asyncio.CancelledError:
                if self._stop_event.is_set():
                    return

                logger.warning(
                    "Worker %s was interrupted. "
                    "Preparing to restart.",
                    worker_number,
                )

            except Exception:
                logger.exception(
                    "Worker %s crashed unexpectedly.",
                    worker_number,
                )

            if self._stop_event.is_set():
                return

            self._worker_restart_counts[worker_number] += 1

            logger.info(
                "Restarting worker %s in %.2f seconds. "
                "Restart count: %s",
                worker_number,
                self.restart_delay,
                self._worker_restart_counts[worker_number],
            )

            await self._wait_for_restart()

        logger.info(
            "Worker supervisor %s stopped.",
            worker_number,
        )

    async def _run_worker(
        self,
        worker_number: int,
    ) -> None:
        """Continuously retrieve and execute queued tasks."""

        logger.info(
            "Worker %s is online.",
            worker_number,
        )

        try:
            while not self._stop_event.is_set():
                try:
                    task = (
                        await self.orchestrator.execute_next_task()
                    )

                    if task is None:
                        await self._wait_for_next_poll()

                except asyncio.CancelledError:
                    raise

                except Exception:
                    logger.exception(
                        "Worker %s encountered an execution error.",
                        worker_number,
                    )

                    await self._wait_for_next_poll()

        finally:
            logger.info(
                "Worker %s is offline.",
                worker_number,
            )
