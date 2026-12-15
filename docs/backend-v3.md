# 后端和教材库 · 2026-12-15

负责人确认原词头以实际词典 4,719 条为准，保留同名项。27 本教材共 6,884 页，OCR 清洗文本 5,529,472 字符。原教材 2,839 段，新增 26 本共 22,053 段。新增段落按页切分，长度最多 320 字符，步长 280。原始文件、PDF 页序、偏移及文件指纹用于定位。新教材的章节未人工校对，不用 PDF 页序倒推印刷页码。

教材命中词形 2,816 个。字面命中用于召回，不自动认定为定义。图数据库保留词形、候选及概念共 6,352 个节点，831 条专业关系、766 条指称及 40 条习题关联。习题提示词规则标出 45 条记录，5 条有其他证据，保留正文。规则不能识别所有练习和问句。需要人工抽查方向、范围、专业译名及错别字。两批 Astra 样本独立存放于数据根目录 astra，未经负责人审核不发布。

## 检索

原来服务只判断 CHAT_MODEL 是否存在，SSH 网页转发存活时，模型反向套接字仍可能已失效。观察到模型套接字未监听，另有过 Milvus 集合未加载和 gRPC keepalive 告警。现在向量编码直接在 Ubuntu 进行。/api/health 会实际运行向量查询并检查 Neo4j 和问答网关连接。generation 指网关可连接，不能证明云服务余额或出网正常。

PostgreSQL 维护来源和有效状态，按修改记录及导入版本刷新内存快照。Neo4j 查询邻居后与业务库比对，发生不同步时采用有效业务记录。Milvus 返回候选后复查原文摘要及有效性。新增、修订后需重新构建向量和同步图谱。直接运行 SQL 或旧版离线脚本改写数据时须重启应用刷新缓存。

POST /api/retrieve 接受与 /api/ask 相同的 JSON，不调用生成模型。默认中文直接查已有定义的规范术语时，/api/ask 返回 model=retrieval 和 facts，其他问题仍经过问答网关。timing_ms 分开报告检索和生成耗时。

在 Ubuntu 通过 HTTP 长连接顺序请求 10 个问题各 4 次，vector_status 全部为 ok。耗时中位 17.6 ms，P95 35.0 ms，最大 75.9 ms。含编码缓存命中，不含浏览器、SSH、云端生成。测试前原版本在相同主机上只跑读取数据与匹配，3 次耗时约 114–147 ms，测试路径及数据规模不同，不计算固定加速倍数。原始数据在 data/out/benchmark.json。

## 复现

Windows 使用 Python 3.12、pypdf、pypdfium2、Pillow 和系统中文 OCR。在 backend 执行 python -m app.pipeline.library render，每本教材用 SHA-256 前 16 位作目录，已完成页面可跳过。python -m app.library once 生成各书的 supplement/*.jsonl。python -m app.report 生成 ocr-report.csv。抽查无文字和少字页，确认《电气二次回路识图》PDF 148 为电路图，《工程力学》第五版 PDF 15 为篇章扉页。保留原始文件名“波压与气动技术”，显示书名按封面校正为“液压与气动技术”。

Ubuntu 目录 ~/workspace/electrolingua，用户级服务 electro-pg、electro-neo、electrolingua。Neo4j Community 5.26.35 来自 https://debian.neo4j.com/pool/5/n/neo4j/neo4j_5.26.35_all.deb ，安装包 SHA-256 为 92b23381f6cab9636ea9ed4c60f951202202bad6157749306254e0fea13c306b。OpenJDK 21，Bolt 仅监听 127.0.0.1:7687。图谱由 PostgreSQL 可重建，正式导入前后分别有 data/pre-library.dump 和 data/library.dump。

向量编码使用 Xenova/bge-small-zh-v1.5 的 ONNX 量化模型和 tokenizer.json，文件放在 BGE_HOME。模型 SHA-256 为 15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc。部署环境包含 onnxruntime 1.32.0、tokenizers 0.23.3、milvus-lite 3.2.2、pymilvus 2.6.18。模型目录及数据库路径由私有 .env 注入。禁止将密钥提交到 Git。切换模型必须新建索引路径，不要混合向量维度。

同步 supplement 后，在服务器项目目录用项目虚拟环境及私有环境变量执行以下步骤。Milvus Lite 启动期间不可让另一进程同时打开同一索引。推荐新的独立路径离线构建后切换 ELECTRO_VECTOR_URI，保留旧路径以便回退。

```bash
cd backend
../.venv/bin/python -m app.library load
../.venv/bin/python -m app.exercises
../.venv/bin/python -m app.indexes graph
../.venv/bin/python -m app.bge
systemctl --user restart electrolingua
curl --fail http://127.0.0.1:18765/api/health
```

旧版抽取程序 app.extract、app.relations 面向单教材，禁止直接对本次扩容库执行。新增教材并未启用全量云端抽取。
