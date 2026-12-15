import threading
import time

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.api import artifacts_api, video_api
from backend.app.services import job_service
from backend.app.services.job_store import JobRecord, job_store


def test_upload_ids_are_opaque_and_do_not_overwrite_same_filename(tmp_path, monkeypatch):
    class TempStorage:
        def uploads_dir(self):
            return tmp_path

    monkeypatch.setattr(video_api, "storage", TempStorage())
    client = TestClient(app)

    first = client.post("/api/videos/upload", files={"file": ("scene.mp4", b"first")})
    second = client.post("/api/videos/upload", files={"file": ("scene.mp4", b"second")})

    assert first.status_code == 200
    assert second.status_code == 200
    first_id = first.json()["upload_id"]
    second_id = second.json()["upload_id"]
    assert first_id != second_id
    assert "path" not in first.json()
    assert (tmp_path / first_id).read_bytes() == b"first"
    assert (tmp_path / second_id).read_bytes() == b"second"


def test_unavailable_provider_is_rejected_before_job_creation():
    client = TestClient(app)

    response = client.post(
        "/api/jobs/start",
        json={"source": "sample", "config": {"depth_provider": "midas"}},
    )

    assert response.status_code == 400
    assert "unavailable" in response.json()["detail"].lower()


def test_configured_provider_default_reaches_job_config(monkeypatch):
    settings = job_service.get_settings()
    monkeypatch.setattr(settings, "depth_provider", "fallback_pseudo_depth")

    assert job_service.effective_job_config({})["depth_provider"] == "fallback_pseudo_depth"
    assert job_service.effective_job_config({"depth_provider": "fallback"})["depth_provider"] == "fallback"


def test_cancelled_job_is_a_terminal_api_state(tmp_path):
    job_id = "test_cancelled_job"
    job_store.add(JobRecord(job_id=job_id, video_path=tmp_path / "video.mp4", output_dir=tmp_path))
    client = TestClient(app)

    try:
        response = client.post(f"/api/jobs/{job_id}/cancel")
        status = client.get(f"/api/jobs/{job_id}")

        assert response.status_code == 200
        assert response.json()["status"] == "cancelled"
        assert status.status_code == 200
        assert status.json()["status"] == "cancelled"
    finally:
        job_store.remove(job_id)


def test_artifact_path_traversal_is_a_controlled_client_error(tmp_path, monkeypatch):
    job_id = "test_artifact_path_safety"
    output_dir = tmp_path / "job-output"
    output_dir.mkdir()
    job_store.add(JobRecord(job_id=job_id, video_path=tmp_path / "video.mp4", output_dir=output_dir))

    def reject_unsafe_path(*_parts):
        raise ValueError("Unsafe path traversal attempt")

    monkeypatch.setattr(artifacts_api, "safe_child_path", reject_unsafe_path)
    client = TestClient(app)

    try:
        response = client.get(f"/api/jobs/{job_id}/artifact/%2E%2E%2Fsecret.txt")

        assert response.status_code == 400
        assert response.json()["detail"] == "Unsafe artifact path"
    finally:
        job_store.remove(job_id)


def test_worker_does_not_publish_completed_after_cancellation(tmp_path, monkeypatch):
    video_path = tmp_path / "video.mp4"
    video_path.write_bytes(b"input")
    output_dir = tmp_path / "job-output"

    class TempStorage:
        def new_job_dir(self, prefix="job"):
            output_dir.mkdir()
            return "test_worker_cancel", output_dir

    entered = threading.Event()
    release = threading.Event()

    def fake_pipeline(_video_path, _output_dir, _config, progress_cb):
        entered.set()
        release.wait(timeout=2)
        progress_cb(100, "completed", "should not publish")
        return {"warnings": []}

    monkeypatch.setattr(job_service, "storage", TempStorage())
    monkeypatch.setattr(job_service, "run_pipeline_job", fake_pipeline)
    job = job_service.create_job_for_video(video_path)

    try:
        assert entered.wait(timeout=2)
        job.cancel_event.set()
        release.set()
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline and job.status not in {"cancelled", "failed", "completed"}:
            time.sleep(0.01)
        assert job.status == "cancelled"
    finally:
        job_store.remove(job.job_id)
