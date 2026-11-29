# 软件课设

基于产品文档的智能体课程设计。应用名称为 **产品智能体**，沿用原数据智能体的前端风格，提供产品手册导入、检索问答、来源图片、运行记录和本地模型推理。

## 目录

- `product-agent/`：完整应用源码、前端、后端、启动脚本、依赖清单和测试。
- `product-agent/manuals/source/`：用户提供的 16 份产品 PDF 手册，共 1,242 页。
- `product-agent/manuals/overrides/`：人工核对的页面与切片修正。
- `product-agent/docs/`：实现说明、资料清单、模型试用与验证记录。
- `materials/`：课设指导书、任务书、课件、封面目录及提取文本。
- `软件课设-电信2405.zip`：原始课程材料压缩包。

## 运行与复现

详细安装、下载模型、建库和运行步骤见 [应用说明](product-agent/README.md)。仓库包含源手册，可运行 `scripts/ingest_manuals.py` 重建知识库；虚拟环境、node_modules、构建产物、运行数据库、缓存和模型权重不上传。

当前开发电脑实际启用 **MiniMind3**；其本机覆盖文件 `config.local.json` 不入库。新克隆项目如需复现此配置，在 `product-agent/` 下创建该文件，并按本机模型目录填写：

```json
{"model_path":"E:/CodexWork/models/MiniMind3"}
```

未提供覆盖配置时，代码默认使用 Qwen3-0.6B。模型下载脚本支持 MiniMind2-Small、MiniMind3、Qwen3-0.6B 与 BGE，并下载 OCR 模型；迁移时须调整模型目录。

MiniMind2-Small 与 MiniMind3 的本轮真实手册测试各 3 题，均触发原文回退，不能视作模型正确作答。具体结果见 [MiniMind 试用记录](product-agent/docs/minimind-trial.md)；其他测试见 [验证记录](product-agent/docs/validation.md)。

## 材料说明

课程资料与产品手册保留原始内容及来源，用于本次课程设计。应用代码复用了原 `relinkagent` 项目中相应部分，复用范围见 [实现说明](product-agent/docs/implementation.md)。
