"""Batch import official manuals; resume by filename + size, never mix with demo data."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import argparse
import json
import time
import subprocess
from app.config import ROOT, Settings
from app.repository import Repository

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', nargs='?', type=Path, default=ROOT / 'manuals' / 'source')
    parser.add_argument('--file', type=Path)
    args = parser.parse_args()
    settings = Settings.load()
    repo = Repository(settings.runtime)
    store = None
    if args.file:
        from core.embeddings import BGEEmbedding
        from core.knowledge.store import ManualStore
        store = ManualStore(settings, repo, BGEEmbedding(settings.embedding_path, settings.torch_threads))
    existing = {(d['name'], d['size']) for d in repo.list_documents('official')}
    report_path = ROOT / 'docs' / 'ingestion-report.json'
    results = json.loads(report_path.read_text(encoding='utf8')) if report_path.exists() else []
    failed = False
    for path in ([args.file] if args.file else sorted(args.directory.glob('*.pdf'))):
        if (path.name, path.stat().st_size) in existing:
            print(f'Already indexed: {path.name}', flush=True)
            continue
        started = time.perf_counter()
        print(f'Indexing: {path.name}', flush=True)
        if not args.file:
            # Release OCR/transformer working memory between large manuals.
            process = subprocess.run([sys.executable, '-u', '-X', 'utf8', __file__, '--file', str(path)])
            if process.returncode:
                print(f'Import failed: {path.name}; inspect ingestion-report.json', flush=True)
            continue
        try:
            result = store.ingest(path.name, path.read_bytes(), 'official', path.stem.replace('_', ' '))
            result['import_seconds'] = round(time.perf_counter() - started, 2)
            results = [r for r in results if r['name'] != path.name] + [result]
            print(f"  Ready: {result['chunks']} chunks, {result['images']} images, {result['import_seconds']} sec", flush=True)
        except Exception as exc:
            failed = True
            results = [r for r in results if r['name'] != path.name] + [{'name': path.name, 'error': str(exc)}]
            print(f'  Failed: {type(exc).__name__}: {exc}', flush=True)
        report_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf8')
    results = json.loads(report_path.read_text(encoding='utf8')) if report_path.exists() else []
    if failed or (not args.file and any('error' in r for r in results)):
        sys.exit(1)

if __name__ == '__main__':
    main()
