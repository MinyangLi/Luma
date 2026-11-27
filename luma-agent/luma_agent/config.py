import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env():
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                name, value = line.split("=", 1)
                os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


class Config:
    def __init__(self):
        self.llm_url = os.getenv("LLM_BASE_URL", "").rstrip("/")
        self.llm_key = os.getenv("LLM_API_KEY", "")
        self.llm_model = os.getenv("LLM_MODEL", "")
        self.vision_url = os.getenv("VISION_BASE_URL", "").rstrip("/")
        self.vision_key = os.getenv("VISION_API_KEY", "")
        self.vision_model = os.getenv("VISION_MODEL", "qwen4-max")
        self.embedding_url = os.getenv("EMBEDDING_BASE_URL", "").rstrip("/")
        self.embedding_key = os.getenv("EMBEDDING_API_KEY", "")
        self.embedding_model = os.getenv("EMBEDDING_MODEL", "")
        self.timeout = max(1, min(180, float(os.getenv("API_TIMEOUT_SECONDS", "120"))))
        self.db = ROOT / os.getenv("LUMA_DB", "data/luma.sqlite3")
        self.port = int(os.getenv("LUMA_PORT", "8787"))

    @property
    def llm_enabled(self):
        return bool(self.llm_url and self.llm_key and self.llm_model)

    @property
    def embedding_enabled(self):
        return bool(self.embedding_url and self.embedding_key and self.embedding_model)

    @property
    def vision_enabled(self):
        return bool(self.vision_url and self.vision_key and self.vision_model)
