"""In-memory event queue + background flush worker."""

import logging
import threading
from collections import deque
from threading import Lock
from typing import Optional

from ...domain.models import Event
from ...ports.outbound.diagnostics import Diagnostics
from .ingest_batch import IngestBatchUseCase
from .ingest_event import IngestEventUseCase

logger = logging.getLogger("argos.queue")


class EventQueueUseCase:
    """Bounded queue + background worker that flushes via
    :class:`IngestBatchUseCase` in chunks of ``config.batch_size``.

    Delivery semantics are *at-most-once* per event: a flush whose network
    call raises is re-queued and retried on the next tick, but a process
    crash loses events still in memory. Queue overflow drops the oldest
    event (documented in ``docs/limits.md``).
    """

    def __init__(
        self,
        config,
        ingest: IngestEventUseCase,
        batch: IngestBatchUseCase,
        diagnostics: Diagnostics,
    ):
        self._config = config
        self._ingest = ingest
        self._batch = batch
        self._diag = diagnostics

        self._queue: deque = deque()
        self._lock = Lock()
        self._flush_lock = Lock()
        self._stop = threading.Event()
        self._worker: Optional[threading.Thread] = None
        self._closed = False

    def start(self) -> None:
        with self._lock:
            if self._closed:
                return
            if self._worker is not None and self._worker.is_alive():
                return
            self._stop.clear()
            self._worker = threading.Thread(
                target=self._worker_loop,
                name="ArgosBackgroundWorker",
                daemon=True,
            )
            self._worker.start()

    def stop(self, timeout: Optional[float] = None) -> None:
        """Stop the worker and perform a final flush of queued events."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            worker = self._worker
        self._stop.set()
        if worker is not None and worker.is_alive():
            worker.join(timeout=timeout if timeout is not None else self._config.flush_interval + 5)
        # Drain whatever is left (including events the worker did not reach).
        self.flush()

    def enqueue(self, payload: dict, metadata: Optional[dict] = None) -> None:
        with self._lock:
            if self._closed:
                self._diag.warn("[Argos] enqueue after close ignored")
                return
            if self._config.queue_size > 0 and len(self._queue) >= self._config.queue_size:
                self._queue.popleft()
            self._queue.append({"payload": payload, "metadata": metadata or {}})

    def flush(self) -> list[Event]:
        with self._flush_lock:
            with self._lock:
                if not self._queue:
                    return []
                drained = list(self._queue)
                self._queue.clear()

            batch_size = max(1, int(getattr(self._config, "batch_size", 1) or 1))
            out: list[Event] = []
            for offset in range(0, len(drained), batch_size):
                chunk = drained[offset : offset + batch_size]
                payloads = [e["payload"] for e in chunk]
                metadatas = [e["metadata"] for e in chunk]
                try:
                    if len(payloads) == 1:
                        out.append(self._ingest.execute(payloads[0], metadatas[0]))
                    else:
                        out.extend(self._batch.execute(payloads, metadatas))
                except Exception as e:
                    self._diag.warn(f"[Argos] flush failed: {e}")
                    self._requeue(drained[offset:])
                    break
            return out

    def _requeue(self, events: list[dict]) -> None:
        """Put unsent events back at the front, respecting the queue bound."""
        with self._lock:
            capacity = self._config.queue_size
            for event in reversed(events):
                self._queue.appendleft(event)
            while capacity > 0 and len(self._queue) > capacity:
                self._queue.pop()

    def _worker_loop(self) -> None:
        interval = max(0.01, float(self._config.flush_interval))
        while not self._stop.is_set():
            self._stop.wait(interval)
            if self._stop.is_set():
                break
            try:
                self.flush()
            except Exception as e:  # pragma: no cover - defensive
                self._diag.error(f"[Argos] worker error: {e}")
