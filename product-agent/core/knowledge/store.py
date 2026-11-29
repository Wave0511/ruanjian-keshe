from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
import json
import shutil
import uuid
import re
import faiss
import numpy as np

from core.documents import parse_manual, release_ocr
from core.knowledge.curation import apply_page_overrides
from app.config import ROOT
from core.knowledge.lightweight_rag import _vector_features, _cosine


class ManualStore:
    def __init__(self, settings, repo, embedder):
        self.settings, self.repo, self.embedder = settings, repo, embedder
        self.root = settings.runtime / 'manuals'
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = RLock()
        self.indexes = {}

    def ingest(self, filename: str, content: bytes, scope: str, product: str):
        doc_id = uuid.uuid4().hex
        folder = self.root / doc_id
        folder.mkdir()
        original = folder / ('original' + Path(filename).suffix.lower())
        try:
            original.write_bytes(content)
            chunks, warnings = parse_manual(original, folder / 'images', self.settings.chunk_size, self.settings.chunk_overlap)
            release_ocr()
            if original.suffix == '.pdf':
                chunks, curated = apply_page_overrides(filename, original, folder / 'images', chunks, ROOT / 'manuals' / 'overrides')
                if curated:
                    warnings.append('部分页面使用已核对的章节与图片裁切清单，详见 manuals/overrides。')
            vectors = self.embedder.encode([c['text'] for c in chunks])
            index = faiss.IndexFlatIP(vectors.shape[1])
            index.add(vectors)
            # FAISS Windows C++ file I/O does not support all Unicode paths.
            (folder / 'index.faiss').write_bytes(faiss.serialize_index(index).tobytes())
            (folder / 'chunks.json').write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding='utf8')
            document = {'id': doc_id, 'scope': scope, 'name': Path(filename.replace('\\', '/')).name,
                        'product': product.strip() or Path(filename).stem, 'chunks': len(chunks),
                        'images': len({im['file'] for c in chunks for im in c['images']}),
                        'size': len(content), 'warnings': warnings, 'embedding': self.embedder.name,
                        'created_at': datetime.now(timezone.utc).isoformat(), 'suffix': original.suffix}
            with self.lock:
                self.repo.add_document(document)
                self.indexes[doc_id] = index
            return document
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        finally:
            release_ocr()

    def chunks(self, doc_id):
        self.repo.document(doc_id)
        return json.loads((self.root / doc_id / 'chunks.json').read_text(encoding='utf8'))

    def delete(self, doc_id):
        with self.lock:
            self.repo.document(doc_id)
            folder = self.root / doc_id
            # IDs originate in SQLite, never from user-provided filesystem paths.
            self.repo.delete_document(doc_id)
            self.indexes.pop(doc_id, None)
            shutil.rmtree(folder, ignore_errors=True)

    def search(self, question, scope, document_id='', top_k=3):
        with self.lock:
            docs = self.repo.list_documents(scope)
            if document_id:
                docs = [d for d in docs if d['id'] == document_id]
                if not docs:
                    raise ValueError('所选文档不存在或不属于当前资料空间。')
            if not docs:
                return []
            query = self.embedder.encode([question], query=True)
            lexical = _vector_features(question)
            normalized_question = re.sub(r'\W+', '', question.lower())
            results = []
            for doc in docs:
                if doc['embedding'] != self.embedder.name:
                    raise ValueError('索引嵌入模型与当前配置不一致，请重新导入。')
                index = self.indexes.get(doc['id'])
                if index is None:
                    data = np.frombuffer((self.root / doc['id'] / 'index.faiss').read_bytes(), dtype='uint8')
                    index = self.indexes[doc['id']] = faiss.deserialize_index(data)
                chunks = self.chunks(doc['id'])
                scores, indices = index.search(query, min(len(chunks), max(top_k * 3, 8)))
                for semantic, idx in zip(scores[0], indices[0]):
                    if idx < 0:
                        continue
                    chunk = chunks[int(idx)]
                    # Short explicit chapter names (e.g. 激活) can be diluted in
                    # a long mixed PDF chunk. Keep them with a stricter lexical anchor.
                    heading_match = any(2 <= len(line.strip()) <= 24 and
                                        re.sub(r'\W+', '', line.lower().strip()) in normalized_question
                                        and len(re.sub(r'\W+', '', line.strip())) >= 2
                                        for line in [chunk['section'], *chunk['text'].splitlines()])
                    threshold = max(0.4, self.settings.min_score - 0.1) if heading_match else self.settings.min_score
                    if float(semantic) < threshold:
                        continue
                    lexical_score = _cosine(lexical, _vector_features(chunk['section'] + ' ' + chunk['text']))
                    score = 0.85 * float(semantic) + 0.15 * lexical_score
                    if heading_match and float(semantic) < self.settings.min_score:
                        score += 0.15
                    results.append({**chunk, 'document_id': doc['id'], 'document_name': doc['name'],
                                    'product': doc['product'], 'score': round(score, 4), 'semantic_score': round(float(semantic), 4),
                                    'images': [{**im, 'url': f'/api/documents/{doc["id"]}/images/{im["file"]}'} for im in chunk['images']]})
            results.sort(key=lambda x: x['score'], reverse=True)
            return results[:top_k]
