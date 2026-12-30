export const Processing = {
  props: ["api", "token"],
  emits: ["review"],
  data() {
    return { result: null, offset: 0, state: "unclear", busy: false, message: "" }
  },
  watch: {
    token() { this.result = null; this.offset = 0; this.message = "" },
  },
  methods: {
    async load(offset = 0, decision = null) {
      const token = this.token
      this.busy = true
      this.message = ""
      try {
        if (decision) await this.api("processing/decision", decision)
        if (token !== this.token) return
        const result = await this.api("processing?state=" + this.state + "&offset=" + offset)
        if (token === this.token) {
          this.result = result
          this.offset = offset
        }
      } catch (err) {
        if (token === this.token) this.message = err.message
      } finally {
        this.busy = false
      }
    },
  },
  template: `<section class="box processing">
    <div class="row">
      <strong>教材批量处理 · Astra</strong>
      <button @click="load(offset)" :disabled="busy">{{busy ? '加载中…' : result ? '刷新进度' : '查看进度与审核队列'}}</button>
    </div>
    <p role="alert" v-if="message">{{message}}</p>
    <template v-if="result">
      <div v-for="p in [result.progress]">
        <p>已完成 {{p.jobs.done||0}} / {{p.total}} 段 · {{p.percent}}%　运行中 {{p.jobs.running||0}}　待处理 {{p.jobs.queued||0}}　失败 {{p.jobs.failed||0}}</p>
        <progress :max="p.total||1" :value="p.jobs.done||0"></progress>
        <p>原始语段 {{p.sources}}　疑似习题 {{p.exercises}}　重复 {{p.duplicates}}</p>
        <small>审核仅记录字段决定，需另行发布才会进入正式图谱。</small>
        <div class="row">
          <select v-model="state" @change="load()" :disabled="busy">
            <option v-for="(name,k) in {unclear:'请你判断',suggest_keep:'机器建议保留',suggest_edit:'机器建议校正',suggest_skip:'机器建议排除',pending:'尚未复核',approved:'已通过',corrected:'已校正',rejected:'已驳回'}" :value="k">{{name}} ({{p.items[k]||0}})</option>
          </select>
          <button :disabled="!offset||busy" @click="load(offset-20)">上一页</button>
          <button :disabled="offset+20>=(p.items[state]||0)||busy" @click="load(offset+20)">下一页</button>
        </div>
      </div>
      <article v-for="x in result.items" :key="x.id">
        <small>{{x.kind}} · {{x.pinyin}} · {{x.model}}</small>
        <div v-if="x.machine">
          <p><strong>机器复核 · {{x.machine.verdict}}</strong>　{{x.machine.statement}}</p>
          <small>依据　{{x.machine.basis}}</small>
        </div>
        <p v-if="['approved','rejected','corrected'].includes(state) && x.note"><strong>审核记录　</strong>{{x.note}}</p>
        <p><small v-if="x.machine || state==='corrected'">原始候选　</small><b>{{x.subject}}</b>　{{x.predicate}}　{{x.value}}</p>
        <p v-if="x.condition">条件　{{x.condition}}</p>
        <a v-if="x.subject==='阳极伏安特性' && x.sources.some(s=>s.id==='2b95c6510fa6d916-20-280')" href="/api/figures/scr-curve.jpg" target="_blank" rel="noopener">
          <img loading="lazy" style="max-width:100%;width:680px" src="/api/figures/scr-curve.jpg" alt="图 1-9 晶闸管阳极伏安特性曲线">
        </a>
        <blockquote v-for="s in x.sources"><small>原始 OCR　</small>{{s.quote}}<br><small>{{s.book}} · PDF {{s.page}}　{{s.chapter}}</small><source-metadata :source="s"/></blockquote>
        <button @click="$emit('review', x.id)" :disabled="busy">在专家复核中查看与校正</button>
        <div v-if="!['corrected','approved','rejected'].includes(state)" class="row">
          <input v-model.trim="x.note" placeholder="审核理由或修订建议" maxlength="500">
          <button v-for="(name,k) in {approved:'通过原候选',rejected:'驳回原候选'}"
            :disabled="busy||!x.note" @click="load(result.items.length===1?Math.max(0,offset-20):offset,{key:x.id,state:k,note:x.note})">{{name}}</button>
        </div>

      </article>
    </template>
  </section>`,
}
