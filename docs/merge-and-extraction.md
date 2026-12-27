# 教材出处与连续抽取

合并前先调用 /api/merge 预览，核实两端义项、条件以及 evidence 列表。只有明确属于同一个概念才提交。重连后的关系以方向、关系名、两端和条件分组，习题额外保留原关系类型。重复边将语段引用并入保留边，原记录停用并指向目标。合并产生的自环保留在节点的 collapsed_edges 和 collapsed_refs 中，不作为新结论。节点字段仍以目标为准，原记录和审计保留。已有关系再次导入时仅补充证据，冲突的元数据需单独审核。

追加教材按语段记录全部词面命中，同一页同一位置的重叠只计一次词频。词面关联不能代替知识结论。GET /api/graph/{key}/sources?offset=0 按书、页、位置分页返回活动出处，每页 30 条，其中习题仍有独立标记。原问答引用数量限制不变。

## 单路抽取

工作端在仓库外建立私有目录，books.json 为按优先级排序的 25 个完整书名字符串数组（含 .pdf）。使用原有 Codex CLI 登录，在 backend 目录将 ELECTRO_SSH 设为受信任的部署 SSH 登录目标，执行 python run_campaign.py 私有目录。服务端采用 /opt/electrolingua 下的独立运行用户和 SQLite 队列。该命令消耗 Codex 额度，勿在其他主机重复启动。

每次领取至多八段，每段最多五项。相同文本共用任务，所有来源从 evidence 和 sources 联查。工作端先保存结果再提交，回执按租约去重。审核疑点和校验失败进入 review，触顶段落进入 capped，均按批保存在私有目录。写入 PAUSE 文件可在当前批结束后暂停，移走该文件后重跑命令可续接。网络或模型故障请先查运行日志和 status.json，已失效的租约需核查 pending.json 后再处理。结果只入候选队列，禁止把疑点自动发布。

回归测试在 backend 执行 python -m unittest test_consolidate test_processing test_publication test_scr_review。
