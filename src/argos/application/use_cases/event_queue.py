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
    """Bounded queue + background worker that flushes via [[IngestBatchUseCase]]."""

    def __init__(
        self,
        config,
        ingest: IngestEventUseCase,
        batch:  IngestBatchUseCase,
        diagnostics: Diagnostics,
    ):
        self._config = config
        self._ingest = ingest
        self._batch  = batch
        self._diag   = diagnostics

        self._queue: deque = deque()
        self._lock  = Lock()
        self._stop  = threading.Event()
        self._worker: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            return
        self._stop.clear()
        self._worker = threading.Thread(
            target=self._worker_loop,
            name="ArgosBackgroundWorker",
            daemon=True,
        )
        self._worker.start()

    def stop(self) -> None:
        self._stop.set()
        # Don't wait for worker; daemon will exit with process.

    def enqueue(self, payload: dict, metadata: Optional[dict] = None) -> None:
        with self._lock:
            if len(self._queue) >= self._config.queue_size:
                self._queue.popleft()
            self._queue.append({"payload": payload, "metadata": metadata or {}})

    def flush(self) -> list[Event]:
        with self._lock:
            if not self._queue:
                return []
            drained = list(self._queue)
            self._queue.clear()
        payloads  = [e["payload"]  for e in drained]
        metadatas = [e["metadata"] for e in drained]
        try:
            if len(payloads) == 1:
                return [self._ingest.execute(payloads[0], metadatas[0])]
            return self._batch.execute(payloads, metadatas)
        except Exception as e:
            self._diag.warn(f"[Argos] flush failed: {e}")
            return []

    def _worker_loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._stop.wait(self._config.flush_interval)
                self.flush()
            except Exception as e:
                self._diag.error(f"[Argos] worker error: {e}")
