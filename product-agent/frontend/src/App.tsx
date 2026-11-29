import { useEffect, useRef, useState } from 'react';
import { Activity, ArrowUp, BookOpen, CheckCircle2, ChevronRight, Download, FileText, GitBranch, Image as ImageIcon, Loader2, MessageSquare, Plus, RefreshCw, Search, Settings, Trash2, UploadCloud, X } from 'lucide-react';

type Scope = 'official' | 'demo';
type Manual = { id: string; name: string; product: string; chunks: number; images: number; size: number; warnings: string[]; created_at: string };
type Picture = { file: string; caption: string; url: string; kind: string };
type Evidence = { id: string; document_id: string; document_name: string; section: string; location: string; text: string; score: number; images: Picture[] };
type Run = { id: string; question: string; answer: string; status: string; session_id: string; document_id?: string; scope: Scope; evidence: Evidence[]; warning?: string; elapsed_ms: number; created_at: string; events: { node: string; message: string; ms?: number }[]; model_call?: { model?: string; device?: string; input_tokens?: number; output_tokens?: number; generation_ms?: number } };
type Health = { online?: boolean; model?: string; device?: string; embedding?: string; model_installed?: boolean; embedding_installed?: boolean; model_loaded?: boolean };
const titles: Record<string, string> = { chat: '产品问答', knowledge: '文档知识库', runs: '运行记录', settings: '运行设置' };
const statuses: Record<string, string> = { answered: '模型回答', extractive: '手册原文', no_evidence: '缺少依据', error: '处理失败', grounded_fallback: '已回退原文', needs_product: '待选择产品' };
const date = (value: string) => new Date(value).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });

// Request/error handling retained from Relink's App.tsx.
async function api(path: string, method = 'GET', body?: unknown) {
  const response = await fetch('/api' + path, { method, ...(body instanceof FormData ? { body } : body !== undefined ? { body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } } : {}) });
  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(typeof error.detail === 'string' ? error.detail : Array.isArray(error.detail) ? error.detail.map((x: { msg: string }) => x.msg).join('；') : '请求失败，请重试。');
  }
  return response.json();
}

