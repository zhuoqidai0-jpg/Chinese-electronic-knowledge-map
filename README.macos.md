<div align="center">
  <img src="docs/assets/logo.svg" width="96" alt="电语智图 Logo">
  <h1>电语智图 · macOS 使用指南</h1>
  <p>在 Mac 上查电气术语、探索知识图谱、核对教材出处。</p>
  <p><a href="README.md">项目首页</a>　·　<a href="docs/architecture/README.md">代码架构</a>　·　<a href="docs/deploy.md">Ubuntu 部署</a></p>
</div>

## 选择运行方式

| 你的目标 | 从这里开始 | 需要准备 |
| --- | --- | --- |
| 使用团队已有的教材库 | [连接服务器](#连接服务器) | SSH 登录权限 |
| 在 Mac 上开发、试用 | [本地安装](#本地安装) → [运行演示](#运行演示) | Git、uv、Node.js |
| 用自己的授权数据建库 | [本地安装](#本地安装) → [接入教材](#接入教材) | 已处理的词典和教材文件 |

以下命令在 macOS 的“终端”中执行，使用 zsh。远程和本地默认都使用 18765 端口，同时运行时请为隧道选择另一个本地端口。

## 连接服务器

有现成的 Ubuntu 服务时，只需转发网页端口。将 `user@server` 换为自己的 SSH 登录目标或配置好的别名。

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18765:127.0.0.1:18765 user@server
```

首次连接时核对服务器指纹。连接成功后终端通常保持空白，打开 [电语智图](http://127.0.0.1:18765) 即可。按 `Control + C` 关闭隧道，服务器仍继续运行。

此命令只转发网页，不会启动问答网关。能否生成回答取决于服务器的[模型配置](docs/architecture/models.md)。如果只需要查词和图谱，到这里就可以了。

## 本地安装

在 Apple Silicon 或 Intel Mac 上，先用 `uname -m` 查看当前终端的架构。Apple Silicon 建议用原生 arm64 终端，避免混用两套 Homebrew 和 Python。已安装符合要求的工具时可跳过对应步骤。

第一次使用 Git 时如缺少开发者工具，运行 `xcode-select --install` 并完成安装。使用 [Homebrew](https://brew.sh/) 安装 uv 和 Node.js，首次安装 Homebrew 后按安装器提示配置 shell 环境。

```sh
brew install uv node
uv python install 3.12
git --version
uv --version
node --version
npm --version
```

项目锁定 Python 3.12，建议使用 Node.js 22.12 或更新的 LTS 版本。以下步骤会构建 Vue 页面并运行测试，无需启动数据库服务。

```sh
mkdir -p "$HOME/Projects"
cd "$HOME/Projects"
git clone https://github.com/zhuoqidai0-jpg/Chinese-electronic-knowledge-map.git
cd Chinese-electronic-knowledge-map
uv sync --locked --directory backend
(cd frontend && npm ci && node --test citations.test.js && npm run build)
cd backend
uv run python -m unittest test_processing test_scr_review test_publication
```

后续命令在同一终端的 `backend` 目录运行。重新打开终端后，先执行 `cd "$HOME/Projects/Chinese-electronic-knowledge-map/backend"`，再设置所需的数据目录。

## 运行演示

没有教材时，可用下面的临时样例验证本地安装。它使用程序内置的“变压器”和“互感”术语，生成一段演示文字。示例页号仅用于适配切分规则，不能作为教材引文。词典文件只写表头，因此统计中原词头为 0。

```sh
unset DATABASE_URL CHAT_MODEL NEO4J_URI ELECTRO_VECTOR_URI
export ELECTRO_DATA="$(mktemp -d)"
echo "$ELECTRO_DATA"
uv run python - <<'PY'
import hashlib, json, os
from pathlib import Path

folder = Path(os.environ["ELECTRO_DATA"])
text = "变压器就是基于互感原理制成的。"
book = {"source": "本地演示（模拟数据）", "sha256": hashlib.sha256(text.encode()).hexdigest()}
page = {"pdf_page": 7, "clean": text}
(folder / "terms.csv").write_text("id,term,pinyin,pdf_page\n", encoding="utf-8")
for name, record in [("book.json", book), ("pages.jsonl", page)]:
    (folder / name).write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")
PY
uv run python -m app.corpus
uv run uvicorn app.main:app --host 127.0.0.1 --port 18765
```

打开 [首页](http://127.0.0.1:18765)，搜索 `transformer`，进入“变压器”图谱，沿“依据原理”找到“互感”。也可以用[接口检查](#接口检查)验证。按 `Control + C` 停止。每次运行演示都会创建新目录，想复用时将 `ELECTRO_DATA` 设回上面打印的路径。

## 接入教材

已获授权的合作者可优先使用[加密数据包](datasets/README.md)，在仓库根目录运行恢复和启动脚本，需先安装 GnuPG（`brew install gnupg`）。以下步骤适用于自行建库。先准备一个独立的数据目录，例如 `$HOME/Documents/ElectroLingua/data/out`。在该目录中放入有权使用的文件。

| 文件 | 用途 |
| --- | --- |
| `terms.csv` | 词头、拼音和索引 |
| `book.json` | 基准教材文件名与指纹 |
| `pages.jsonl` | 基准教材的逐页清洗文本 |
| `supplement/*.jsonl` | 可选的其他教材语段 |

**如果手里只有 PDF**，带文本层的适配版词典可用 [dictionary.py](backend/app/pipeline/dictionary.py) 在 Mac 解析。扫描版教材的现有脚本依赖 Windows.Media.Ocr 和 `powershell.exe`，请先在 Windows 按[语料处理说明](docs/architecture/ingestion.md)生成文件，再复制到 Mac。基准切分规则按《电路与磁路》第三版编写，其他教材请走追加语段流程。

停止演示服务后，在 `backend` 目录运行以下命令。首次建库请使用没有旧 `electro.db` 的数据目录。

```sh
unset DATABASE_URL CHAT_MODEL NEO4J_URI ELECTRO_VECTOR_URI
export ELECTRO_DATA="$HOME/Documents/ElectroLingua/data/out"
ls "$ELECTRO_DATA"/{terms.csv,book.json,pages.jsonl}
uv run python -m app.corpus
if [ -d "$ELECTRO_DATA/supplement" ]; then
  uv run python -m app.library load
fi
uv run uvicorn app.main:app --host 127.0.0.1 --port 18765
```

上述配置在本机使用 SQLite，无需 Docker 和模型密钥。下次只需恢复同样的环境变量并运行最后一行。语料初始化不会恢复服务器的人工审核历史、已发布知识或向量索引。需要完整团队数据时请使用[服务器连接](#连接服务器)。

## 接口检查

保持服务或 SSH 隧道运行，另开一个终端窗口。

```sh
api=http://127.0.0.1:18765/api
curl -fsS "$api/health"
curl -fsS "$api/stats"
curl -fsS "$api/search?q=transformer"
curl -fsS "$api/retrieve" -H 'Content-Type: application/json' \
  -d '{"question":"变压器的工作原理是什么？"}'
```

本地演示应返回 1 条语段和 1 条关系。`/api/retrieve` 只检索，不调用生成模型。完整接口可在 [Swagger UI](http://127.0.0.1:18765/docs) 调试。

## 常见问题

| 现象 | 处理方式 |
| --- | --- |
| `command not found: brew` | 按 Homebrew 安装器给出的 shellenv 提示配置终端，重新打开窗口 |
| 18765 端口被占用 | 用 `lsof -nP -iTCP:18765 -sTCP:LISTEN` 查看监听进程。将 SSH 的 `-L` 参数改为 `127.0.0.1:18766:127.0.0.1:18765`，浏览器和检查命令也改用 18766 |
| `no such table: records` | 确认当前终端的 `ELECTRO_DATA` 指向已初始化的目录，并检查是否意外设置了 `DATABASE_URL` |
| API 可访问但首页 404 | 在 `backend` 执行 `(cd ../frontend && npm ci && npm run build)`，再重启 FastAPI |
| `vector=false` 或 `generation=false` | 本地演示未开启这些服务，词表和图谱仍可查询。可选服务见[部署手册](docs/deploy.md) |

[回到项目首页](README.md) · [前端架构](docs/architecture/frontend.md) · [后端接口](docs/architecture/api.md) · [教材审核与发布](docs/architecture/publication.md)
