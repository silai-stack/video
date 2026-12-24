from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / ".env"
DEFAULT_BASE_URL = "https://creative.tokenfree.dev"


def load_env() -> Path:
    load_dotenv(ENV_PATH, override=False)
    return ENV_PATH


def _mask(value: str) -> str:
    if not value:
        return "(空)"
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}...{value[-4:]}"


@dataclass(frozen=True)
class Settings:
    api_key: str
    base_url: str

    @classmethod
    def from_env(cls) -> "Settings":
        load_env()
        base = os.environ.get("TOKENFREE_BASE_URL", "").strip() or DEFAULT_BASE_URL
        return cls(
            api_key=os.environ.get("TOKENFREE_API_KEY", "").strip(),
            base_url=base.rstrip("/"),
        )

    def missing(self) -> list[str]:
        missing = []
        if not ENV_PATH.exists():
            missing.append(f"缺少文件 {ENV_PATH}")
        if not self.api_key:
            missing.append("TOKENFREE_API_KEY 未填写")
        if not self.base_url.startswith("https://"):
            missing.append(f"TOKENFREE_BASE_URL 无效: {self.base_url}")
        return missing

    def public_dict(self) -> dict:
        return {
            "env_file": str(ENV_PATH),
            "env_exists": ENV_PATH.exists(),
            "TOKENFREE_API_KEY": _mask(self.api_key),
            "TOKENFREE_BASE_URL": self.base_url,
            "models_url": f"{self.base_url}/v1/models",
            "submit_url": f"{self.base_url}/v1/videos",
        }
