"""Training eval set: every observed explainer flaw as a case.

This is the engine's training: rules + regression cases, not
fine-tuning. Each case encodes a real defect the user caught
(double sound, sword over fist, city over device, rain over the
old woman, face line over airship, title-card hook, truncated
lines, identity churn, content-free lines). The harness checks
the current checkers/clause generator against them; publishable
requires the eval to pass.
"""
from core.explainer.eval.cases import CASES, run_eval

__all__ = ["CASES", "run_eval"]
