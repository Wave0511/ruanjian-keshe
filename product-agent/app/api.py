"""Local FastAPI shell adapted from Relink; product routes replace spreadsheet tasks."""
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Literal
from urllib.parse import urlsplit
import time
import uuid
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool
from app.config import ROOT, Settings
from app.repository import Repository
from core.embeddings import BGEEmbedding
from core.knowledge.store import ManualStore
from core.llm.local_model import MiniMind
from core.orchestrator import build_graph

Scope = Literal['official', 'demo']

class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    scope: Scope = 'official'
    document_id: str = Field(default='', max_length=32)
    session_id: str = Field(default='', max_length=64, pattern=r'^[a-zA-Z0-9-]*$')
    mode: Literal['local', 'extractive'] = 'local'
    top_k: int = Field(default=3, ge=1, le=5)

    @field_validator('question')
    @classmethod
    def nonempty(cls, value):
        if not value.strip():
            raise ValueError('请输入问题。')
        return value.strip()

def create_app(settings=None, embedder=None, model=None):
    settings = settings or Settings.load()
    repo = Repository(settings.runtime)
    embedder = embedder or BGEEmbedding(settings.embedding_path, settings.torch_threads)
    model = model or MiniMind(settings)
    store = ManualStore(settings, repo, embedder)
    graph = build_graph(store, model)
    demo_lock, question_lock = Lock(), Lock()
    app = FastAPI(title='产品智能体', version='0.1.0')
    app.state.store, app.state.repo = store, repo
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=['localhost', '127.0.0.1', 'testserver'])

    @app.middleware('http')
    async def local_browser_requests(request: Request, call_next):
        origin = request.headers.get('origin')
        if origin and request.method not in {'GET', 'HEAD', 'OPTIONS'}:
            parsed = urlsplit(origin)
            if parsed.scheme not in {'http', 'https'} or parsed.hostname not in {'localhost', '127.0.0.1', 'testserver'}:
                return JSONResponse({'detail': '不接受来自其他网站的写入请求。'}, status_code=403)
        return await call_next(request)

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        return JSONResponse({'detail': str(exc).strip("'")}, status_code=404)

    @app.exception_handler(ValueError)
    async def invalid(request, exc):
        return JSONResponse({'detail': str(exc)}, status_code=400)

    @app.get('/api/health')
    def health():
        return {'service': 'product-document-agent', 'online': True, 'model': Path(settings.model_path).name, 'device': settings.device,
                'model_installed': (Path(settings.model_path) / 'model.safetensors').is_file(),
                'embedding_installed': (Path(settings.embedding_path) / 'model.safetensors').is_file(),
                'model_loaded': getattr(model, 'model', None) is not None,
                'embedding': embedder.name, 'top_k': settings.top_k}

    @app.get('/api/documents')
    def documents(scope: Scope = 'official'):
        return repo.list_documents(scope)

    @app.post('/api/documents')
    async def upload(file: UploadFile = File(...), scope: Scope = Form('official'), product: str = Form('', max_length=120)):
        if Path(file.filename or '').suffix.lower() not in {'.pdf', '.docx', '.txt', '.md'}:
            raise ValueError('支持 PDF、DOCX、TXT、MD 文件。')
        try:
            content = await file.read(100 * 1024 * 1024 + 1)
        finally:
            await file.close()
        if len(content) > 100 * 1024 * 1024:
            raise HTTPException(413, '文件超过 100 MB，请拆分后上传。')
        if not question_lock.acquire(blocking=False):
            raise HTTPException(409, '已有建库或问答任务正在处理，请稍后重试。')
        try:
            return await run_in_threadpool(store.ingest, file.filename, content, scope, product)
        except ValueError:
            raise
        except Exception as exc:
            raise HTTPException(400, f'文件解析或建库失败（{type(exc).__name__}）。请检查文件完整性与模型安装。') from exc
        finally:
            question_lock.release()

    @app.get('/api/documents/{doc_id}/chunks')
    def chunks(doc_id: str):
        with store.lock:
            return store.chunks(doc_id)

    @app.get('/api/documents/{doc_id}/original')
    def original(doc_id: str):
        doc = repo.document(doc_id)
        return FileResponse(store.root / doc_id / ('original' + doc['suffix']), filename=doc['name'])

    @app.get('/api/documents/{doc_id}/images/{name}')
    def image(doc_id: str, name: str):
        with store.lock:
            available = {im['file'] for c in store.chunks(doc_id) for im in c['images']}
            if name not in available:
                raise HTTPException(404, '图片不存在。')
            return FileResponse(store.root / doc_id / 'images' / name)

    @app.delete('/api/documents/{doc_id}')
    def delete(doc_id: str):
        store.delete(doc_id)
        return {'deleted': True}

    @app.post('/api/demo')
    def demo():
        with demo_lock:
            existing = repo.list_documents('demo')
            if existing:
                return existing
            path = ROOT / 'examples' / 'demo-manual.docx'
            if not path.exists():
                raise ValueError('示例文件尚未生成，请运行 scripts/create_demo.py。')
            if not question_lock.acquire(blocking=False):
                raise HTTPException(409, '已有建库或问答任务正在处理，请稍后重试。')
            try:
                return [store.ingest(path.name, path.read_bytes(), 'demo', '演示路由器 R1（虚构产品）')]
            finally:
                question_lock.release()

    @app.post('/api/chat')
    def chat(body: Question):
        if not question_lock.acquire(blocking=False):
            raise HTTPException(409, '已有建库或问答任务正在处理，请稍后重试。')
        try:
            started = time.perf_counter()
            state = graph.invoke(body.model_dump())
            run = {**state, 'id': uuid.uuid4().hex, 'session_id': body.session_id or uuid.uuid4().hex,
                   'created_at': datetime.now(timezone.utc).isoformat(),
                   'elapsed_ms': round((time.perf_counter() - started) * 1000)}
            repo.save_run(run)
            return run
        finally:
            question_lock.release()

    @app.get('/api/runs')
    def runs(scope: Scope = 'official'):
        return repo.runs(scope)

    frontend = ROOT / 'frontend' / 'dist'
    if (frontend / 'assets').is_dir():
        app.mount('/assets', StaticFiles(directory=frontend / 'assets'), name='frontend-assets')

    @app.get('/', include_in_schema=False)
    def workspace():
        if (frontend / 'index.html').is_file():
            return FileResponse(frontend / 'index.html')
        return {'message': '请先在 frontend 目录运行 npm run build。'}
    return app

app = create_app()
