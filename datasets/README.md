# 电语智图 · 合作服务器数据包

[项目首页](../README.md) · [系统架构](../docs/architecture/README.md) · [生产部署](../docs/deploy.md)

此目录包含 2026-12-17 的 GnuPG 加密快照，供获得数据使用授权的合作者恢复。口令由项目负责人通过独立渠道交付。请把解密目录放在仓库外，勿将口令、解密文件或正式库提交到 Git。

## Ubuntu 快速启动

准备 Git、GnuPG、[uv](https://docs.astral.sh/uv/)、Node.js 22.12+ 和 npm。首次使用需联网安装依赖。命令从新目录开始，已有代码时直接在仓库根目录运行最后两行。

```bash
git clone https://github.com/zhuoqidai0-jpg/Chinese-electronic-knowledge-map.git
cd Chinese-electronic-knowledge-map
bash datasets/restore.sh
bash datasets/start.sh
```

恢复时按提示粘贴口令，屏幕不回显。脚本先校验 SHA-256，再解密到临时目录，成功后移到 `~/electrolingua-data`。若要换路径，给两个脚本传入相同的绝对目录，例如 `bash datasets/restore.sh "$HOME/electro-v1"` 和 `bash datasets/start.sh "$HOME/electro-v1"`。恢复拒绝覆盖已存在的目录，后续启动只需执行 start.sh。自动部署可将 `ELECTRO_KEY_FILE` 指向仅本人可读的口令文件，不要把口令写进命令行。

从开发机另开终端，替换 SSH 目标并保持连接。

```bash
ssh -N -L 127.0.0.1:18765:127.0.0.1:18765 user@server
```

打开 [电语智图](http://127.0.0.1:18765)，查找“变压器”，在图谱中查看“依据原理 → 互感”。可用 `PORT=18766 bash datasets/start.sh` 换服务端口，同时调整转发目标。

## 验收

在服务器另开终端执行以下命令。

```bash
curl -fsS http://127.0.0.1:18765/api/stats
curl -fsS http://127.0.0.1:18765/api/health
curl -fsS http://127.0.0.1:18765/api/retrieve -H 'Content-Type: application/json' \
  -d '{"question":"三相电路由什么组成？"}'
```

预期返回三相电源、三相负载和三相输电线路以及教材来源。查询“有环流方式”可核对已发布的复核语句。

| 文件 | 快照内容 |
| --- | --- |
| `out/electro.db` | SQLite 业务库。27 本教材、24,892 个语段、4,719 个原词头、6,353 个节点、1,637 条关系、2,144 条已发布知识 |
| `out/processing.sqlite` | 抽取任务、2,349 条候选、证据与复核决定 |
| `astra/figures/` | 16 张教材图注 |
| `manifest.json` | 导出时的记录数 |

业务库已初始化，直接使用。请勿重复运行 `app.corpus`。快照不含 PDF 原件、生产密钥、审计与调用日志、模型权重或运行中的数据库索引。复核建议与人工决定分别保存，发布记录数与人工通过数的含义不同。

默认启动使用 SQLite，图谱走业务库邻接关系，问答提供本地事实与出处。管理写入和云端生成默认关闭。未启用可选服务时 `/api/health` 返回 `degraded`，可通过 `/api/stats` 和实际检索检查基础功能。首次构建后更新前端需重新执行 `(cd frontend && npm ci && npm run build)`。

## 可选的本地向量检索

先停止服务。准备与原部署相同的 [Xenova/bge-small-zh-v1.5](https://huggingface.co/Xenova/bge-small-zh-v1.5) 的 `tokenizer.json` 与 `onnx/model_quantized.onnx`，将两个文件放在同一目录。以下示例使用默认恢复目录，校验值来自正式部署。

```bash
export BGE_HOME="$HOME/models/bge-small-zh-v1.5"
export ELECTRO_DATA="$HOME/electrolingua-data/out"
export ELECTRO_VECTOR_URI="$ELECTRO_DATA/bge.db"
unset DATABASE_URL
(cd "$BGE_HOME" && sha256sum -c - <<'SUM'
48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26  tokenizer.json
15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc  model_quantized.onnx
SUM
)
```

确认两个校验值均通过，再执行下列命令。本地从 24,892 条语段生成向量，无需重新 OCR 或调用 Astra。重启时保留 `BGE_HOME`，基础模式则执行 `unset BGE_HOME`。

```bash
(cd backend && uv run --locked --with onnxruntime --with tokenizers --with milvus-lite python -m app.bge)
bash datasets/start.sh
```

检查 `/api/health` 的 `vector` 和 `vector_count`。Milvus Lite 数据文件应由单个进程持有。需要 Neo4j 或生成网关时，按[部署手册](../docs/deploy.md)设置私有环境，使用 `ELECTRO_DATA` 指向上述 out，保留 SQLite 时不设置 `DATABASE_URL`，跳过初始化步骤。可执行 `python -m app.indexes graph` 同步到独立 Neo4j，再通过 uvicorn 启动，避免快速启动脚本重置这些配置。
