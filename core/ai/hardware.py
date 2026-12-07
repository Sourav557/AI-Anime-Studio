"""Hardware and ONNX execution-provider discovery.

No model is downloaded or benchmarked here; this reports what the installed
runtime can actually execute.
"""
from __future__ import annotations


_ACCELERATORS = {
    "DmlExecutionProvider": "npu",
    "QNNExecutionProvider": "npu",
    "CoreMLExecutionProvider": "npu",
    "OpenVINOExecutionProvider": "npu",
    "CUDAExecutionProvider": "gpu",
    "ROCMExecutionProvider": "gpu",
    "TensorrtExecutionProvider": "gpu",
    "CPUExecutionProvider": "cpu",
}


def available_providers() -> list[str]:
    try:
        import onnxruntime
        return list(onnxruntime.get_available_providers())
    except Exception:
        return []


def accelerator_class(provider: str) -> str:
    return _ACCELERATORS.get(provider, "unknown")


def runtime_info() -> dict:
    providers = available_providers()
    classes = [accelerator_class(item) for item in providers]
    if "npu" in classes:
        best = "npu"
    elif "gpu" in classes:
        best = "gpu"
    elif providers:
        best = "cpu"
    else:
        best = "unavailable"
    return {
        "providers": providers,
        "best": best,
        "npu": "npu" in classes,
        "gpu": "gpu" in classes,
    }


def onnx_providers(preferred: str = "auto") -> list[str]:
    """Return a provider list with CPU always last."""
    providers = available_providers()
    if not providers:
        return []
    cpu = ["CPUExecutionProvider"] if "CPUExecutionProvider" in providers else []
    accel = [item for item in providers if item not in cpu]
    if preferred == "cpu":
        return cpu or providers
    if preferred == "npu":
        chosen = [item for item in accel
                  if accelerator_class(item) == "npu"]
    elif preferred == "gpu":
        chosen = [item for item in accel
                  if accelerator_class(item) == "gpu"]
    else:
        chosen = accel
    return chosen + cpu
