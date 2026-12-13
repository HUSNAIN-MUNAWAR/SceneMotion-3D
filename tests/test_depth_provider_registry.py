import numpy as np
import pytest

from vision_core.depth.depth_provider import get_depth_provider
from vision_core.depth.provider_registry import DepthProviderRegistry


def test_depth_provider_registry_fallback():
    reg = DepthProviderRegistry()
    assert "fallback" in reg.available()
    assert "midas_optional" not in reg.available()
    provider = reg.create("fallback")
    assert hasattr(provider, "estimate")


def test_unavailable_neural_provider_fails_explicitly():
    with pytest.raises(RuntimeError, match="not auto-downloaded"):
        get_depth_provider("midas")


def test_requested_external_provider_is_not_silently_replaced(tmp_path):
    depth_path = tmp_path / "depth.npy"
    np.save(depth_path, np.ones((4, 4), dtype=np.float32))

    provider = get_depth_provider("external", depth_path=str(depth_path))

    assert provider.name == "external_depth_input"
    assert np.array_equal(provider.predict("unused-frame.png")["depth"], np.ones((4, 4), dtype=np.float32))
