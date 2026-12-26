"""Single-worker command queue; serializes access to shared browser/backend state."""
from __future__ import annotations

import logging
import queue
import threading
from dataclasses import dataclass
from typing import Callable

log = logging.getLogger(__name__)


@dataclass
class CommandTask:
    command: str
    callback: Callable[[str, str, str | None], None] | None = None


class TaskExecutor:
    """Run backend commands off the UI and microphone threads, one at a time."""

    def __init__(self, handler):
        self.handler = handler
        self.tasks: queue.Queue[CommandTask | None] = queue.Queue()
        self.active = threading.Event()
        self.thread = threading.Thread(target=self._run, name="assistant-task-executor", daemon=True)
        self.thread.start()

    def submit(self, command: str, callback=None) -> None:
        self.tasks.put(CommandTask(command, callback))
        log.info("Command queued: %s", command)

    def _run(self):
        while True:
            task = self.tasks.get()
            if task is None:
                self.tasks.task_done()
                return
            status, error = "completed", None
            self.active.set()
            log.info("Executing queued command: %s", task.command)
            try:
                result = self.handler(task.command)
                if result is False:
                    # Backend stop return is not allowed to stop the listener;
                    # UI voice stop phrases are handled before enqueueing.
                    log.info("Backend returned stop signal for queued command")
            except Exception as ex:
                status, error = "failed", str(ex)
                log.exception("Queued command failed")
            finally:
                if task.callback:
                    try:
                        task.callback(status, task.command, error)
                    except Exception:
                        log.exception("Task completion callback failed")
                self.active.clear()
                self.tasks.task_done()

