from workers.pipeline_worker import _finalize_quality_narrative


def test_depth_warning_is_reflected_in_quality_narrative():
    metrics = {
        "average_inlier_ratio": 0.8,
        "warnings": ["Camera intrinsics are approximate.", "Monocular trajectory uses relative scale."],
    }

    finalized = _finalize_quality_narrative(metrics, ["Offline-safe pseudo-depth; not metric depth."])

    assert "Offline-safe pseudo-depth; not metric depth." in finalized["warnings"]
    assert finalized["quality_narrative"]["likely_failure_reasons"] == finalized["warnings"]
    assert finalized["quality_narrative"]["reconstruction_quality_grade"] == "moderate"
