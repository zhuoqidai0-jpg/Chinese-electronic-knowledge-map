# Vue 前端与图谱交互

[Vite 入口](../../frontend/index.html)加载 [main.js](../../frontend/main.js)，组件通过 [page.html](../../frontend/page.html)模板组织查词、问答和管理页面。[style.css](../../frontend/style.css)控制布局。构建产物由 FastAPI 同源提供。

| 组件 | 数据和交互 |
| --- | --- |
| 图谱 | 搜索返回节点编号，详情请求 `/api/graph/{key}`。扩展时追加节点与边，切换视图后丢弃失效图实例的响应 |
| [network.js](../../frontend/network.js) | Cytoscape 负责绘制和缩放，d3-force 计算排斥、连接和碰撞。调整节点标签时同时检查拼音行与碰撞距离 |
| [citations.js](../../frontend/citations.js) | 识别证据编号，同轮去重后变为可跳转序号。普通括号保留，缺失的来源按需加载 |
| [processing.js](../../frontend/processing.js) | 读取审核队列、展示模型建议与原引文，提交人工决定 |

详情里的复核语句按文本合并，可展开查看对应书名、PDF 页和校注。`knowledge` 与 `edges` 独立渲染，避免把词面共现画成专业关系。

在 `frontend` 执行 `npm ci`、`node --test citations.test.js`、`npm run build`。构建前自动执行 [check.mjs](../../frontend/check.mjs)。在同源页面验证节点拖动、滚轮缩放、切换中心、引用跳转和连续追问。

[架构索引](README.md) · [部署手册](../deploy.md) · [项目首页](../../README.md)
