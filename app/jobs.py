"""Runs audiobook builds in the background, one at a time, so the web request returns at once."""
from concurrent.futures import ThreadPoolExecutor
import logging

from .pipeline import AudiobookPipeline, BuildRequest
from .store import Store

log = logging.getLogger("audiobook")


class JobManager:
    def __init__(self, pipeline: AudiobookPipeline, store: Store, workers: int = 1):
        self.pipeline = pipeline
        self.store = store
        # ponytail: one worker keeps the single model busy in order; more workers need more model copies
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="audiobook")

    def submit(self, request: BuildRequest):
        job_id = self.store.create_job()
        future = self._pool.submit(self._run, job_id, request)
        return job_id, future

    def _run(self, job_id: str, request: BuildRequest) -> None:
        try:
            book_id = self.pipeline.run(job_id, request)
            self.store.update_job(job_id, status="done", stage="done", book_id=book_id, message="Ready")
        except Exception as error:   # any failure must reach the user, not die in the thread
            log.exception("job %s failed", job_id)
            self.store.update_job(job_id, status="failed", message=str(error) or error.__class__.__name__)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
