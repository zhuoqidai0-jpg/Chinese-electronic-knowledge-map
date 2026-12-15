# 电语智图 · ElectroLingua

中文与电气工程术语检索、局部图谱、教材问答与中文维护后台。当前索引涵盖 27 本教材，词头基准为 4,719 条。见 [后端部署与测试](docs/backend-v3.md) 和 [初版单教材试验](docs/pilot.md)。

## 使用现有部署

在仓库的 backend 目录运行以下命令，保持终端开启。首次使用需配好 Windows OpenSSH 到目标 Ubuntu 的密钥登录。浏览器打开 http://127.0.0.1:18765 ，交互文档在 /docs。用户数据、环境变量和访问密钥均不进入仓库。

```powershell
uv run --no-project --python 3.12 python connect.py
```

- 首页输入 transformer 或电路，选查图谱。点节点看详情，展开关系或设为中心，点返回恢复上一中心。详情内点击书名展开 OCR 原文。词典页和教材 PDF 页分别记录。
- 问答页先选语言和简化模式。使用“它”追问，点新对话清空指代。模型和向量服务断开时仍能查看关键词和图谱结果。机器生成的内容和 OCR 都需要与教材原页核对。
- 管理页在有权限的终端从服务器项目的私有 .env 读取 ADMIN_TOKEN，粘贴到密码框。选择术语和实体、关系或来源，查询并选中记录，填写理由，预览再保存。active=false 表示撤回，verified=true 表示核验。原文修订采用撤回原语段、补入新语段、替换关系证据的流程。合并时保留目标概念，旧值保存在修改记录中。
- 批量导入使用 JSON 数组或 UTF-8 CSV，refs 和 fields 列写 JSON，布尔值写 true 或 false。三元组可导出 JSON、CSV、XLSX。上传前检查字段和记录编号，修改前保留 version。后台接口要求 Authorization 请求头，值为 Bearer 加空格和管理员密钥。
- 页面绑定本机回环地址。请勿将端口直接公开到公网。问答把问题和少量证据转给云服务，密钥保留在 Windows 环境变量中。专用 SSH 套接字连接 Windows 问答网关，向量编码和检索均在 Ubuntu 本地执行。远程服务在 Windows 断线后仍保留业务数据。

## 独立启动

需要 Python 3.12、uv、Node 22.12+ 和 npm。默认数据目录在仓库同级的 data/out，换路径可设置 ELECTRO_DATA。先按 [数据处理说明](docs/README.md) 生成词表和教材文件。默认单进程 SQLite，设置 DATABASE_URL 后使用 PostgreSQL。环境变量由调用进程注入。

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run build
Set-Location ../backend
uv sync --locked
uv run python -m app.corpus
# 有 verified-input.json 时执行下一行
uv run python -m app.merge load
uv run uvicorn app.main:app --host 127.0.0.1 --port 18765
```

## 查询示例

```powershell
$base='http://127.0.0.1:18765/api'
$item=(Invoke-RestMethod "$base/search?q=transformer")[0]
Invoke-RestMethod "$base/graph/$($item.id)"
Invoke-RestMethod "$base/ask" -Method Post -ContentType 'application/json; charset=utf-8' -Body '{"question":"变压器的工作原理是什么？","language":"中文"}'
Invoke-RestMethod "$base/stats"
```

查询返回 id、name、en 等字段。图谱返回 node、nodes、edges、sources。问答返回 context、facts、sources、status、model，成功生成时另有 answer。追问传入上轮 context 和 previous 语段编号列表。403 表示密钥错误，404 表示记录无效，409 表示版本冲突，422 表示输入校验失败，503 表示检索异常。

## 服务器维护

Ubuntu 用户服务 electro-pg、electro-neo 和 electrolingua 分别运行 PostgreSQL、Neo4j 和 FastAPI。项目位于当前用户 workspace/electrolingua 下，.venv 使用 Python 3.12。运行 systemctl --user status electro-pg electrolingua 检查服务。PostgreSQL 只监听私有 socket 目录，端口号 55478。使用 pgserver 自带的 PostgreSQL 工具。在服务器项目目录运行以下命令，恢复时使用新的数据库名。

```bash
export PATH="$PWD/.venv/lib/python3.12/site-packages/pgserver/pginstall/bin:$PATH"
export PGHOST="$PWD/socket" PGPORT=55478
pg_dump -Fc postgres -f data/manual.dump
createdb electro_recovery
pg_restore --exit-on-error -d electro_recovery data/manual.dump
psql -d electro_recovery -c 'select kind,count(*) from records group by kind'
```

当前使用 512 维 BGE 模型。索引重建执行 python -m app.bge，图谱同步执行 python -m app.indexes graph。旧版 app.embed 和 app.indexes 默认构建命令只供 1024 维 Ollama 历史模型复现，不能写入 BGE 数据库。详见 [后端维护说明](docs/backend-v3.md)。
