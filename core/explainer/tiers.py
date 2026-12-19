"""Provider quality tiers (v9): honest expectations.

Professional YouTube recaps are not made by a 3B model on CPU.
They are made by strong vision models + a human editor approving
the script. Tiers make that explicit and gate the word
"publishable":

- draft:        free local small model (qwen2.5vl:3b, moondream).
                Good for structure/preview. NEVER publishable
                without human script approval.
- good:         local 7B+ vision on GPU (qwen2.5vl:7b,
                llama3.2-vision). Publishable possible with
                gates + review.
- professional: BYOK cloud vision (OpenAI/Anthropic/Gemini/
                OpenRouter frontier models) + human review.
"""
from __future__ import annotations

import shutil
import subprocess
from typing import Any, Dict

CLOUD_PROVIDERS = {"openai", "anthropic", "gemini", "openrouter",
                   "deepseek"}
GOOD_MODELS = ("qwen2.5vl:7b", "qwen2.5-vl:7b", "llama3.2-vision",
               "qwen2.5vl:32b", "qwen2.5vl:72b")


def quality_tier(provider: str, model: str) -> Dict[str, Any]:
    provider = (provider or "").lower()
    model = (model or "").lower()
    if provider in CLOUD_PROVIDERS:
        tier, label = "professional", "Professional (BYOK cloud vision)"
    elif any(model.startswith(m) for m in GOOD_MODELS):
        tier, label = "good", "Good (local 7B+ vision on GPU)"
    elif provider in ("", "none", "mock", "native"):
        tier, label = "draft", "Draft (no vision model)"
    else:
        tier, label = "draft", "Draft (free local small model)"
    return {"tier": tier, "label": label, "provider": provider,
            "model": model,
            "publishable_without_human_review": tier != "draft",
            "advice": {
                "draft": "Preview/structure only. For publishable: "
                         "human-approve the script, or use "
                         "qwen2.5vl:7b on GPU, or a BYOK cloud "
                         "vision key.",
                "good": "Publishable possible when quality gates "
                        "pass; human script review still "
                        "recommended.",
                "professional": "Frontier vision + human review = "
                                "professional workflow.",
            }[tier]}


def detect_hardware() -> Dict[str, Any]:
    gpu, vram_gb = "", 0.0
    exe = shutil.which("nvidia-smi")
    if exe:
        try:
            out = subprocess.run(
                [exe, "--query-gpu=name,memory.total",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=5)
            if out.returncode == 0 and out.stdout.strip():
                name, _, mem = out.stdout.strip().partition(",")
                gpu, vram_gb = name.strip(), float(mem) / 1024.0
        except Exception:
            pass
    return {"gpu": gpu, "vram_gb": round(vram_gb, 1)}


def recommend(hardware: Dict[str, Any] = None) -> Dict[str, Any]:
    hw = hardware or detect_hardware()
    if hw.get("vram_gb", 0) >= 6:
        rec = {"provider": "ollama", "model": "qwen2.5vl:7b",
               "tier": "good",
               "why": f"{hw['gpu']} {hw['vram_gb']}GB VRAM runs "
                      "the 7B vision model: the good tier, free."}
    elif hw.get("vram_gb", 0) >= 3.5:
        rec = {"provider": "ollama", "model": "qwen2.5vl:3b",
               "tier": "draft",
               "why": "GPU VRAM is tight for 7B vision; 3B local "
                      "is draft tier. Human script review or a "
                      "BYOK cloud key lifts it to publishable."}
    else:
        rec = {"provider": "ollama", "model": "qwen2.5vl:3b",
               "tier": "draft",
               "why": "No suitable GPU detected: local 3B is draft "
                      "tier. Use human review, or BYOK cloud "
                      "vision for professional quality."}
    return {**rec, "hardware": hw}
