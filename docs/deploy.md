# Ubuntu 部署手册

[项目首页](../README.md) · [架构索引](architecture/README.md) · [数据准备](architecture/ingestion.md)

以下步骤面向新部署。示例使用 Ubuntu 用户服务、Python 3.12、uv、Git 和 Node.js 22.12+。已有部署升级前先备份业务库、语料目录、环境文件和审核队列。请勿对已有服务重复执行初始化。

## 1. 构建应用

```bash
mkdir -p ~/workspace
git clone https://github.com/zhuoqidai0-jpg/Chinese-electronic-knowledge-map.git ~/workspace/electrolingua
cd ~/workspace/electrolingua
export UV_PROJECT_ENVIRONMENT="$PWD/.venv"
uv sync --directory backend --locked
(cd frontend && npm ci && npm run build && node --test citations.test.js)
(cd backend && ../.venv/bin/python -m unittest test_processing test_scr_review test_publication)
mkdir -p data/out
```

从受控存储复制 `terms.csv`、`book.json` 和 `pages.jsonl` 到 `data/out`。多书数据另需 `data/out/supplement`，已审核的图片放在 `data/astra/figures`。恢复现有项目时还需恢复数据库与 `processing.sqlite`，仅复制原始语料无法恢复人工决定。

## 2. 选择数据库

本地试用直接使用 SQLite。生产环境可连接已有 PostgreSQL，或者在安装 Docker Compose 后使用[数据库定义](../db/compose.yaml)。在项目根目录创建私有文件，使用两组独立随机密码。下列初始化只执行一次。

```bash
umask 077
test -e .env || cp .env.example .env
chmod 600 .env
```

编辑 `.env`，替换示例密码和路径。systemd 不展开文件中的 `$HOME`，路径须写完整。以下以用户名 operator 为例。使用 SQLite 时省略 `DATABASE_URL`。数据库密码建议采用随机十六进制字符串，含保留字符时要在连接 URL 中编码。

```dotenv
ELECTRO_DATA=/home/operator/workspace/electrolingua/data/out
ADMIN_TOKEN=<随机管理密钥>
POSTGRES_PASSWORD=<数据库密码>
NEO4J_PASSWORD=<另一组密码>
DATABASE_URL=postgresql://electro:<数据库密码>@127.0.0.1:5432/electrolingua
```

使用容器时运行 `docker compose --env-file .env -f db/compose.yaml up -d postgres`，再执行 `docker compose --env-file .env -f db/compose.yaml exec postgres pg_isready -U electro -d electrolingua`。应用进程不自动读取仓库根目录的 .env，下列 Bash 函数为维护命令注入与服务相同的环境。

```bash
cd ~/workspace/electrolingua
electro_run() {
  systemd-run --user --pipe --wait --quiet --working-directory="$PWD/backend" \
    -p EnvironmentFile="$PWD/.env" "$PWD/.venv/bin/python" -m "$@"
}
electro_run app.corpus
# 已有对应数据时再运行
test ! -d data/out/supplement || electro_run app.library load
test ! -f data/out/verified-input.json || electro_run app.merge load
electro_run app.data_processing sync
electro_run app.data_processing status
```

## 3. 启用可选索引

- **Neo4j**　启动 `docker compose --env-file .env -f db/compose.yaml up -d neo4j`，等待 Bolt 可用，在 .env 添加 `NEO4J_URI=bolt://127.0.0.1:7687`，运行 `electro_run app.indexes graph`。同步会重建本项目管理的知识节点及提及关系。
- **离线 BGE**　使用 `uv pip install --python .venv/bin/python onnxruntime tokenizers milvus-lite` 安装可选依赖。重新执行严格的 uv sync 后要复查它们。在 .env 设置 `BGE_HOME` 指向含 `model_quantized.onnx` 和 `tokenizer.json` 的 BGE-small-zh-v1.5 模型目录，`ELECTRO_VECTOR_URI` 指向可写的绝对路径，如 `/home/operator/workspace/electrolingua/data/bge.db`。在 API 停止时运行 `electro_run app.bge`。Milvus Lite 文件由单一进程使用。更换模型须换索引文件和进度文件。
- **问答**　未配置时仍能本地检索。需要生成时按[模型网关](architecture/models.md)配置。先确认数据发送范围与预算。

## 4. 启动用户服务

保存为 `~/.config/systemd/user/electrolingua.service`。目录不存在时先创建。此示例与前文仓库路径配套。

```ini
[Unit]
Description=ElectroLingua API

[Service]
WorkingDirectory=%h/workspace/electrolingua/backend
EnvironmentFile=%h/workspace/electrolingua/.env
ExecStart=%h/workspace/electrolingua/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 18765
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now electrolingua
systemctl --user status electrolingua --no-pager
curl -fsS http://127.0.0.1:18765/api/health
curl -fsS http://127.0.0.1:18765/api/stats
```

若要求未登录时启动，管理员可为服务账户启用 linger。服务只绑定回环地址，开发机执行 `ssh -N -L 18765:127.0.0.1:18765 用户名@服务器`，再访问 [本地首页](http://127.0.0.1:18765)。正式对外开放前配置 TLS、访问控制和限流。

## 5. 验收与维护

| 现象 | 检查方法 |
| --- | --- |
| 启动失败 | `journalctl --user -u electrolingua -n 80`，确认环境文件、业务库和 records 表 |
| API 正常但首页 404 | 检查 frontend/dist 后重启服务 |
| 403 或 409 | 检查管理令牌或刷新版本后重新预览 |
| 向量不可用 | 检查模型路径、依赖、维度与数据库文件占用 |
| 图谱不同步 | 对照业务库后重跑 `electro_run app.indexes graph` |

容器部署可用 `docker compose --env-file .env -f db/compose.yaml exec -T postgres pg_dump -U electro -Fc electrolingua > data/backup.dump` 备份。审核队列单独使用 SQLite 的在线备份接口。恢复时先导入独立数据库，核对记录数和来源，再切换环境和重建索引。旧版用户服务、向量模型校验值与性能记录见[部署快照](backend-v3.md)。
