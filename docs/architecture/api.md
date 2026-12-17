# FastAPI 与业务存储

[main.py](../../backend/app/main.py)创建应用。启动阶段先装载活动记录，再检查外部服务。路由注册完毕后，如果 `frontend/dist` 存在，就在根路径挂载静态站点。后构建前端时需重启 API。

[corpus.py](../../backend/app/corpus.py)用 `connect()` 统一 SQLite 与 PostgreSQL 事务。存在 `DATABASE_URL` 时选择 PostgreSQL，否则打开 `ELECTRO_DATA/electro.db`。`records` 的复合主键为 `(kind,id)`，`body` 是 JSON 文本。正常退出提交，异常关闭连接放弃未提交修改。

| 请求 | 主要行为 |
| --- | --- |
| `GET /api/search?q=电流` | 按中文、英文和别名查找，每页 30 条 |
| `GET /api/graph/{key}` | 中心节点、每页 15 条邻边、习题、图注、复核语句 |
| `GET /api/knowledge?q=环流` | 定稿子串搜索，返回 total 和 items，每页 30 条 |
| `GET /api/source/{key}` | 获取来源和适用的校注，失效时返回 404 |
| `POST /api/retrieve`、`POST /api/ask` | 共用 Ask 模型，只有后者可能生成回答 |
| `GET /api/stats`、`GET /api/health` | 业务计数、外部服务探测 |

分页参数 `offset` 从 0 开始。`state()` 比较最新审计编号和教材版本，发生变化后刷新进程内快照。绕过应用直接改库可能导致旧缓存继续服务。生产维护应保留审计并验证读回结果。

### 写入管理

管理路由使用 `Authorization: Bearer <ADMIN_TOKEN>`。`/api/import` 解析表格，`/api/admin` 接受 node、edge、source 的变更，默认 `preview=true`。预览确认后带原版本和修改理由提交，版本冲突返回 409。原语段需撤回再补录，随后重连证据和刷新索引。`/api/merge` 合并实体，`/api/export/{fmt}` 导出关系。复核语句由独立发布程序管理。

[架构索引](README.md) · [部署手册](../deploy.md) · [项目首页](../../README.md)
