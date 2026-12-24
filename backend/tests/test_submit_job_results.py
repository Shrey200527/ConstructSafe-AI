"""Tests for backend/scripts/submit_job_results.py (worker adapter)."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from scripts.submit_job_results import (
    build_envelope,
    is_full_envelope,
    load_payload,
    main,
    submit_results,
)

FINALIZE_OUTPUT = {
    "video_id": "test-video",
    "incidents": [],
    "safety_score": {"score": None, "status": "INSUFFICIENT_COVERAGE"},
    "risk_assessments": [],
}


def _write(tmp_path: Path, payload: dict) -> Path:
    path = tmp_path / "results.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_is_full_envelope_detects_result_key() -> None:
    assert is_full_envelope({"result": {}}) is True
    assert is_full_envelope(FINALIZE_OUTPUT) is False
    assert is_full_envelope(["not", "a", "dict"]) is False


def test_build_envelope_wraps_finalize_output() -> None:
    envelope = build_envelope(FINALIZE_OUTPUT, coverage_verified=False, frames_processed=42)
    assert envelope == {
        "coverage_verified": False,
        "frames_processed": 42,
        "result": FINALIZE_OUTPUT,
    }


def test_load_payload_bare_finalize_requires_envelope_flags(tmp_path: Path) -> None:
    path = _write(tmp_path, FINALIZE_OUTPUT)
    with pytest.raises(ValueError, match="requires"):
        load_payload(path, coverage_verified=None, frames_processed=None)
    with pytest.raises(ValueError, match="requires"):
        load_payload(path, coverage_verified=False, frames_processed=None)


def test_load_payload_bare_finalize_builds_envelope(tmp_path: Path) -> None:
    path = _write(tmp_path, FINALIZE_OUTPUT)
    envelope = load_payload(path, coverage_verified=True, frames_processed=7)
    assert envelope["coverage_verified"] is True
    assert envelope["frames_processed"] == 7
    assert envelope["result"] == FINALIZE_OUTPUT


def test_load_payload_full_envelope_passes_through(tmp_path: Path) -> None:
    envelope = {"coverage_verified": True, "frames_processed": 3, "result": FINALIZE_OUTPUT}
    path = _write(tmp_path, envelope)
    assert load_payload(path, coverage_verified=None, frames_processed=None) == envelope


def test_submit_results_posts_to_job_results_endpoint() -> None:
    job_id = uuid4()
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content)
        captured["token"] = request.headers.get("X-Worker-Token")
        return httpx.Response(200, json={"status": "COMPLETED", "replayed": False})

    transport = httpx.MockTransport(handler)
    response = submit_results(
        api_base_url="http://testserver/",
        job_id=job_id,
        payload={"coverage_verified": False, "frames_processed": 1, "result": {}},
        worker_token="unit-test-secret",
        transport=transport,
    )
    assert response.status_code == 200
    assert captured["url"] == f"http://testserver/api/v1/jobs/{job_id}/results"
    assert captured["body"]["frames_processed"] == 1
    assert captured["token"] == "unit-test-secret"


def test_main_returns_error_for_missing_file(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    exit_code = main(
        [
            "--job-id",
            str(uuid4()),
            "--file",
            str(tmp_path / "does-not-exist.json"),
            "--coverage-unverified",
            "--frames-processed",
            "5",
        ]
    )
    assert exit_code == 2
    assert "error:" in capsys.readouterr().err
