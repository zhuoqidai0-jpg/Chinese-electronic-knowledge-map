# 批处理与 Astra

[服务端队列](../../backend/app/data_processing.py)使用独立的 `processing.sqlite`。业务库的活动语段进入 `sources`，习题保留出处并跳过抽取。模型版本与标准化正文的 SHA-256 作为任务键，相同文本可以共享一次抽取。

```mermaid
stateDiagram-v2
  queued --> running: claim
  running --> done: finish
  running --> queued: 可重试或租约回收
  running --> failed: 达到失败限制
  failed --> queued: retry
```

| 表 | 作用 | 约束 |
| --- | --- | --- |
| jobs / sources | 保存进度和来源映射 | 同文本可对应多页 |
| items / evidence | 保存定义、译名、关系、疑点与引文 | 规范化后按内容去重 |
| machine_reviews | 保存建议和证据指纹 | 来源变化后需要复核 |
| decisions | 记录人工操作 | 人工决定优先 |

[Windows 工作进程](../../backend/astra_worker.py)通过 SSH 领取任务并调用 Codex CLI。默认租约为 900 秒，提交时校验令牌和任务归属。证据必须能定位到正文，关系的主体与客体都要出现在引文中。提示词调整后同步提升 `VERSION`，再运行 `sync`。

在 `backend` 目录使用同一数据环境运行 `python -m app.data_processing status` 查看进度。`done` 表示抽取已完成，发布数量另查 `/api/stats`。`retry` 会重置所有失败任务，先检查错误原因。每段 5 项的上限可能截断密集段落，应单列复查。单路运行参数和权限见[操作说明](../data_processing.md)。

[架构索引](README.md) · [部署手册](../deploy.md) · [项目首页](../../README.md)
