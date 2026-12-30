// Keep the original sources intact for follow-up questions.
export function cite(record, prefix) {
  const sources = new Map(record.sources.map(s => [s.id, s]))
  const references = new Map()
  function reference(id) {
    if (!references.has(id)) {
      const number = references.size + 1
      references.set(id, {
        number, id, target: prefix + "-" + number, source: sources.get(id),
      })
    }
    return references.get(id)
  }
  function split(text) {
    const parts = []
    let start = 0
    for (const match of text.matchAll(/\[([^\[\]\n]+)\]/g)) {
      const id = match[1].trim()
      if (!sources.has(id) && !/^(?:[a-f0-9]{10}|[a-f0-9]{16})-\d+-\d+$/i.test(id)) continue
      parts.push(text.slice(start, match.index), reference(id))
      start = match.index + match[0].length
    }
    return [...parts, text.slice(start)]
  }
  const facts = record.facts.map(split)
  const answer = split(record.answer || "")
  sources.forEach(s => reference(s.id))
  return { facts, answer, references: [...references.values()] }
}

export const CitedText = {
  props: ["parts", "en"],
  methods: {
    jump(event, ref) {
      const details = document.getElementById(ref.target)
      ref.origin = event.currentTarget
      details.open = true
      details.querySelector("summary").focus({ preventScroll: true })
      details.scrollIntoView({ block: "center" })
    },
    label(ref) {
      const title = this.en ? "Source " : "教材出处 "
      return title + ref.number + (ref.source ? " · " + ref.source.book + " · PDF " + ref.source.page : "")
    },
  },
  template: `<p><template v-for="part in parts"><template v-if="typeof part === 'string'">{{part}}</template><a
    v-else class="citation" :href="'#'+part.target" :title="label(part)"
    :aria-label="label(part)" @click.prevent="jump($event, part)">{{part.number}}</a></template></p>`,
}

export const SourceMetadata = {
  props: ["source", "en"],
  computed: {
    imprint() {
      const s = this.source
      return [s.title, s.edition, s.authors, s.publisher, s.year, s.isbn && "ISBN " + s.isbn]
        .filter(Boolean).join(" · ")
    },
  },
  template: `<div class="source-meta">
    <div v-if="imprint">{{imprint}}</div>
      <div v-if="source.bibliography_basis">{{en ? "Bibliographic reference · " : "书目依据 · "}}{{source.bibliography_basis}}</div>
    <div v-if="source.printed_page != null">{{en ? "Printed page " : "印刷页 "}}{{source.printed_page}}</div>
    <div v-if="source.chapter_verified === false">{{en ? "Chapter pending verification" : "章节归属待核实"}}</div>
    <div v-if="source.chapter_basis">{{en ? "Chapter reference · " : "章节依据 · "}}{{source.chapter_basis}}</div>
    <div v-if="source.source_file && source.source_file !== source.book">{{en ? "File · " : "原文件 · "}}{{source.source_file}}</div>
    <div v-if="source.id">{{en ? "Passage " : "语段 "}}<code>{{source.id}}</code></div>
  </div>`,
}

export const ChatSources = {
  props: ["references", "en"],
  methods: {
    async load(event, ref) {
      if (!event.target.open || ref.source || ref.loading) return
      ref.loading = true
      try {
        const res = await fetch("/api/source/" + encodeURIComponent(ref.id))
        if (res.ok) {
          const source = await res.json()
          if (source.id === ref.id) ref.source = source
        }
      } catch {
        // Reopening the disclosure retries a failed request.
      } finally {
        ref.loading = false
      }
    },
    back(ref) {
      ref.origin.focus({ preventScroll: true })
      ref.origin.scrollIntoView({ block: "center" })
    },
  },
  template: `<details v-for="ref in references" :key="ref.target" :id="ref.target" class="source" @toggle="load($event, ref)">
    <summary><span class="citation">{{ref.number}}</span>
      <template v-if="ref.source">{{ref.source.book}} · PDF {{ref.source.page}} · {{ref.source.chapter}}</template>
      <template v-else>{{en ? 'Textbook excerpt' : '教材原文'}}</template>
    </summary>
    <template v-if="ref.source">
      <source-metadata :source="ref.source" :en="en"/>
      <small>{{ref.source.presentation || 'OCR'}}</small>
      <p>{{ref.source.text}}</p>
    </template>
    <p v-else role="status">{{ref.loading ? (en ? 'Loading…' : '加载中…') : (en ? 'Source unavailable. Reopen to retry.' : '暂时无法加载原文，请收起后重新展开重试。')}}</p>
    <button v-if="ref.origin?.isConnected" @click="back(ref)">↩ {{en ? 'Back to citation' : '返回引用处'}}</button>
  </details>`,
}
