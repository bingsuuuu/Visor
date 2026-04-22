"""FinBERT singleton — loads model once, exposes score_text()."""
from __future__ import annotations
import structlog

log = structlog.get_logger()

_finbert = None  # module-level singleton; loaded on first call to get_finbert()


def get_finbert():
    """Return the shared FinBERT pipeline, loading it on first call.

    Model: ProsusAI/finbert (~440 MB download on first run, cached in ~/.cache/huggingface/hub)
    Device: GPU (device=0) if torch.cuda.is_available(), otherwise CPU (device=-1)
    """
    global _finbert
    if _finbert is not None:
        return _finbert
    try:
        import torch
        from transformers import pipeline as hf_pipeline
        device = 0 if torch.cuda.is_available() else -1
        log.info("finbert_loading", device=device)
        _finbert = hf_pipeline(
            "sentiment-analysis",
            model="ProsusAI/finbert",
            tokenizer="ProsusAI/finbert",
            device=device,
            truncation=True,
            max_length=512,
        )
        log.info("finbert_loaded")
    except Exception as exc:
        log.error("finbert_load_failed", error=str(exc))
        raise
    return _finbert


def score_text(text: str) -> float | None:
    """Score a financial text string using FinBERT.

    Returns P(positive) - P(negative) in [-1, 1].
    Returns None if text is empty or whitespace-only.

    Always pass truncation=True + max_length=512 — FinBERT has a hard 512-token limit.
    Pre-truncate to ~1500 chars before calling this function to avoid tokenizer warnings.
    The raw_text stored in DB is truncated to 500 chars (CONTEXT.md decision) — callers
    must prepare raw_text = finbert_input[:500] before calling this function.
    """
    if not text or not text.strip():
        return None
    pipe = get_finbert()
    try:
        # top_k=None returns all 3 label probabilities (positive, negative, neutral)
        result = pipe(text[:1500], top_k=None, truncation=True, max_length=512)
        probs = {r["label"].lower(): r["score"] for r in result}
        return probs.get("positive", 0.0) - probs.get("negative", 0.0)
    except Exception as exc:
        log.error("finbert_score_failed", error=str(exc))
        return None
