import threading
import time

import app.store as store
from app.store import JOBS, create_job


def test_pipeline_gate_serializes_jobs(monkeypatch):
    started_first = threading.Event()
    release_first = threading.Event()
    entered = []
    guard = threading.Lock()
    concurrent = {"now": 0, "max": 0}

    def fake_pipeline(input_path, job_dir, progress):
        with guard:
            concurrent["now"] += 1
            concurrent["max"] = max(concurrent["max"], concurrent["now"])
            label = input_path.name
            entered.append(label)
        if label == "first.las":
            started_first.set()
            assert release_first.wait(timeout=10)
        with guard:
            concurrent["now"] -= 1
        return {"points_total": 1}

    monkeypatch.setattr(store, "run_pipeline", fake_pipeline)

    jobs = []
    try:
        first = create_job("first.las", 100)
        first.stage = "queued"
        second = create_job("second.las", 100)
        second.stage = "queued"
        jobs = [first, second]

        t1 = threading.Thread(target=store._run_job, args=(first, first.dir / "first.las"))
        t2 = threading.Thread(target=store._run_job, args=(second, second.dir / "second.las"))
        t1.start()
        assert started_first.wait(timeout=5)
        t2.start()
        time.sleep(0.3)
        # Second job is gated: pipeline not entered, still queued.
        assert entered == ["first.las"]
        assert second.stage == "queued"
        assert not second.done
        release_first.set()
        t1.join(timeout=5)
        t2.join(timeout=5)
        assert not t1.is_alive() and not t2.is_alive()
        assert concurrent["max"] == 1
        assert first.done and second.done
    finally:
        release_first.set()
        for job in jobs:
            JOBS.pop(job.id, None)
