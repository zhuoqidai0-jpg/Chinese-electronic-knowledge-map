# 电语智图开发与验收

[项目首页](../README.md) · [模块架构](architecture/README.md) · [部署手册](deploy.md) · [审核与发布](architecture/publication.md)

以下保留早期试验与阶段计划。新部署请优先使用上方手册。

## 目录和运行方式

- db/ 保存数据库部署定义，PostgreSQL 管业务与来源，Neo4j 管邻接关系，Milvus 管向量。根目录 .env 只用于本机，首次部署参考 .env.example 设置两组不同的随机密码。
- backend/app/main.py 为 FastAPI 入口。backend/app/pipeline/ 为独立的批处理命令，直接读取原件，数据清洗可离线运行。
- frontend/ 使用 Vue 3、Vite 和 Cytoscape.js。启动步骤及用户级部署见根目录 README。
- data/ 存放本地中间件和结果，Git 忽略此目录。每次换源或调整规则请指定新输出目录，以便复核。

在仓库根目录运行以下 PowerShell 命令。本机通过 Windows Python 启动器调用 uv，项目解释器由 uv 选择 Python 3.12。

```powershell
uv sync --locked --directory backend
docker compose --env-file .env -f db/compose.yaml up -d
uv run --directory backend uvicorn app.main:app --reload
```

访问 /api/health 检查进程，/docs 查看 API。数据库连通性需单独测试。前端依赖可在 frontend 目录运行 npm.cmd ci 恢复。

## 数据试跑

在 backend 目录使用以下命令，将路径替换为本地原件。教材识别依赖 Windows PowerShell 和已安装的简体中文 OCR 语言包。词典直接读取 PDF 文本层。

```powershell
.venv/Scripts/python -X utf8 -m app.pipeline.circuits 'D:/原件/电路与磁路(第三版).pdf' ../../data/out
.venv/Scripts/python -X utf8 -m app.pipeline.dictionary 'D:/原件/中老电力工程技术应用词典（上册）（出血）.pdf' ../../data/out
```

- circuits 只适配本次 244 页、单张 JPEG、旋转 90° 的第三版。逐页输出 pages.jsonl 中的原始识别、清洗文本和移除行。clean.txt 供阅读，book.json 记录指纹、耗时和空页。公式、上下标、单位和图中标注须对照原图。保留分页和换行，暂不推定印刷页码。
- dictionary 适配 607 页词典上册。正文 PDF 第 7–580 页提取汉字与拼音，第 581–607 页解析索引。按词头和印刷页逐条交叉验证。terms.csv 的 id 为索引顺序号，index_line 为提取后的页内文本行。duplicates.csv 保留同名记录，后续逐条判断义项。dictionary.json 记录数量和耗时。
- clean 可接收带 --column 的 CSV 或 XLSX 原表，或带文本层的 PDF 与按换页符切分的 TXT。输出按源文件哈希和规则版本分批存储，保留原值和异常标记。

## 分阶段计划

| 阶段 | 开发工作 | 交付与检查 |
| --- | --- | --- |
| 第 1 周 · 样本验证 | 核对教材版本与词头来源，按正文、双栏、表格和公式抽查。记录误字、漏行、单位错误与耗时。部署三库，定义教材、语段、术语、概念和关系编号。 | 样页对照、异常清单、预算估算。一个术语能从页面查到原页，重复导入没有重复记录。 |
| 第 2 周 · 批量处理与图谱 | 锁定 10–15 部教材，批量识别、分章分段、去重、校核译名。提取带证据的关系，生成检索索引，开发前端搜索和详情。 | 导出批次进度和失败页。中英文搜索同一概念，局部图谱能展开，详情覆盖 11 类字段。 |
| 第 3 周 · 问答和管理 | 合并关键词、图谱、向量检索，引用前核对版本和撤回状态。实现 11 项问答和 7 项管理功能。 | 演示查证、更正、撤回和重试，验证模型中断与未命中分别提示，导出可复算统计。 |
| 第 4 周 · 验收与移交 | 锁定数据版本，复核 D01–D09，执行 T01–T08，完成备份恢复和异机部署。 | 复算核心术语 ≥300、实体 ≥500、关系 ≥1000、实体类型 ≥8、关系类型 ≥10、英文覆盖率 ≥90%、教材知识来源可追溯率 100%。按计划书移交 A–L。 |

项目负责人已确认 D02 采用词典实际提取的 4,719 条。4,716 个不同词形另计，重名项保留原始索引。历史部署见 [后端与数据更新](backend-v3.md)。
