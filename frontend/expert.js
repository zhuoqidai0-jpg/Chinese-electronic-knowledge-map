import template from "./expert.html?raw"
import "./expert.css"

const base = "processing/expert"
const states = {
  expert: "待专家复核", pending: "待人工决定", ready: "待发布",
  published: "已发布", rejected: "已驳回", all: "全部候选",
}
const decisions = { approved: "通过", corrected: "校正", rejected: "驳回", pending: "待审" }
const filters = () => ({ state: "expert", book: "", q: "" })

export const ExpertDesk = {
  template,
  props: ["api", "token"],
  emits: ["published"],
  data() {
    return {
      states, decisions, filters: filters(), query: filters(), page: null,
      batches: false, books: [], counts: {}, current: null, draft: null,
      initial: "", selected: [], modal: null, reason: "", feedback: "",
      error: "", busy: false, revision: 0, batchFilter: "",
      image: null,
    }
  },
  computed: {
    dirty() {
      return this.draft && this.initial !== JSON.stringify(this.draft)
    },
    validSource() {
      return this.current?.sources.some(s => s.valid && s.id === this.draft.source)
    },
    visiblePreview() {
      const q = this.batchFilter.trim().toLowerCase()
      return this.modal?.items.filter(row => !q || [row.text, row.book, row.ref, row.id]
        .some(value => value?.toLowerCase().includes(q))) ?? []
    },
  },
  watch: {
    token() {
      this.revision++
      this.closeImage()
      this.closeModal()
      this.error = this.feedback = this.initial = this.batchFilter = ""
      this.page = this.current = this.draft = null
      this.books = []
      this.counts = {}
      this.selected = []
      this.busy = this.batches = false
      this.filters = this.query = filters()
    },
  },
  beforeUnmount() {
    this.revision++
    this.closeImage()
  },
  methods: {
    closeImage() {
      this.$refs.imageViewer?.close()
      if (this.image) URL.revokeObjectURL(this.image.url)
      this.image = null
    },
    showImage(source) {
      const key = encodeURIComponent(this.current.id)
      return this.run(async active => {
        const data = await this.api(base + "/" + key + "/page/" + encodeURIComponent(source.id), null, true)
        if (!active()) return
        if (data.type !== "image/jpeg") throw new Error("未取得原页图片，请重新核对出处。")
        this.closeImage()
        this.image = { source, url: URL.createObjectURL(data), expanded: false }
        await this.$nextTick()
        if (active()) this.$refs.imageViewer.showModal()
      })
    },
    canLeave() {
      return !this.busy && (!this.dirty || confirm("当前终稿或理由尚未保存，放弃修改吗？"))
    },
    time(at) {
      return at ? new Date(at * 1000).toLocaleString("zh-CN", { hour12: false }) : "时间未记录"
    },
    label(item) {
      if (item.published) return "已发布"
      if (item.stale) return "需重核"
      if (item.ready) return "待发布"
      if (item.expert?.length && item.state === "pending") return "待专家复核"
      return decisions[item.state]
    },
    openItem(item, force = false) {
      if (!force && (item === this.current || !this.canLeave())) return
      this.current = item
      this.draft = item && {
        statement: item.statement || "", note: "", reviewer: "",
        source: item.sources.find(s => s.valid && s.id === item.source)?.id ||
          item.sources.find(s => s.valid && item.expert?.some(issue =>
            issue.book === s.book && issue.page === s.page && issue.quote === s.quote))?.id ||
          item.sources.find(s => s.valid)?.id || "",
      }
      this.initial = JSON.stringify(this.draft)
      if (!force && window.matchMedia("(max-width: 800px)").matches) {
        this.$nextTick(() => this.$refs.detail?.scrollIntoView({ block: "start" }))
      }
    },
    async run(action) {
      if (this.busy) return
      this.error = this.feedback = ""
      if (!this.token) {
        this.error = "请先输入专家密钥或管理员密钥。"
        return
      }
      const revision = ++this.revision
      this.busy = true
      try {
        await action(() => revision === this.revision)
      } catch (error) {
        if (revision === this.revision) this.error = error.message || "操作未完成，请重试。"
      } finally {
        if (revision === this.revision) this.busy = false
      }
    },
    async fetchPage(active, query, offset = 0, batches = false, prefer = "") {
      const path = batches ? base + "/batches?offset=" + offset :
        base + "?" + new URLSearchParams({ ...query, offset })
      const result = await this.api(path)
      if (!active()) return
      if (result.total > 0 && offset && !result.items.length) {
        return this.fetchPage(active, query, Math.floor((result.total - 1) / result.limit) * result.limit, batches, prefer)
      }
      this.batches = batches
      this.page = result
      this.query = { ...query }
      this.filters = { ...query }
      if (!batches) {
        this.books = result.books
        this.counts = result.counts
      }
      this.openItem(batches ? null : result.items.find(i => i.id === prefer) || result.items[0], true)
      this.selected = []
    },
    browse(query, offset = 0, batches = false) {
      if (!this.canLeave()) return
      return this.run(active => this.fetchPage(active, { ...query }, offset, batches))
    },
    refresh() {
      return this.browse(this.query, this.page?.offset || 0, this.batches)
    },
    findCandidate(id) {
      return this.run(active => this.fetchPage(active, { ...filters(), state: "all", q: id }))
    },
    decide(state) {
      const item = this.current
      const rejected = state === "rejected"
      if (!this.draft.note.trim() || (!rejected && (!this.draft.statement.trim() || !this.validSource))) return
      if (rejected && !confirm("确认驳回“" + item.subject + "”？该候选将不会发布。")) return
      const body = {
        key: item.id, version: item.version, state, note: this.draft.note.trim(), reviewer: this.draft.reviewer.trim(),
        statement: rejected ? "" : this.draft.statement.trim(),
        source: rejected ? "" : this.draft.source,
      }
      return this.run(async active => {
        await this.api(base + "/decision", body)
        if (!active()) return
        this.feedback = rejected ? "已驳回“" + item.subject + "”。" : "已保存“" + item.subject + "”的终稿。请到待发布列表核对后发布。"
        this.openItem(null, true)
        await this.fetchPage(active, this.query, this.page.offset, false, item.id)
      })
    },
    preview(batch = null, key = null) {
      if (!this.canLeave()) return
      const op = batch ? "withdraw" : "publish"
      if (batch) this.reason = ""
      const request = batch ? { batch, note: "" } : { keys: [...this.selected] }
      if (key) request.key = key
      return this.run(async active => {
        const result = await this.api(base + "/" + op, request)
        if (!active()) return
        if (key && (result.count !== 1 || result.items[0]?.id !== key)) {
          throw new Error("撤回清单与所选语句不符，请刷新重试。")
        }
        this.modal = { ...result, op, request }
        this.batchFilter = ""
        await this.$nextTick()
        if (active()) this.$refs.confirmation.showModal()
      })
    },
    closeModal() {
      this.$refs.confirmation?.close()
      this.modal = null
      this.reason = ""
      this.error = ""
    },
    commit() {
      const { op, token, request } = this.modal
      const withdrawing = op === "withdraw"
      if (withdrawing && !this.reason.trim()) return
      const body = { ...request, confirm: token }
      if (withdrawing) body.note = this.reason.trim()
      return this.run(async active => {
        const result = await this.api(base + "/" + op, body)
        if (!active()) return
        if (!result.applied) throw new Error("操作未确认，请重新预览。")
        this.closeModal()
        this.feedback = (withdrawing ? "已撤回 " : "已发布 ") + result.count + " 条知识。"
        this.$emit("published")
        const offset = this.page.offset
        this.selected = []
        this.page = this.current = this.draft = null
        await this.fetchPage(active, this.query, offset, this.batches)
      })
    },
  },
}
