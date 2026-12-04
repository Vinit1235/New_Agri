"""Hugging Face Spaces (Gradio / ZeroGPU Free) entrypoint for Krishinayan FastAPI app."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import uvicorn

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"

# Ensure working directory and module path point to backend/ so `app.main` and `./soiledge.db` resolve cleanly
os.chdir(BACKEND_DIR)
sys.path = [p for p in sys.path if Path(p).resolve() != ROOT_DIR]
sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402

# Optional ZeroGPU hook when running inside Hugging Face Spaces (ZeroGPU Free tier)
try:
    import spaces  # type: ignore

    @spaces.GPU(duration=15)
    def _zerogpu_ready() -> dict:
        return {"ok": True}

    def _init_zerogpu() -> None:
        from spaces import zero as _spaces_zero  # type: ignore

        if hasattr(_spaces_zero, "startup"):
            _spaces_zero.startup()
            print("[ZeroGPU] Startup hook registered.", flush=True)
except Exception:
    def _init_zerogpu() -> None:
        pass


if __name__ == "__main__":
    _init_zerogpu()
    port = int(os.environ.get("PORT", 7860))
    uvicorn.run(app, host="0.0.0.0", port=port)
