from dataclasses import dataclass
from pathlib import Path
import json
import os

ROOT = Path(__file__).resolve().parents[1]

@dataclass
class Settings:
    runtime: Path = ROOT / 'runtime'
    model_path: str = 'E:/CodexWork/models/Qwen3-0.6B'
    embedding_path: str = 'E:/CodexWork/models/bge-small-zh-v1.5'
    device: str = 'cpu'
    torch_threads: int = 4
    max_new_tokens: int = 384
    chunk_size: int = 400
    chunk_overlap: int = 60
    top_k: int = 3
    min_score: float = 0.5

    @classmethod
    def load(cls):
        config = ROOT / 'config.local.json'
        data = json.loads(config.read_text(encoding='utf-8-sig')) if config.exists() else {}
        data['runtime'] = Path(os.getenv('PRODUCT_AGENT_RUNTIME', str(ROOT / 'runtime'))).resolve()
        settings = cls(**data)
        if not 100 <= settings.chunk_size <= 450 or not 0 <= settings.chunk_overlap < settings.chunk_size:
            raise ValueError('chunk_size 需为 100–450，chunk_overlap 应小于 chunk_size。')
        if not 1 <= settings.top_k <= 8 or not 0 <= settings.min_score <= 1:
            raise ValueError('检索配置无效。')
        return settings
