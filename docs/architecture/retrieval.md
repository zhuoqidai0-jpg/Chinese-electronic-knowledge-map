# 图谱与混合检索

[查看完整问答流程图、教材覆盖统计和跨书概念处理](qa-flow.md)

[retrieve()](../../backend/app/main.py)接收 `question`、`context`、`previous`、`language` 和 `simple`。追问可以携带上一轮实体与语段编号。指代不清时返回 `clarify`，由用户指定对象。

1. 扫描活动概念的名称、英文和别名，按位置和匹配长度消除重叠，最多保留四个实体。
2. [图索引](../../backend/app/indexes.py)查 Neo4j 邻边并与业务快照比对。不同步或不可用时使用业务库。习题关联仅进入 `exercises`。
3. [复核语句](../../backend/app/publication.py)按关键词、连续双字匹配和意图筛选，合并同文，最多取三条。图谱中 `TextbookKnowledge` 以 `MENTIONS` 指向名称唯一的概念，表示字面提及。专业关系使用独立的 `ELECTRO_REL`。
4. [BGE](../../backend/app/bge.py)在本地编码问题，Milvus 从 `passages` 返回最多 18 条。按正文摘要、活动状态、相似度和问题相关性再筛选。没有配置向量库时保留词表与图谱路径。
5. 汇总引用与原文，应用[页级校注](../../backend/app/review.py)及[晶闸管图注](../../backend/app/scr_review.py)，返回最多十段证据。引用编号可以按需单独查询。

### 验收

调用 `POST /api/retrieve`，请求体可用 `{"question":"旁路开关"}`。检查 `facts` 中的引用能否由 `/api/source/{key}` 解析。`vector` 为 off 时检查环境，为 error 时查服务日志。`timing_ms.retrieval` 包含向量时间，不能与 `timing_ms.vector` 相加。

语段正文变更才需要更新向量。仅改变知识定稿时同步图谱。旧的 [embed.py](../../backend/app/embed.py) 和默认 `app.indexes` 构建路径供历史 1024 维模型复现，不能与 512 维 BGE 共用索引。

[架构索引](README.md) · [部署手册](../deploy.md) · [项目首页](../../README.md)
