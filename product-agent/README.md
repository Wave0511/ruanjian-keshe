# 产品智能体

基于原 `D:\relinkagent` 改造的软件课设项目。保留原工作台的侧栏、浅色卡片、字体、蓝色强调色、对话与运行详情风格，后端改为产品手册检索与本地模型问答。原仓库未修改。

## 在这台电脑上启动

双击根目录 **一键启动.cmd**，浏览器打开 <http://127.0.0.1:8010>。现有依赖、模型和知识库已在本机准备。

1. 在“产品手册”选择一个具体产品。
2. 输入完整问题，例如选择石头 G10S Pro 后问“怎样连接石头 APP？”。
3. 查看回答旁的来源、页码和原文图片，点击图片放大。
4. “文档知识库”可批量导入 PDF/DOCX/TXT/MD、检查片段、下载原文和删除文档。
5. “运行设置”可切换本地生成/仅检索原文，以及 Top-k；“运行记录”保存问答和节点耗时。

多个产品入库后，未选择产品时会提示先选择，防止不同型号的操作串用。每个问题独立检索；历史会话用于回看，不会隐式补全“它”“上一步”等指代。

停止服务：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/Stop-ProductAgent.ps1
```

## 数据与模型

- 正式来源：用户提供的 `D:\软件课设-产品文档PDF.zip`，16 份 PDF，共 **1,242 页**。原文件保存在 `manuals/source/`，清单见 `docs/manual-inventory.json`。
- 本机当前通过 `config.local.json` 启用 **MiniMind3**，供课设试用，CPU 本地推理。MiniMind2-Small 和 Qwen3-0.6B 也已下载；未配置本地覆盖时，代码默认 Qwen3-0.6B（课程 PPT 第 14 页列出的备选模型）。
- 检索采用 `BAAI/bge-small-zh-v1.5` 与 FAISS。扫描件采用 RapidOCR 3.10 / PP-OCRv6。
- 模型位于 `E:\CodexWork\models`，Python 环境在项目 `.venv`，依赖缓存放在 E 盘。运行阶段使用本地权重，不需要 API Key，不上传手册。
- `examples/` 是虚构 R1 路由器手册，必须经“载入示例资料”单独导入，正式库与示例库隔离。

MiniMind2-Small 与 MiniMind3 最新真实手册测试各 3 题，均出现重复、偏题或截断，全部触发原文回退；这不代表模型正确回答。当前按试用要求启用 MiniMind3，若需要更好的回答整理效果，建议切回 Qwen。详见 `docs/minimind-trial.md`。小模型仍可能遗漏条件或误解原文，不能将来源检查等同于语义正确性证明。系统保留原文，并在数字、文本重合或输出完整性检查失败时回退检索原文，明确显示状态。

## 重新安装与迁移

建议使用与本机相同的 Python 3.13、Node.js 22 或较新受支持版本。`requirements-lock.txt` 记录实测环境，`frontend/package-lock.json` 固定前端依赖。

```powershell
Set-Location 'D:\软件课设\product-agent'
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/Start-ProductAgent.ps1 -Install
.\.venv\Scripts\python.exe scripts/download_models.py
.\.venv\Scripts\python.exe scripts/ingest_manuals.py
```

安装脚本创建虚拟环境、安装 Python 依赖与 CPU PyTorch、构建前端。模型下载单独执行，默认下载 Qwen、BGE 和 OCR；已存在文件跳过，较大权重支持断点续传。首次全量建库需较长时间，扫描页逐页 OCR，批量导入按文件独立进程释放内存。建库时建议停止问答服务，完成后重新启动。

更换机器或模型路径时，将 `config.example.json` 复制为 `config.local.json` 并修改路径。OCR 路径通过环境变量 `PRODUCT_AGENT_OCR_PATH` 指定，默认 `E:/CodexWork/models/RapidOCR`。数据库路径通过 `PRODUCT_AGENT_RUNTIME` 指定。修改嵌入模型或切片参数后应重建索引，不能直接复用旧向量。

当前 MiniMind 试用配置（恢复 Qwen 时将路径改为 `E:/CodexWork/models/Qwen3-0.6B`，然后重启服务）：

```json
{"model_path":"E:/CodexWork/models/MiniMind3"}
```

下载备选模型：

```powershell
.\.venv\Scripts\python.exe scripts/download_models.py --models MiniMind2-Small MiniMind3
```

正式知识库的完整迁移应包含整个 `runtime/`（SQLite、索引、原文、图片），并修改模型路径。仅复制源代码不会自动带上知识库。不要复制正在写入的 SQLite 文件；先停止服务。`manuals/source/` 可用于重新建库，`manuals/overrides/` 保存人工核对的多栏页面修正。

## 代码与验证

| 位置 | 功能 |
| --- | --- |
| `app/api.py` | 本地 FastAPI 接口、上传、问答、来源图片、静态前端 |
| `app/repository.py` | SQLite 文档与问答记录 |
| `core/documents.py` | 文本/PDF/DOCX 解析、OCR、切片、图片元数据 |
| `core/embeddings.py` | BGE 本地向量编码 |
| `core/knowledge/store.py` | FAISS 与词项重排、产品/空间筛选 |
| `core/orchestrator.py` | LangGraph 状态与条件分支 |
| `core/llm/local_model.py` | 本地模型加载、提示词与生成记录 |
| `frontend/src/App.tsx` | 产品问答、知识库、运行记录、配置界面 |
| `frontend/src/style.css`、`details.css` | 从原项目完整保留的样式 |
| `docs/implementation.md` | 课设对应、复用范围与实现边界 |

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/evaluate_library.py
Set-Location frontend
npm.cmd run build
npm.cmd run test:e2e
```

单元测试使用小型替身隔离 API/状态分支，真实模型与文档验收由 `evaluate_library.py` 单独执行，结果保存到 `docs/library-evaluation.json`。浏览器测试要求服务已在 8010 运行。详细实测记录见 `docs/validation.md`。

## 已知边界

- OCR 可能误识别数字、按钮和水印；扫描件已保留原页并标记 OCR，未逐页人工校对全文。
- 普通 PDF 图片是对应页的完整预览，并非每一步的精确裁图；石头 APP 连接页有经核对的专用裁图。
- 相似度阈值只能筛选候选内容，不能证明其中包含答案；“没有依据”的判断也有模型误判风险。
- 当前为单机课程演示，问答串行执行，无多用户账户。CPU 首次加载明显较慢；Qwen 本机长回答实测约 88–121 秒；MiniMind3 本轮生成约 16–18 秒，但三题均需原文回退，已加载后的单次检索约 37–85 毫秒。大型扫描 PDF 建库可能需要数分钟以上。
- 原数据智能体的 Excel 分析、数据清洗、图表任务没有纳入当前流程；原云端网关留作复用参考，默认不调用。
