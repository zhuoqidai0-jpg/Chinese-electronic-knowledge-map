# 复核、发布与撤回

[审核页](../../frontend/processing.js)按人工状态和模型建议分别筛选。管理员通过 `/api/processing/decision` 保存通过或驳回及理由。[发布模块](../../backend/app/publication.py)仅由命令行显式执行。它从队列读取定稿，在业务库写入独立的 `knowledge` 记录。

| 输入 | 发布行为 |
| --- | --- |
| 人工驳回、排除、待定、无复核结果 | 跳过 |
| 模型保留或校正 | 核对证据摘要，使用复核语句 |
| 人工校正或有定稿的批注 | 优先使用人工定稿 |
| 只有通过理由，没有定稿 | 停止，避免把操作理由当教材结论 |

本次人工批注采用“批注 编号 · 定稿”格式。普通通过理由不能直接当定稿。复核后的译名保留建议标识。原始候选、OCR 与正式语句分开存储，`category` 记录原候选类别。每条正式语句指向一个主出处，队列保留完整证据集合。

### 操作顺序

先备份业务库和队列。在 `backend` 目录使用与 API 相同的环境。先读预览的批次摘要和数量，确认范围后再写入。

```bash
python -m app.publication --book '电力电子技术.pdf'
python -m app.publication --book '电力电子技术.pdf' --apply '<预览输出的完整摘要>'
python -m app.indexes graph
```

图同步只在启用 Neo4j 时运行。批次摘要覆盖定稿和来源信息。相同数据重跑跳过已存在的记录，编号相同但内容不同会中止事务。来源撤回、正文改变或标记为习题后，加载时过滤相关记录。队列后续审核不会自动改写已发布版本。

### 撤回

```bash
python -m app.publication --withdraw '<原发布批次摘要>'
python -m app.indexes graph
```

撤回删除该批写入的正式语句，保留审核历史、原始语段和独立维护的概念。修改重新发布前先核对涉及批次。通过 `/api/knowledge` 检查总数，管理员可从 `/api/admin/audit` 查批次变更。若图同步失败，处理 Neo4j 后重新同步即可。回归测试见[发布测试](../../backend/test_publication.py)。

[架构索引](README.md) · [部署手册](../deploy.md) · [项目首页](../../README.md)
