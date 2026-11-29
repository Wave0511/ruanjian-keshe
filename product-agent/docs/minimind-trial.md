# MiniMind 真实手册试用（2026-11-29）

本机已启用 MiniMind3：`config.local.json`。界面品牌统一改为“产品智能体”，保留原工作台样式。

测试使用正式知识库、BGE 检索、Top-k=3 和现有提示词/依据检查；每个型号在独立进程顺序运行。16 份文档的索引/文件关联检查通过，8 个检索问题在 Top-k=1/3 下的预期关键词/页码检查通过。模型没有针对这些手册微调。

| 模型 | 问题 | 生成耗时（秒） | 最终状态 |
| --- | --- | ---: | --- |
| MiniMind2-Small | 怎样连接石头 APP？ | 11.5 | 原文回退 |
| MiniMind2-Small | 如何设置无线名称和无线密码？ | 11.0 | 原文回退 |
| MiniMind2-Small | 这台路由器保修几年？ | 9.3 | 原文回退 |
| MiniMind3 | 怎样连接石头 APP？ | 16.8 | 原文回退 |
| MiniMind3 | 如何设置无线名称和无线密码？ | 18.2 | 原文回退 |
| MiniMind3 | 这台路由器保修几年？ | 15.9 | 原文回退 |

两款模型各 3 题均未产出可直接使用的回答，6 次输出均达到 384 token 上限。MiniMind2-Small 将 APP 连接写成重复的二维码位置信息转换；MiniMind3 重复点击 Roborock 或“开启密码”，没有完整保留操作步骤和限制；保修题也没有正确回答“手册未说明”。因此回退内容只能作为检索原文核对，不能算模型答对，保修题的检索片段本身也没有答案。

上述耗时仅为生成阶段，不含 Python 启动、首次 BGE 加载等开销；这是小样本结果，不代表所有 MiniMind 配置或训练版本。两份 JSON 保存完整检索证据、提示词、原始草稿 `model_call.draft`、最终答案与耗时，原有 Qwen 报告未覆盖。

复现：

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_library.py --model E:/CodexWork/models/MiniMind2-Small
.\.venv\Scripts\python.exe scripts/evaluate_library.py --model E:/CodexWork/models/MiniMind3
```

切换模型后重启服务。切回 Qwen 时，将 `config.local.json` 的 `model_path` 改为 `E:/CodexWork/models/Qwen3-0.6B`。

验证：前端生产构建通过；现有 3 项浏览器端到端测试通过（真实检索/来源图片/历史、资料空间、MiniMind3 问答及回退）。浏览器流程通过不等于模型答案正确。网页标题与侧栏品牌已检查，桌面 1440px 和手机 390px 截图已目视检查，新名称未溢出；健康接口确认 MiniMind3 权重已加载。截图位于 `frontend/test-results/product-agent-brand-desktop.png`、`product-agent-brand-mobile.png`。
