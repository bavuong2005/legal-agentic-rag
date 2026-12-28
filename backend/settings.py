"""Paths are independent of the caller's working directory."""

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
ARTIFACTS = ROOT / "artifacts"


def require_commit(revision):
    if not revision or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Expected a full 40-character Hugging Face commit SHA")
    return revision


def model_settings():
    from dotenv import dotenv_values

    configured = {**dotenv_values(ROOT / ".env"), **os.environ}
    return {
        "model": configured.get("GEMINI_MODEL"),
        "key": configured.get("GEMINI_API_KEY"),
    }
