from abc import ABC, abstractmethod
from pathlib import Path


class DepthProvider(ABC):
    name = "base"

    @abstractmethod
    def predict(self, image_path: str | Path) -> dict:
        raise NotImplementedError


def get_depth_provider(name: str = "fallback", **kwargs):
    """Resolve the requested provider without silently substituting pseudo-depth."""
    from .provider_registry import DepthProviderRegistry

    return DepthProviderRegistry().create(name, **kwargs)
