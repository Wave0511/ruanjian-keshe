from pathlib import Path
from dataclasses import replace
import io
import numpy as np
import pytest
from docx import Document
from fastapi.testclient import TestClient
from app.api import create_app
from app.config import Settings, ROOT
from core.documents import parse_manual, split_text

class TestEmbedding:
    """Small fixture, distinct from the real BGE integration acceptance tests."""
    __test__ = False
    name = 'test-embedding'
    def encode(self, texts, query=False):
        rows = []
        for text in texts:
            v = np.array([text.count(k) for k in ['网络', '电源', '密码', '宇宙']], dtype='float32')
            if not v.any(): v[-1] = 1
            rows.append(v / np.linalg.norm(v))
        return np.array(rows)

class TestModel:
    __test__ = False
    def generate(self, question, evidence):
        return evidence[0]['text'], {'model': 'test', 'generation_ms': 1, 'truncated': False}

@pytest.fixture
def client(tmp_path):
    settings = replace(Settings(), runtime=tmp_path, min_score=.5)
    return TestClient(create_app(settings, TestEmbedding(), TestModel()))

def upload(client, scope='official', content='## 网络\n网络密码至少 8 位。', name='manual.md'):
    response = client.post('/api/documents', data={'scope': scope, 'product': '产品A'}, files={'file': (name, content.encode('utf8'))})
    assert response.status_code == 200, response.text
    return response.json()

def test_empty_and_whitespace(client):
    assert client.post('/api/chat', json={'question': '  '}).status_code == 422
    run = client.post('/api/chat', json={'question': '网络如何连接'}).json()
    assert run['status'] == 'no_evidence'
    assert not run['evidence']

def test_isolation_restart_and_delete(client):
    d = upload(client, 'demo')
    assert client.get('/api/documents?scope=official').json() == []
    assert client.post('/api/chat', json={'question': '网络密码'}).json()['status'] == 'no_evidence'
    run = client.post('/api/chat', json={'question': '网络密码', 'scope': 'demo', 'mode': 'extractive'}).json()
    assert '8' in run['answer']
    app2 = create_app(replace(Settings(), runtime=client.app.state.store.settings.runtime), TestEmbedding(), TestModel())
    c2 = TestClient(app2)
    assert c2.get('/api/runs?scope=demo').json()[0]['id'] == run['id']
    assert c2.post('/api/chat', json={'question': '网络密码', 'scope': 'demo'}).json()['status'] == 'answered'
    assert c2.delete('/api/documents/' + d['id']).status_code == 200
    assert c2.get('/api/documents/' + d['id'] + '/original').status_code == 404
    assert c2.post('/api/chat', json={'question': '网络密码', 'scope': 'demo'}).json()['status'] == 'no_evidence'
    assert c2.get('/api/runs?scope=demo').json()[-1]['evidence'][0]['text']

def test_wrong_scope_and_product_clarification(client):
    doc = upload(client, 'demo')
    run = client.post('/api/chat', json={'question': '网络密码', 'document_id': doc['id'], 'scope': 'official'}).json()
    assert run['status'] == 'error'
    upload(client); upload(client, name='another.md')
    assert client.post('/api/chat', json={'question': '网络密码'}).json()['status'] == 'needs_product'

def test_no_relevant_evidence(client):
    upload(client)
    assert client.post('/api/chat', json={'question': '宇宙'}).json()['status'] == 'no_evidence'

def test_upload_failures_and_origins(client):
    assert client.post('/api/documents', files={'file': ('x.exe', b'fake')}).status_code == 400
    assert client.post('/api/documents', files={'file': ('x.docx', b'corrupted')}).status_code == 400
    assert client.get('/api/documents').json() == []
    assert not list(client.app.state.store.root.iterdir())
    assert client.post('/api/chat', json={'question': '网络'}, headers={'origin': 'https://example.com'}).status_code == 403

def test_docx_images_and_download(client):
    data = (ROOT / 'examples/demo-manual.docx').read_bytes()
    response = client.post('/api/documents', files={'file': ('demo.docx', data)})
    assert response.status_code == 200, response.text
    d = response.json(); chunks = client.get(f'/api/documents/{d["id"]}/chunks').json()
    c = next(c for c in chunks if c['images'])
    assert c['section'] == '连接网线与电源'
    assert len(c['images']) == 1
    assert client.get(f'/api/documents/{d["id"]}/images/{c["images"][0]["file"]}').headers['content-type'].startswith('image/')
    assert client.get(f'/api/documents/{d["id"]}/images/not-allowed.png').status_code == 404
    assert client.get(f'/api/documents/{d["id"]}/original').content == data

def test_model_failure_and_numeric_guard(tmp_path):
    class BadModel:
        def generate(self, *_):
            return '网络密码至少需要 123456789 位。', {'generation_ms': 2, 'truncated': False}
    settings = replace(Settings(), runtime=tmp_path)
    c = TestClient(create_app(settings, TestEmbedding(), BadModel()))
    upload(c)
    result = c.post('/api/chat', json={'question': '网络密码'}).json()
    assert result['status'] == 'grounded_fallback'
    assert '123456789' not in result['answer']
    class BrokenModel:
        def generate(self, *_): raise RuntimeError('测试模型不可用')
    c = TestClient(create_app(settings, TestEmbedding(), BrokenModel()))
    assert c.post('/api/chat', json={'question': '网络密码'}).json()['status'] == 'error'

def test_long_text_preserves_end(tmp_path):
    text = '网络操作说明。' * 120 + '结束标记'
    pieces = split_text(text, 400, 60)
    assert all(len(x) <= 400 for x in pieces)
    assert pieces[-1].endswith('结束标记')


def test_model_refusal_does_not_become_irrelevant_quote(tmp_path):
    class RefusingModel:
        def generate(self, *_):
            return '手册未说明。', {'generation_ms': 1, 'truncated': False}
    c = TestClient(create_app(replace(Settings(), runtime=tmp_path), TestEmbedding(), RefusingModel()))
    upload(c)
    run = c.post('/api/chat', json={'question': '网络产品保修几年'}).json()
    assert run['status'] == 'no_evidence'
    assert run['answer'].startswith('手册未说明')
    assert '至少 8 位' not in run['answer']

def test_text_pdf_locations(tmp_path):
    import pymupdf as fitz
    path = tmp_path / 'manual.pdf'
    with fitz.open() as pdf:
        p = pdf.new_page(); p.insert_text((50, 80), 'NETWORK GUIDE\n' + 'Connect the network cable to WAN. ' * 6)
        pdf.save(path)
    chunks, warnings = parse_manual(path, tmp_path/'images')
    assert chunks[0]['page'] == 1
    assert chunks[0]['images'][0]['file'] == 'page-1.jpg'
    assert 'WAN' in chunks[0]['text']
