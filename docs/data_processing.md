# 教材批处理与审核

服务端队列保存在 ELECTRO_DATA/processing.sqlite，正式记录仍由 PostgreSQL 管理。部署时安装 backend/pyproject.toml 中的 pypinyin。命令在 backend 目录运行，并使用与 API 相同的 DATABASE_URL 和 ELECTRO_DATA。Ubuntu 上可用以下函数读取服务环境，避免直接执行环境文件。

```bash
cd ~/workspace/electrolingua
process_books() {
  systemd-run --user --pipe --wait --quiet --working-directory="$PWD/backend" \
    -p EnvironmentFile="$PWD/.env" "$PWD/.venv/bin/python" -m app.data_processing "$@"
}
process_books sync
process_books status
```

sync 读取活动语段，重建来源映射。导入新教材、修改或撤下语段后重新执行。相同文本按模型、抽取版本和文本的 SHA-256 共用任务，所有来源分别记录。新增和改动的文本才进入待处理，移除的来源从统计和队列中隐藏，历史任务和审核记录保留。疑似习题按现有规则隔离，不进入正文任务。变更提示词或格式时需同步更新 VERSION 并运行 sync。

## 本机调用 Astra

使用已登录的 Codex CLI 和现有 SSH 通道，在 Windows 的 backend 目录运行。可通过 ELECTRO_SSH 修改 SSH 目标。每批只传当前片段文本，模型在临时目录以只读模式运行。使用 Codex 额度，不调用按量计费的翻译或问答接口。

```powershell
uv run --no-project --python 3.12 python astra_worker.py --book 电力电子技术 --start 20 --size 5 --batches 1
```

默认单批 8 段，每段最多 5 项候选。--book 为书名子串，--start 为起始 PDF 页，省略时处理所有符合条件的教材。--batches 是本次最多调用次数，同一命令可续跑。按任务完成统计进度，空结果也算已处理，覆盖率不代表知识已核验。模型调用超时 12 分钟，中断后 15 分钟租约到期，下一次领取或查进度时回收。失败最多尝试 3 次。处理完故障后用 process_books retry 重置失败项，再运行本机命令。队列保证结果幂等，调用后断网重试可能再次消耗额度。

## 教材章节、版本与出处

已导入的语段使用 [provenance](../backend/app/provenance.py) 增补书目信息。清单与 PDF 均保存在私有目录。清单含 books 数组，每册填写队列文件名 book、原始文件名 source_file、原件 sha256、总页数 pages、活动语段数 passages、书名 title、作者 authors、出版社 publisher、出版年 year、版次 edition、isbn、核对依据 edition_basis 及分段表 ranges。每段填写从 1 开始的 PDF 起止页 start 和 end（含两端）、chapter、basis 和布尔值 verified。能核对印刷页时填写 printed_start，程序按区间内页差换算。卷首、目录等无印刷页码的内容只保留 PDF 页序。章节已核对不表示知识已通过专家复核。

先备份业务库，在 backend 目录预览。确认书目、活动语段和页序数量符合预期后，使用本次预览的完整摘要写入。只有授权云端缺少原始 PDF 时，可在本地核对原件，再将同一清单传至私有目录并在云端省略 --pdf-dir，重新预览。

```bash
python -m app.provenance metadata.json --pdf-dir 原件目录
python -m app.provenance metadata.json --pdf-dir 原件目录 --apply 预览摘要
```

程序检查文件指纹、来源编号、页序重叠、语段覆盖和预览时的版本。写入新书目和章节后递增来源版本并记入审计，保留原 OCR、出处编号、抽取任务及出版记录。复跑预览应显示 changed 为 0。更多信息见[批量续跑与专家转交](merge-and-extraction.md)。

## 专业审核

管理页输入管理员密钥，选择「查看进度与审核队列」。每页 20 项。定义、译名、含条件的关系、疑点分开审核，记录理由和时间。仅保留能在来源定位的引文，关系两端必须能在引文中找到。按字段内容精确合并候选并保留各出处，不把近义词或不同条件自动合并。对于公式、插图和异常读音，应核对原书。通过决定只保存在审核库，正式发布见[批次预览、入库与撤回](architecture/publication.md)。

## 拼音与测试

在服务环境执行 python -m app.pronunciation 补齐历史记录，然后执行 python -m app.indexes graph 同步 Neo4j。保留原有拼音，纯符号沿用原写法，自动拼音不代表已核验。新增实体和改名的自动读音由 API 处理。

在 backend 运行 python -m unittest test_processing。前端在 frontend 运行 npm run build 和 node --test citations.test.js。
