from pathlib import Path
from threading import RLock
import numpy as np


class BGEEmbedding:
    """Local BGE CLS pooling with normalized vectors, matching the model card."""
    name = 'BAAI/bge-small-zh-v1.5'

    def __init__(self, path: str, threads=4):
        self.path, self.threads = path, threads
        self.model = self.tokenizer = None
        self.lock = RLock()

    def encode(self, texts: list[str], query=False) -> np.ndarray:
        import torch
        from transformers import AutoModel, AutoTokenizer
        with self.lock:
            if self.model is None:
                if not (Path(self.path) / 'model.safetensors').exists():
                    raise ValueError('BGE 模型未安装，请运行 scripts/download_models.py。')
                torch.set_num_threads(self.threads)
                self.tokenizer = AutoTokenizer.from_pretrained(self.path, local_files_only=True, trust_remote_code=False)
                self.model = AutoModel.from_pretrained(self.path, local_files_only=True, trust_remote_code=False).eval()
            result = []
            prefix = '为这个句子生成表示以用于检索相关文章：' if query else ''
            for start in range(0, len(texts), 16):
                batch = [prefix + t for t in texts[start:start + 16]]
                encoded = self.tokenizer(batch, padding=True, truncation=False, return_tensors='pt')
                if encoded['input_ids'].shape[1] > 512:
                    raise ValueError('片段超过 BGE 的 512 token 上限，请减小 chunk_size 后重新导入。')
                with torch.inference_mode():
                    vectors = self.model(**encoded).last_hidden_state[:, 0]
                    vectors = torch.nn.functional.normalize(vectors, p=2, dim=1)
                result.append(vectors.cpu().numpy().astype('float32'))
            return np.concatenate(result)
