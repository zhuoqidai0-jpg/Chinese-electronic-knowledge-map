# 问答网关与 SSH

[问答入口](../../backend/app/main.py)先执行本地检索。未设置 `CHAT_MODEL` 时仍可返回术语、事实和来源。满足规范术语或图注直答条件时返回 `model=retrieval`。需要生成时发送问题、选中的证据、回答语言和任务规则。

| 配置 | 位置与作用 |
| --- | --- |
| CHAT_MODEL | API 进程使用的模型标识 |
| CHAT_URL | 兼容接口根地址，程序追加 `/chat/completions` |
| CHAT_KEY | 直接连接生成服务时的私有密钥 |
| CHAT_SOCKET | 使用 localhost 网关时的 Unix 套接字 |
| DASHSCOPE_API_KEY | Windows 中继进程读取的云端密钥 |

[Windows 中继](../../backend/app/gateway.py)监听本机 11577，固定调用 qwen-flash。[连接脚本](../../backend/connect.py)带有原部署的服务器与套接字目录，迁移前需修改这两个值。只需访问网页时，使用部署手册的 SSH 本地转发即可。启用中继时服务器端设 `CHAT_URL=http://localhost/v1`，`CHAT_SOCKET` 指向反向转发的 chat.sock。

响应中的引用编号须属于当前证据集合。校验或 HTTP 请求失败时保留已有检索结果，返回 `model=error`。`generation=true` 只表示配置或套接字探测通过，不能证明云端调用成功。成功生成时在业务库记录 usage。批量抽取使用独立的 [Astra 进程](../../backend/astra_worker.py)，与上述网关分别计量。

[架构索引](README.md) · [部署手册](../deploy.md) · [项目首页](../../README.md)
