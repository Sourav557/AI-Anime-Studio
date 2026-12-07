import pytest

from core.ai.hardware import accelerator_class, onnx_providers, runtime_info
from core.ai.model_registry import ModelRecord, ModelRegistry
from core.ai.routing import ModelRouter, RouteRequest


def registry():
    return ModelRegistry([
        ModelRecord("local-cheap", "Local", "1", "MIT", "tts", "local",
                    100, "cpu", 0.5, 0.0),
        ModelRecord("local-good", "Local", "1", "MIT", "tts", "local",
                    300, "gpu", 0.9, 0.0),
        ModelRecord("cloud-top", "Cloud", "1", "service", "tts", "cloud",
                    0, "cloud", 0.95, 0.02),
        ModelRecord("npu-tts", "NPU", "1", "MIT", "tts", "local",
                    200, "npu", 0.8, 0.0, ) ,
    ])


def test_quality_cheapest_local_first():
    router = ModelRouter(registry())
    assert router.route(RouteRequest("tts", policy="quality")).id == "cloud-top"
    assert router.route(RouteRequest("tts", policy="cheapest")).id == "local-cheap"
    assert router.route(
        RouteRequest("tts", policy="local_first")).id == "local-good"


def test_privacy_and_cost():
    router = ModelRouter(registry())
    assert router.route(
        RouteRequest("tts", privacy="local")).provider == "local"
    assert router.route(
        RouteRequest("tts", max_cost=0.001)).id.startswith("local")
    with pytest.raises(LookupError):
        router.route(RouteRequest("tts", privacy="cloud", max_cost=0.001))


def test_npu_filter():
    router = ModelRouter(registry())
    assert router.route(
        RouteRequest("tts", hardware="npu")).id == "npu-tts"
    with pytest.raises(LookupError):
        router.route(RouteRequest("video", policy="quality"))


def test_hardware_runtime_reports_truthfully():
    info = runtime_info()
    assert "providers" in info
    assert info["best"] in ("npu", "gpu", "cpu", "unavailable")
    assert accelerator_class("DmlExecutionProvider") == "npu"
    providers = onnx_providers("npu")
    if "CPUExecutionProvider" in info["providers"]:
        assert providers[-1] == "CPUExecutionProvider"
