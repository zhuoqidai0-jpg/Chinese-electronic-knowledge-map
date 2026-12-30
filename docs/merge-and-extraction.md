# 教材出处与连续抽取

合并前先调用 /api/merge 预览，核实两端义项、条件以及 evidence 列表。只有明确属于同一个概念才提交。重连后的关系以方向、关系名、两端和条件分组，习题额外保留原关系类型。重复边将语段引用并入保留边，原记录停用并指向目标。合并产生的自环保留在节点的 collapsed_edges 和 collapsed_refs 中，不作为新结论。节点字段仍以目标为准，原记录和审计保留。已有关系再次导入时仅补充证据，冲突的元数据需单独审核。

追加教材按语段记录全部词面命中，同一页同一位置的重叠只计一次词频。词面关联不能代替知识结论。GET /api/graph/{key}/sources?offset=0 按书、页、位置分页返回活动出处，每页 30 条，其中习题仍有独立标记。原问答引用数量限制不变。

## 单路抽取

工作端在仓库外建立私有目录，books.json 为按优先级排序的 25 个完整书名字符串数组（含 .pdf）。使用原有 Codex CLI 登录，在 backend 目录将 ELECTRO_SSH 设为受信任的部署 SSH 登录目标，执行 python run_campaign.py 私有目录。服务端采用 /opt/electrolingua 下的独立运行用户和 SQLite 队列。该命令消耗 Codex 额度，勿在其他主机重复启动。

每次领取至多八段，每段最多五项。相同文本共用任务，所有来源从 evidence 和 sources 联查。工作端先保存结果再提交，回执按租约去重。审核疑点和校验失败进入 review，触顶段落进入 capped，均按批保存在私有目录。写入 PAUSE 文件可在当前批结束后暂停，移走该文件后重跑命令可续接。网络或模型故障请先查运行日志和 status.json，已失效的租约需核查 pending.json 后再处理。结果只入候选队列，禁止把疑点自动发布。

回归测试在 backend 执行 python -m unittest test_consolidate test_processing test_publication test_scr_review。

## 疑点初核与专业复核

在本地抽取环境安装 pypdfium2 和 Pillow，将 ELECTRO_PDFS 指向按队列书名存放教材的私有目录。启用后，单路 Astra 先核查 review 中未处理的批次，此后每批提交后核查。会发送涉及疑点的教材原页，缺少上下文时再带上前后各一页。原图仅在临时目录渲染。未配置目录时只做文本抽取。

screened 保存初核结果。专家复核.md 只列仍有技术争议的项目，包含书名、PDF 页码、原图依据、初核意见和待答问题。补证和校验失败留在内部，deferred.log 记录核查失败的批次，下次启动重试。原始 review 和触顶清单保持独立。resolved.json 可按 job、subject、quote 和非空 reason 记录已解决问题。清单只是初筛结果，不自动批准、合并或发布知识。请保留私有目录，不提交教材和审核内容。

在 backend 运行 python -m unittest test_triage 验证分流和租约超时处理。

### 续跑与在线转交

在原来的私有目录保留 books.json、results、pending.json、review 和 screened。配置 ELECTRO_SSH 和 ELECTRO_PDFS，使用 Python 3.12 和原有的单路登录环境。若个人配置中的桌面工具使客户端初始化失败，可将 ELECTRO_ISOLATED_CLI 设为 1，仅在此进程忽略用户配置。

```powershell
python run_campaign.py 私有工作目录 --include-baseline --resume
```

原清单包含 25 册。上述命令将基准教材《电路与磁路》追加在末尾，保留另一本已抽取教材的结果。先补交本地回执、补做中断的原图初核，再从云端领取未完成语段。通信故障时递增重试间隔，最长 30 分钟。放置 PAUSE 文件可在批次间暂停。进程退出后移走 PAUSE，再执行原命令续跑，同一目录只运行一个进程。

部署[专家工作台](architecture/publication.md)后，可先用 `python run_campaign.py 私有工作目录 --sync-experts` 重放所有未解决的转交记录。确认接收后在私有目录创建空文件 SYNC_EXPERT，后续批次会自动同步。服务器按已完成任务、原文引文与候选编号匹配，不覆盖人工结论。配置 PDF 目录时，程序还会单独上传涉及的原页到服务器私有目录，核对指纹通过才会保存。问题及原页都接收成功后才更新 expert-sync.json。传输失败会记录延迟同步，下次同步重试。书目原文件名与队列名不同时，用指向同一原件的硬链接。

本地清单只反映初核分流和本地 resolved.json。实际待办、复核人、终稿和发布情况以在线记录为准。

### 导出专家复核清单

在 backend 目录执行 `python triage.py 私有工作目录 新文件.json`。只读导出当前已完成初核的批次，按语段、主题和引文去重，与专家复核清单共用筛选逻辑。已有文件不会被覆盖。每项包含教材名、PDF 页码、主题、待答问题、初核意见、原图依据及 OCR 定位片段。制表时请将初核意见与专家答复分开，原始 OCR 仅供定位。导出文件和填写后的表格应保存在私有目录。
