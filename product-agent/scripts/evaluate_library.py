"""Real BGE retrieval and selected local-generation acceptance checks."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import json
import time
import argparse
import faiss
import numpy as np
from app.config import Settings, ROOT
from app.repository import Repository
from core.embeddings import BGEEmbedding
from core.knowledge.store import ManualStore
from core.llm.local_model import MiniMind
from core.orchestrator import build_graph

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--retrieval-only', action='store_true')
    parser.add_argument('--model', help='Local model directory; saves a separate report when specified')
    args = parser.parse_args()
    settings = Settings.load()
    if args.model:
        settings.model_path = args.model
    repo = Repository(settings.runtime)
    docs = repo.list_documents('official')
    store = ManualStore(settings, repo, BGEEmbedding(settings.embedding_path, settings.torch_threads))
    graph = build_graph(store, MiniMind(settings))
    cases = [
        ('TP-LINK', '如何设置无线名称和无线密码？', ['无线名称', '无线密码'], [32]),
        ('石头', '怎样连接石头 APP？', ['扫码连接', '上盖', '2.4'], [11]),
        ('美的', '使用电饭煲时有哪些安全注意事项？', ['安全'], [10, 11]),
        ('宇树', '使用机器人时有哪些安全注意事项？', ['安全'], [4]),
        ('WATCH', '如何给手表充电？', ['充电'], [41]),
        ('ThinkPad', '如何使用指纹登录？', ['指纹'], [51]),
        ('Osmo_Pocket', '怎样激活设备？', ['激活'], [11]),
        ('TP-LINK', '火星上有多少外星人？', [], []),
    ]
    inventory = json.loads((ROOT/'docs/manual-inventory.json').read_text(encoding='utf8'))
    expected_names = {d['name'] for d in inventory}
    assert expected_names == {d['name'] for d in docs}, 'Library does not match supplied manual inventory'
    integrity = []
    for doc in docs:
        folder = settings.runtime/'manuals'/doc['id']
        chunks = store.chunks(doc['id'])
        index = faiss.deserialize_index(np.frombuffer((folder/'index.faiss').read_bytes(), dtype='uint8'))
        assert index.ntotal == len(chunks) == doc['chunks'], doc['name']
        assert (folder/('original'+doc['suffix'])).stat().st_size == doc['size'], doc['name']
        pictures = {im['file'] for c in chunks for im in c['images']}
        assert all((folder/'images'/name).is_file() for name in pictures), doc['name']
        integrity.append({'name':doc['name'], 'chunks':len(chunks), 'linked_images':len(pictures),
                          'ocr_pages':len({c.get('page') for c in chunks if c.get('ocr')}), 'files_present':True})
    result = {'documents': len(docs), 'pages':sum(d['pages'] for d in inventory), 'model': settings.model_path,
              'integrity':integrity, 'retrieval': [], 'generation': []}
    filename = f'library-evaluation-{Path(args.model).name}.json' if args.model else 'library-evaluation.json'
    output = ROOT/'docs'/filename
    if args.retrieval_only and output.exists():
        result['generation'] = json.loads(output.read_text(encoding='utf8')).get('generation', [])
    def save(): output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    for product, question, terms, pages in cases:
        doc = next(d for d in docs if product in d['name'])
        for k in (1, 3):
            started = time.perf_counter()
            hits = store.search(question, 'official', doc['id'], k)
            content = '\n'.join(h['text'] for h in hits)
            row = {'product': doc['name'], 'question': question, 'top_k': k,
                   'elapsed_ms': round((time.perf_counter()-started)*1000),
                   'expected_terms': terms, 'terms_present': all(t in content for t in terms) if terms else not hits,
                   'expected_pages':pages, 'page_hit':any(h.get('page') in pages for h in hits) if pages else not hits,
                   'evidence': hits}
            result['retrieval'].append(row)
            print(json.dumps({key:value for key,value in row.items() if key != 'evidence'}, ensure_ascii=False), flush=True)
            save()
    if args.retrieval_only:
        return
    for product, question in [('石头', '怎样连接石头 APP？'), ('TP-LINK', '如何设置无线名称和无线密码？'), ('TP-LINK', '这台路由器保修几年？')]:
        doc = next(d for d in docs if product in d['name'])
        started = time.perf_counter()
        run = graph.invoke({'question': question, 'scope':'official', 'document_id':doc['id'], 'mode':'local', 'top_k':3})
        run['elapsed_ms'] = round((time.perf_counter()-started)*1000)
        result['generation'].append(run)
        print(json.dumps({'question':question, 'answer':run['answer'], 'status':run['status'], 'ms':run['elapsed_ms']}, ensure_ascii=False), flush=True)
        save()

if __name__ == '__main__': main()
