"""Runtime configuration for SolveOnce."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
KNOWLEDGE_DIR = DATA_DIR / "knowledge"
RESULTS_DIR = ROOT / "results"
DOCS_DIR = ROOT / "docs"


def state_dir() -> Path:
    path = Path(os.getenv("SOLVEONCE_STATE_DIR", str(ROOT / ".solveonce")))
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_db_path() -> Path:
    return state_dir() / "state.sqlite3"


def _load_dotenv() -> None:
    """Load a local .env file without overriding variables already set."""
    path = ROOT / ".env"
    if not path.exists():
        return
    try:
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except OSError:
        pass


@dataclass(frozen=True)
class Settings:
    meko_api_key: str = ""
    meko_mcp_url: str = "https://mcp.mekodata.ai/mcp"
    meko_rest_url: str = "https://api.mekodata.ai/api/v1"
    meko_datapack_name: str = "SolveOnce"
    meko_datapack_id: str = ""
    force_local: bool = False
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""

    @property
    def use_meko(self) -> bool:
        return bool(self.meko_api_key.strip()) and not self.force_local

    @property
    def backend_label(self) -> str:
        return "Meko Cloud" if self.use_meko else "Local Meko-compatible mirror (dev mode)"

    @classmethod
    def from_env(cls, **overrides) -> "Settings":
        _load_dotenv()
        values = {
            "meko_api_key": os.getenv("MEKO_API_KEY", "").strip(),
            "meko_mcp_url": os.getenv("MEKO_MCP_URL", "https://mcp.mekodata.ai/mcp").strip(),
            "meko_rest_url": os.getenv("MEKO_REST_URL", "https://api.mekodata.ai/api/v1").strip().rstrip("/"),
            "meko_datapack_name": os.getenv("MEKO_DATAPACK", "SolveOnce").strip(),
            "meko_datapack_id": os.getenv("MEKO_DATAPACK_ID", "").strip(),
            "force_local": os.getenv("MEKO_FORCE_LOCAL", "").lower() in {"1", "true", "yes"},
            "llm_base_url": os.getenv("LLM_BASE_URL", "").strip(),
            "llm_api_key": os.getenv("LLM_API_KEY", "").strip(),
            "llm_model": os.getenv("LLM_MODEL", "").strip(),
        }
        values.update({k: v for k, v in overrides.items() if v is not None})
        return cls(**values)


def estimate_tokens(text: str) -> int:
    """Cheap, transparent token estimator used for reproducible local runs.

    Roughly 4 characters per token. When an LLM provider returns real usage,
    those numbers are used instead.
    """
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)
