<div align="center">
  <img src="docs/assets/logo.svg" width="108" alt="电语智图 Logo">
  <h1>电语智图 · ElectroLingua</h1>
  <p><strong>从一个电气术语出发，读懂概念、关系和教材原文。</strong></p>
  <p><a href="#本地安装">本地安装</a>　·　<a href="README.macos.md">macOS 指南</a>　·　<a href="docs/deploy.md">Ubuntu 部署</a>　·　<a href="docs/architecture/README.md">代码架构</a>　·　<a href="docs/data_processing.md">批处理与审核</a></p>
  <p>Python 3.12　 /　 FastAPI　 /　 Vue 3　 /　 Neo4j　 /　 Milvus</p>
</div>

## 项目背景

电气工程中文课里，学生查到“相电流”的读音和英文后，往往还想知道它和线电流有什么区别、教材在什么条件下给出这个关系。词典按词头组织，教材按章节展开，公式和曲线又常常只能在原图里读清。教师备课时，核对一句解释可能要在几个文件之间来回翻找。

电语智图把词典、教材语段和知识图谱连在一起。输入 `transformer` 可查“变压器”，沿图谱找到“互感”，再点引用核对教材页。遇到 OCR 容易混淆的符号，可对照已收录的原图与注解。

| 你想做什么 | 从哪里开始 | 能核对什么 |
| --- | --- | --- |
| 学术语 | 查词、看拼音和英文，拖动或缩放图谱 | 词头、概念、指称和专业关系 |
| 读教材 | 问“晶闸管管耗是什么？” | 点击引用查看书名、PDF 页序和语段 |
| 备课和维护 | 筛选复核意见、预览修订、按批发布 | 原始 OCR、修订依据、版本和修改记录 |

**私有部署快照 · 2026-12-17**　27 本教材已切分为 24,892 段，词典保留 4,719 条原词头。《电力电子技术》已发布 2,144 条复核记录，含建议译名。教材可检索与整本完成知识抽取是两个进度，实时数量见 `/api/stats`。

## 合作者使用已提取数据

已获授权的合作者可按[加密数据包恢复指南](datasets/README.md)直接启动项目。口令通过私下渠道交付。无需重新识别教材、抽取知识或调用云端模型。

```bash
# 在仓库根目录运行，需要 GnuPG、uv、Node.js 22.12+ 和 npm
bash datasets/restore.sh
bash datasets/start.sh
```

## 本地安装

准备 Git、[uv](https://docs.astral.sh/uv/)、Node.js 22.12+ 和 npm。下面使用 Windows PowerShell。Linux 有准备好的语料时也可运行，将 `npm.cmd` 改为 `npm`。

```powershell
git clone https://github.com/zhuoqidai0-jpg/Chinese-electronic-knowledge-map.git
Set-Location Chinese-electronic-knowledge-map
uv sync --locked --directory backend
Set-Location frontend
npm.cmd ci
npm.cmd run build
Set-Location ../backend
uv run python -m unittest test_processing test_scr_review test_publication
```

**准备数据。** 自行从语料建库时，把有权使用的 `terms.csv`、`pages.jsonl`、`book.json` 放入仓库同级的 `data/out`，或通过 `ELECTRO_DATA` 指定绝对路径。只有 PDF 时，先按[词典与教材处理](docs/architecture/ingestion.md)生成这三个文件。没有语料也可运行上面的测试。

**初始化并启动。** 继续在 `backend` 运行，默认使用 SQLite。已有正式库可跳过建库步骤。

```powershell
uv run python -m app.corpus
uv run uvicorn app.main:app --host 127.0.0.1 --port 18765
```

打开 [首页](http://127.0.0.1:18765) 或 [交互式 API](http://127.0.0.1:18765/docs)。在另一个终端验证本地检索，无需云端密钥。

```powershell
$api = 'http://127.0.0.1:18765/api'
Invoke-RestMethod "$api/stats"
$term = (Invoke-RestMethod "$api/search?q=transformer")[0]
Invoke-RestMethod "$api/graph/$($term.id)"
Invoke-RestMethod "$api/retrieve" -Method Post -ContentType 'application/json; charset=utf-8' -Body '{"question":"变压器的工作原理是什么？"}'
```

## 开发与部署

- **服务器**　按 [Ubuntu 部署手册](docs/deploy.md)构建前端、配置 PostgreSQL、启动用户服务，再按需启用图数据库、向量库和模型。
- **数据维护**　先读[增量抽取](docs/data_processing.md)和[复核发布流程](docs/architecture/publication.md)。习题只作关联，建议译名保留标记，机器复核与人工决定分别记录。
- **隐私与费用**　仅共享加密的数据快照。PDF 原件、解密结果、模型和密钥留在私有环境。云端问答会发送问题及选中证据，Astra 抽取消耗 Codex 额度。仅需本地检索时可关闭两者。

## 代码架构

| 模块 | 开发文档 |
| --- | --- |
| 全局 | [目录、调用链和数据边界](docs/architecture/README.md) |
| 语料 | [词典解析、Windows OCR 与教材切分](docs/architecture/ingestion.md) |
| 抽取 | [任务队列、Astra 与断点恢复](docs/architecture/processing.md) |
| 知识库 | [复核、发布、撤回与管理接口](docs/architecture/publication.md) |
| 后端 | [FastAPI、业务存储与请求契约](docs/architecture/api.md) |
| 检索 | [图谱、向量召回和证据排序](docs/architecture/retrieval.md) |
| 模型 | [问答网关、SSH 与离线行为](docs/architecture/models.md) |
| 前端 | [Vue 视图、力导向布局与引用跳转](docs/architecture/frontend.md) |

[更多开发记录](docs/README.md) · [MIT 代码许可](LICENSE)　教材和词典的使用权限由各自权利人决定。
