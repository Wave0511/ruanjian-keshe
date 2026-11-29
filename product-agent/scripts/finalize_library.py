"""Apply reviewed page metadata to an existing library without rerunning OCR."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import json
import argparse
import faiss
from app.config import Settings, ROOT
from app.repository import Repository
from core.embeddings import BGEEmbedding
from core.knowledge.curation import apply_page_overrides
from core.documents import parse_manual, release_ocr

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--refresh-ocr', default='', help='Reparse manuals whose filenames contain this text; stop the service first')
    args = parser.parse_args()
    settings = Settings.load()
    repo = Repository(settings.runtime)
    embedder = BGEEmbedding(settings.embedding_path, settings.torch_threads)
    report_path = ROOT / 'docs/ingestion-report.json'
    previous = {d['name']: d for d in json.loads(report_path.read_text(encoding='utf8'))} if report_path.exists() else {}
    report = []
    for doc in repo.list_documents('official'):
        folder = settings.runtime / 'manuals' / doc['id']
        chunks = json.loads((folder / 'chunks.json').read_text(encoding='utf8'))
        refreshed = bool(args.refresh_ocr and args.refresh_ocr in doc['name'])
        if refreshed:
            chunks, doc['warnings'] = parse_manual(folder / ('original'+doc['suffix']), folder / 'images', settings.chunk_size, settings.chunk_overlap)
            release_ocr()
        for c in chunks:
            if c['section'].isdigit() or len(c['section']) < 3:
                c['section'] = next((line.strip() for line in c['text'].splitlines() if len(line.strip()) > 2 and not line.strip().isdigit()), c['location'])[:90]
        chunks, changed = apply_page_overrides(doc['name'], folder / ('original'+doc['suffix']), folder / 'images', chunks, ROOT / 'manuals/overrides')
        if changed or refreshed:
            vectors = embedder.encode([c['text'] for c in chunks])
            index = faiss.IndexFlatIP(vectors.shape[1]); index.add(vectors)
            (folder / 'index.faiss').write_bytes(faiss.serialize_index(index).tobytes())
            note = '部分页面使用已核对的章节与图片裁切清单，详见 manuals/overrides。'
            if changed and note not in doc['warnings']: doc['warnings'].append(note)
        (folder / 'chunks.json').write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding='utf8')
        doc['chunks'] = len(chunks)
        doc['images'] = len({im['file'] for c in chunks for im in c['images']})
        with repo.connection() as db:
            db.execute('UPDATE documents SET body=? WHERE id=?', (json.dumps(doc, ensure_ascii=False), doc['id']))
        row = {**previous.get(doc['name'], {}), **doc}
        row.pop('error', None)
        if refreshed: row['ocr_reading_order_refreshed'] = True
        report.append(row)
        print(f"Checked: {doc['name']}, {len(chunks)} chunks, curated={changed}", flush=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')

if __name__ == '__main__': main()