export default function App() {
  const [nav, setNav] = useState('chat');
  const [scope, setScope] = useState<Scope>('official');
  const [docs, setDocs] = useState<Manual[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [health, setHealth] = useState<Health>({});
  const [selected, setSelected] = useState('');
  const [session, setSession] = useState<string>(() => crypto.randomUUID());
  const [question, setQuestion] = useState('');
  const [mode, setMode] = useState('local');
  const [topK, setTopK] = useState(3);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [active, setActive] = useState<Run | null>(null);
  const [search, setSearch] = useState('');
  const [preview, setPreview] = useState<{ doc: Manual; chunks: Evidence[] } | null>(null);
  const [lightbox, setLightbox] = useState<Picture | null>(null);
  const uploadDialog = useRef<HTMLDialogElement>(null);
  const imageDialog = useRef<HTMLDialogElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [product, setProduct] = useState('');
  const bottom = useRef<HTMLDivElement>(null);
  const conversation = runs.filter(r => r.session_id === session).slice().reverse();

  useEffect(() => {
    let cancelled = false;
    Promise.all([api(`/documents?scope=${scope}`), api(`/runs?scope=${scope}`), api('/health')]).then(([d, r, h]) => {
      if (!cancelled) { setDocs(d); setRuns(r); setHealth(h); }
    }).catch(e => { if (!cancelled) setError(e.message); });
    return () => { cancelled = true; };
  }, [scope]);
  useEffect(() => {
    const panel = bottom.current?.parentElement;
    const latest = bottom.current?.previousElementSibling;
    if (panel && latest?.classList.contains('exchange')) panel.scrollTop += latest.getBoundingClientRect().top - panel.getBoundingClientRect().top;
  }, [runs]);
  useEffect(() => { if (lightbox) imageDialog.current?.showModal(); }, [lightbox]);

  async function refresh() {
    const [d, r, h] = await Promise.all([api(`/documents?scope=${scope}`), api(`/runs?scope=${scope}`), api('/health')]);
    setDocs(d); setRuns(r); setHealth(h);
  }
  async function action(label: string, fn: () => Promise<void>) {
    setBusy(label); setError('');
    try { await fn(); } catch (e) { setError(e instanceof Error ? e.message : '操作失败，请重试。'); }
    finally { setBusy(''); }
  }
  function changeScope(next: Scope) {
    setScope(next); setDocs([]); setRuns([]); setActive(null); setPreview(null); setSelected(''); setSession(crypto.randomUUID()); setError('');
  }
  function newChat() { setSession(crypto.randomUUID()); setActive(null); setQuestion(''); }
  async function ask(e: React.FormEvent) {
    e.preventDefault();
    if (!question.trim() || busy) return;
    await action('正在检索手册并组织回答…', async () => {
      const run = await api('/chat', 'POST', { question, scope, document_id: selected, session_id: session, mode, top_k: topK });
      setRuns(current => [run, ...current]); setActive(run); setQuestion('');
      setHealth(await api('/health'));
    });
  }
  async function enableDemo() {
    await action('正在准备示例资料…', async () => {
      await api('/demo', 'POST');
      if (scope === 'demo') await refresh(); else changeScope('demo');
      setNav('chat');
    });
  }
  function showImage(picture: Picture) { setLightbox(picture); }
  async function upload(e: React.FormEvent) {
    e.preventDefault(); uploadDialog.current?.close();
    await action('正在解析文件并建立索引，首次加载模型需要稍等…', async () => {
      const failed: string[] = [];
      for (const file of files) {
        setBusy(`正在建库：${file.name}`);
        const form = new FormData(); form.append('file', file); form.append('scope', scope); form.append('product', product);
        try { await api('/documents', 'POST', form); } catch (e) { failed.push(`${file.name}：${e instanceof Error ? e.message : '导入失败'}`); }
      }
      await refresh(); setFiles([]); setProduct('');
      if (failed.length) throw new Error(failed.join('\n'));
    });
  }
  const sourcePanel = (run: Run) => <div className="source-list">
    {run.evidence.length === 0 ? <p className="muted">本次没有可引用的片段。</p> : run.evidence.map((source, index) => <article className="source-card" key={`${source.document_id}-${source.id}`}>
      <div className="source-title"><span className="source-number">{index + 1}</span><strong>{source.section}</strong></div>
      <p className="source-meta">{source.document_name} · {source.location}</p>
      <p className="source-text">{source.text}</p>
      {source.images.map(im => <button className="source-image" key={im.file} onClick={() => showImage(im)}><img src={im.url} alt={im.caption} loading="lazy" /><span><ImageIcon size={13} />{im.caption} · 点击放大</span></button>)}
      <a className="source-link" href={`/api/documents/${source.document_id}/original`} target="_blank" rel="noreferrer"><Download size={13} />下载原文</a>
    </article>)}
  </div>;

  return <div className="app-shell">
    <a href="#main-content" className="skip-link">跳到工作区</a>
    <aside className="sidebar">
      <a className="brand" href="#" onClick={e => { e.preventDefault(); setNav('chat'); }}><span className="brand-icon"><GitBranch size={23} /></span><strong>产品智能体<span>产品文档工作台</span></strong></a>
      <div className="workspace-label">个人工作空间</div>
      <nav aria-label="工作空间导航">
        {[[MessageSquare, 'chat'], [BookOpen, 'knowledge'], [Activity, 'runs'], [Settings, 'settings']].map(([Icon, key]) => {
          const NavIcon = Icon as typeof MessageSquare; const name = key as string;
          return <button key={name} disabled={!!busy} className={nav === name ? 'active' : ''} onClick={() => setNav(name)}><NavIcon size={18} />{titles[name]}</button>;
        })}
      </nav>
      <div className="sidebar-bottom"><div><span className={`dot ${health.online ? 'green' : ''}`} />{health.online ? '问答服务在线' : '正在连接服务'}</div><small>{health.model_installed ? '本地模型已就绪' : '本地模型待安装'}</small><div className="profile"><span>本</span><div>本机用户<small>本地工作空间</small></div></div></div>
    </aside>
    <div className="main-shell">
      <header className="topbar"><span>工作空间 <ChevronRight size={14} />{titles[nav]}</span><div><span className="local-tag"><span className={`dot ${health.online ? 'green' : ''}`} />本地工作空间</span><button title="刷新" aria-label="刷新" disabled={!!busy} className="icon-button" onClick={() => action('正在刷新…', refresh)}><RefreshCw size={17} /></button></div></header>
      <main id="main-content" tabIndex={-1}>
        <div className="page-heading"><div className="heading-line"><div><h1>{titles[nav]}</h1><p>{nav === 'chat' ? '查阅产品说明，找到有出处的答案。' : nav === 'knowledge' ? '管理产品手册，检查原文片段与图片。' : nav === 'runs' ? '回看问题、检索依据和运行过程。' : '查看本机模型与检索配置。'}</p></div><div className="heading-actions"><select aria-label="资料空间" value={scope} disabled={!!busy} onChange={e => changeScope(e.target.value as Scope)}><option value="official">正式资料</option><option value="demo">示例资料</option></select>{nav === 'chat' && <button className="secondary" disabled={!!busy} onClick={newChat}><Plus size={16} />新对话</button>}{nav === 'knowledge' && <button className="primary" disabled={!!busy} onClick={() => uploadDialog.current?.showModal()}><Plus size={16} />导入手册</button>}</div></div></div>
        {error && <div className="error-banner" role="alert"><span>{error}</span><button aria-label="关闭错误提示" onClick={() => setError('')}><X size={16} /></button></div>}
        {scope === 'demo' && <div className="notice">当前使用虚构示例资料。示例与正式产品手册分开保存。</div>}
        {busy && <div className="busy-strip" role="status"><Loader2 className="spin" size={16} />{busy}</div>}
        {nav === 'chat' && <>
          <div className="qa-toolbar"><label>产品手册<select aria-label="产品手册" disabled={!!busy} value={selected} onChange={e => { setSelected(e.target.value); newChat(); }}><option value="">请选择产品手册</option>{docs.map(d => <option key={d.id} value={d.id}>{d.product}</option>)}</select></label><span>{docs.length} 份手册已入库</span><button disabled={!!busy} onClick={() => setNav('knowledge')}><BookOpen size={15} />管理资料</button></div>
          <div className={`qa-layout ${active ? 'has-sources' : ''}`}>
            <section className="conversation" aria-label="问答会话">
              <div className="messages" aria-live="polite">
                {!conversation.length && <div className="welcome"><div className="welcome-icon"><BookOpen size={27} /></div><h2>{docs.length ? '你想了解哪款产品？' : scope === 'official' ? '从一份产品手册开始' : '试试示例产品问答'}</h2><p>{docs.length ? '先选择产品，再输入完整问题。操作步骤、参数和配图都可以在原文中核对。' : '导入说明书后，即可查询安装、连接、设置和故障处理方法。'}</p>{docs.length ? <div className="suggestions">{(scope === 'demo' ? ['光猫网线应该插在哪个接口？', '怎样恢复出厂设置？', '无线密码至少需要几位？'] : ['怎样连接手机 APP？', '首次使用需要做哪些准备？', '遇到连接失败该如何处理？']).map(q => <button key={q} disabled={!!busy} onClick={() => setQuestion(q)}>{q}<ChevronRight size={14} /></button>)}</div> : <div className="empty-actions"><button className="primary" onClick={() => setNav('knowledge')}>导入产品手册</button><button className="secondary" disabled={!!busy} onClick={enableDemo}>载入示例资料</button></div>}</div>}
                {conversation.map(run => <div className="exchange" key={run.id}><div className="question-bubble">{run.question}</div><article className={`answer-card ${run.status === 'error' ? 'answer-error' : ''}`}><div className="answer-heading"><span className="answer-avatar"><GitBranch size={16} /></span><strong>产品智能体</strong><span className="answer-status">{statuses[run.status]}</span></div><p className="answer-text">{run.answer}</p>{run.warning && <p className="answer-note">{run.warning}</p>}<div className="answer-footer"><button className={active?.id === run.id ? 'selected-source' : ''} onClick={() => setActive(run)}><BookOpen size={14} />{run.evidence.length} 个来源片段</button><span>{(run.elapsed_ms / 1000).toFixed(1)} 秒</span></div></article></div>)}
                <div ref={bottom} />
              </div>
              <form className="composer" onSubmit={ask}><textarea aria-label="输入问题" placeholder={docs.length ? '输入产品使用问题…' : '请先导入产品手册，或载入示例资料'} maxLength={500} rows={3} value={question} disabled={!!busy} onChange={e => setQuestion(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); e.currentTarget.form?.requestSubmit(); } }} /><div><span>Enter 发送 · Shift + Enter 换行</span><button className="primary send" aria-label="发送问题" disabled={!!busy || !question.trim() || !docs.length}><ArrowUp size={18} />发送</button></div></form>
            </section>
            {active && <aside className="evidence-panel"><div className="evidence-heading"><h2>回答依据 <small className="count-label">{active.evidence.length}</small></h2><button className="icon-button" aria-label="收起回答依据" onClick={() => setActive(null)}><X size={16} /></button></div><p className="muted">以下为本次检索原文，图片来自对应手册。</p>{sourcePanel(active)}</aside>}
          </div>
        </>}
        {nav === 'knowledge' && <>
          <div className="metrics">{[['产品手册', docs.length, BookOpen], ['检索片段', docs.reduce((n, d) => n + d.chunks, 0), FileText], ['关联图片', docs.reduce((n, d) => n + d.images, 0), ImageIcon]].map(([label, value, Icon]) => { const MetricIcon = Icon as typeof BookOpen; return <div className="metric" key={String(label)}><MetricIcon size={18} /><div><span>{String(label)}</span><strong>{String(value)}</strong></div></div>; })}</div>
          <div className="section-toolbar"><h2>产品手册 <small className="count-label">{docs.length}</small></h2><label className="search"><Search size={16} /><input aria-label="搜索手册" placeholder="搜索产品或文件名" value={search} onChange={e => setSearch(e.target.value)} /></label></div>
          {!docs.length ? <div className="library-empty"><UploadCloud size={35} /><h2>尚未导入{scope === 'official' ? '正式' : '示例'}资料</h2><p>支持 PDF、DOCX、TXT 和 Markdown，单个文件不超过 100 MB。</p><button className="primary" disabled={!!busy} onClick={() => uploadDialog.current?.showModal()}>选择产品手册</button></div> : <div className="manual-list">{docs.filter(d => `${d.product} ${d.name}`.toLowerCase().includes(search.toLowerCase())).map(doc => <article className="manual-row" key={doc.id}><span className="manual-icon"><FileText size={22} /></span><div className="manual-info"><strong>{doc.product}</strong><p>{doc.name}</p><small>{doc.chunks} 个片段 · {doc.images} 张图片 · {(doc.size / 1048576).toFixed(1)} MB</small></div><div className="manual-actions"><button className="secondary" disabled={!!busy} onClick={() => action('正在读取片段…', async () => setPreview({ doc, chunks: await api(`/documents/${doc.id}/chunks`) }))}>检查片段</button><a className="icon-button" title="下载原文" href={`/api/documents/${doc.id}/original`}><Download size={16} /></a><button className="icon-button" title={`删除 ${doc.product}`} disabled={!!busy} onClick={() => { if (confirm(`删除“${doc.product}”及其检索索引？历史问答文字仍会保留，图片链接将失效。`)) action('正在删除…', async () => { await api(`/documents/${doc.id}`, 'DELETE'); if (selected === doc.id) setSelected(''); setPreview(null); await refresh(); }); }}><Trash2 size={16} /></button></div></article>)}</div>}
          {preview && <section className="preview-panel"><div className="section-toolbar"><h2>{preview.doc.product} · 解析预览</h2><button aria-label="关闭解析预览" onClick={() => setPreview(null)}><X size={17} /></button></div>{preview.doc.warnings.map(w => <p className="notice" key={w}>{w}</p>)}{preview.chunks.map(c => <details key={c.id}><summary>片段 {c.id} · {c.section} · {c.location}</summary><p className="source-text">{c.text}</p>{c.images.map(im => <button key={im.file} className="secondary" onClick={() => showImage({ ...im, url: `/api/documents/${preview.doc.id}/images/${im.file}` })}><ImageIcon size={15} />{im.caption}</button>)}</details>)}</section>}
        </>}
        {nav === 'runs' && <div className="run-layout"><section className="run-list">{!runs.length && <div className="library-empty"><Activity size={30} /><h2>还没有问答记录</h2><p>完成一次问答后，可在这里检查检索和生成过程。</p></div>}{runs.map(run => <button key={run.id} className={`run-item ${active?.id === run.id ? 'active' : ''}`} onClick={() => setActive(run)}><span><strong>{run.question}</strong><small>{date(run.created_at)} · {(run.elapsed_ms / 1000).toFixed(1)} 秒</small></span><span className="count-label">{statuses[run.status]}</span></button>)}</section>{active && <section className="run-detail"><div className="section-toolbar"><h2>运行详情</h2><button className="secondary" onClick={() => { setSession(active.session_id); setSelected(active.document_id || ''); setNav('chat'); }}>查看对话</button></div><h3>{active.question}</h3><p className="answer-text">{active.answer}</p>{active.warning && <p className="notice">{active.warning}</p>}<ol className="run-events">{active.events.map((e, i) => <li key={i}><CheckCircle2 size={16} /><span>{e.message}</span>{e.ms !== undefined && <small>{e.ms} ms</small>}</li>)}</ol>{active.model_call?.model && <p className="muted">{active.model_call.model} / {active.model_call.device} · 输入 {active.model_call.input_tokens} token · 输出 {active.model_call.output_tokens} token</p>}{sourcePanel(active)}</section>}</div>}
        {nav === 'settings' && <div className="settings-panel"><section><h2>本地运行</h2><dl><dt>生成模型</dt><dd>{health.model || '未连接'} {health.model_installed ? '· 权重已安装' : '· 权重待安装'}</dd><dt>推理设备</dt><dd>{health.device?.toUpperCase()}</dd><dt>检索模型</dt><dd>{health.embedding}</dd><dt>向量索引</dt><dd>FAISS，按产品与资料空间筛选</dd></dl></section><section><h2>问答设置</h2><label>回答方式<select aria-label="回答方式" value={mode} onChange={e => setMode(e.target.value)}><option value="local">本地模型整理回答</option><option value="extractive">仅查看检索原文（不调用生成模型）</option></select></label><label>每次引用的片段数<select aria-label="检索片段数" value={topK} onChange={e => setTopK(Number(e.target.value))}>{[1, 2, 3, 4, 5].map(n => <option key={n}>{n}</option>)}</select></label><p className="muted">设置对本次打开的工作台生效。问题独立检索，请在每次提问中写明产品和具体操作。</p></section><section><h2>示例资料</h2><p>虚构的路由器说明书用于检查图文问答，不会加入正式资料。</p><button className="secondary" disabled={!!busy} onClick={enableDemo}>载入示例资料</button></section></div>}
      </main>
      <footer><span>产品智能体 · 产品文档工作台</span><span>答案可回查 · 原文可核对</span></footer>
    </div>
    <dialog className="qa-dialog" ref={uploadDialog}><form onSubmit={upload}><div className="section-toolbar"><h2>导入产品手册</h2><button type="button" aria-label="关闭导入窗口" onClick={() => uploadDialog.current?.close()}><X size={18} /></button></div><p className="muted">导入到{scope === 'official' ? '正式资料' : '示例资料'}，解析和建库可能需要几分钟。</p><label className="upload-area"><UploadCloud size={28} /><span>选择 PDF、DOCX、TXT 或 MD 文件</span><input aria-label="选择手册文件" type="file" multiple accept=".pdf,.docx,.txt,.md" required onChange={e => setFiles(Array.from(e.target.files || []))} /></label><label className="field-label">产品名称（可选）<input value={product} maxLength={120} onChange={e => setProduct(e.target.value)} placeholder="留空时使用各文件名" /></label><p className="muted">已选择 {files.length} 个文件，单文件最大 100 MB。</p><div className="modal-actions"><button type="button" className="secondary" onClick={() => uploadDialog.current?.close()}>取消</button><button className="primary" disabled={!files.length}>开始建库</button></div></form></dialog>
    <dialog ref={imageDialog} className="image-dialog" onClose={() => setLightbox(null)}><div className="section-toolbar"><strong>{lightbox?.caption}</strong><button aria-label="关闭图片" onClick={() => imageDialog.current?.close()}><X size={20} /></button></div>{lightbox && <img src={lightbox.url} alt={lightbox.caption} />}</dialog>
  </div>;
}
