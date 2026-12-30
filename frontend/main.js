import { apiHeaders } from "./headers.js";
import { Processing } from "./processing.js";
import { graphStyle, networkMotion } from "./network.js";
import { createApp, ref, nextTick, watch } from "vue/dist/vue.esm-bundler.js";
import { cite, CitedText, ChatSources, SourceMetadata } from "./citations.js";
import { ExpertDesk } from "./expert.js";
import cytoscape from "cytoscape";
import "./style.css";
import template from "./page.html?raw";

createApp({
  template,
  setup() {
    const page = ref("home"),
      en = ref(false),
      t = (a, b) => (en.value ? b : a);
    const q = ref(""),
      results = ref(null),
      data = ref(null),
      center = ref(""),
      bilingual = ref(false),
      animated = ref(!window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    const history = ref([]),
      stats = ref({}),
      error = ref(""),
      busy = ref(false);
    const chats = ref([]),
      language = ref("中文"),
      simple = ref(false);
    const token = ref(""),
      adminPanel = ref("expert"),
      desk = ref(null),
      processing = ref(null),
      kind = ref("node"),
      filter = ref(""),
      list = ref([]),
      edit = ref(""),
      reason = ref(""),
      preview = ref(""),
      offset = ref(0);
    const fields = [
      "专业概念",
      "分类关系",
      "组成结构",
      "工作原理",
      "功能用途",
      "技术参数",
      "数学公式",
      "故障知识",
      "汉语知识",
      "专业表达",
      "英语对应",
    ];
    const labels = [
      "Definition",
      "Classification",
      "Components",
      "Principle",
      "Uses",
      "Parameters",
      "Formula",
      "Faults",
      "Chinese",
      "Expressions",
      "English",
    ];
    let cy, motion,
      saved,
      session = 0;
    async function api(url, body, blob = false) {
      error.value = "";
      const credentials = token.value;
        const headers = apiHeaders(url, credentials);
      const res = await fetch("/api/" + url, {
        method: body ? "POST" : "GET",
          headers,
        cache: "no-store",
        body: body ? JSON.stringify(body) : undefined,
      });
      if (!res.ok) {
        const { detail } = await res.json().catch(() => ({}));
          if ([401, 403].includes(res.status) && (headers.Authorization || headers["X-Expert-Key"])) {
          if (credentials === token.value) {
            token.value = "";
              error.value = "身份验证失败，请重新输入有效的密钥。";
          }
          throw Error("身份验证失败");
        }
        throw Error(typeof detail === "string" ? detail :
          res.status === 422 ? "请核对必填字段及内容长度。" : "请求失败，请稍后重试。");
      }
      return blob ? res.blob() : res.json();
    }
    async function go(name) {
      if (page.value === "admin" && name !== "admin" && desk.value && !desk.value.canLeave()) return;
      if (name !== "admin") token.value = "";
      page.value = name;
      error.value = "";
      stats.value = await api("stats");
    }
      go(location.hash === "#expert" ? "admin" : "home").catch((e) => (error.value = e.message));
    async function search() {
      if (!q.value.trim())
        return (error.value = t("请输入术语", "Enter a term"));
      page.value = "graph";
      results.value = await api("search?q=" + encodeURIComponent(q.value));
      const exact = results.value.filter((n) =>
        [n.name, n.en].some(
          (s) => s?.toLowerCase() === q.value.trim().toLowerCase(),
        ),
      );
      if (exact.length === 1) await focus(exact[0].id);
      else if (results.value.length === 1) await focus(results.value[0].id);
    }
    const label = (n) =>
      n.name + (n.pinyin && n.pinyin !== n.name ? "\n" + n.pinyin : "") + (bilingual.value && n.en ? "\n" + n.en : "");
    function relabel() {
      cy?.nodes().forEach((n) => n.data("label", label(n.data())));
      motion?.arrange();
    }
    function toggleMotion() {
      animated.value = !animated.value;
      if (animated.value) motion?.arrange();
      else motion?.pause();
    }
    function fitGraph() {
      motion?.fit();
    }
    function draw(snapshot) {
      cy?.destroy();
      cy = cytoscape({
        container: document.querySelector("#network"),
        elements: snapshot?.elements || [],
        style: graphStyle,
        layout: { name: "preset", fit: false },
        minZoom: 0.04,
        maxZoom: 8,
      });
      motion = networkMotion(cy, center.value, animated);
      cy.on("tap", "node", (e) =>
        detail(e.target.id()).catch((e) => (error.value = e.message)),
      );
      if (snapshot) {
        cy.zoom(snapshot.zoom);
        cy.pan(snapshot.pan);
        motion.sync(center.value, true);
        cy.nodes().forEach((n) => n.data("label", label(n.data())));
      }
    }
    async function detail(id, expand = false, skip = 0) {
      const graph = cy;
      const g = await api("graph/" + id + "?offset=" + skip);
      if (cy !== graph || graph.destroyed()) return;
      data.value = { ...g, skip };
      if (expand) {
        for (const n of g.nodes)
          if (!cy.getElementById(n.id).length)
            cy.add({
              data: {
                ...n,
                label: label(n),
                color:
                  n.id === center.value
                    ? "#123b74"
                    : {
                        原理: "#775ca6",
                        部件: "#087975",
                        技术参数: "#a76028",
                        设备: "#266cb7",
                      }[n.kind] || "#3c6287",
              },
            });
        for (const e of g.edges)
          if (!cy.getElementById(e.id).length)
            cy.add({ data: { ...e, source: e.a, target: e.b } });
        motion.sync(id);
      }
      cy.nodes().unselect();
      cy.getElementById(id).select();
    }
    async function focus(id) {
      if (center.value)
        history.value.push({
          id: center.value,
          elements: cy.elements().jsons(),
          zoom: cy.zoom(),
          pan: cy.pan(),
        });
      center.value = id;
      results.value = null;
      page.value = "graph";
      await nextTick();
      draw();
      await detail(id, true);
    }
    async function back() {
      const old = history.value.pop();
      center.value = old.id;
      draw(old);
      await detail(old.id);
    }
    function reset() {
      session++;
      chats.value = [];
      q.value = "";
      busy.value = false;
    }
    async function ask() {
      if (!q.value.trim())
        return (error.value = t("请输入问题", "Enter a question"));
      page.value = "ask";
      busy.value = true;
      const prior = chats.value.at(-1),
        question = q.value,
        turn = session;
      try {
        const r = await api("ask", {
          question,
          context: prior?.context,
          previous: prior?.sources.map((s) => s.id),
          language: language.value,
          simple: simple.value,
        });
        if (turn === session) {
          const citations = cite(r, `source-${turn}-${chats.value.length}`);
          chats.value.push({ ...r, question, citations });
          q.value = "";
          await nextTick();
          window.scrollTo(0, document.body.scrollHeight);
        }
      } finally {
        if (turn === session) busy.value = false;
      }
    }
    watch(token, () => {
        if (token.value.startsWith("ex_")) adminPanel.value = "expert";
      list.value = [];
      edit.value = preview.value = reason.value = target.value = "";
    });
    function enterPanel() {
      if (adminPanel.value === "expert") return desk.value.refresh();
      if (adminPanel.value === "processing") return processing.value.load();
      return load();
    }
    async function openCandidate(id) {
      if (!desk.value.canLeave()) return;
      adminPanel.value = "expert";
      await desk.value.findCandidate(id);
    }
    async function afterPublication() {
      // Discard stale citations, including any in-flight answer.
      session++;
      chats.value = [];
      busy.value = false;
      if (center.value) {
        cy?.destroy();
        center.value = "";
        data.value = null;
        history.value = [];
      }
      stats.value = await api("stats");
    }
    async function load(start = 0) {
      const currentToken = token.value;
      offset.value = start;
      const records = await api(
        "admin/" +
          kind.value +
          "?q=" +
          encodeURIComponent(filter.value) +
          "&offset=" +
          start,
      );
      if (token.value === currentToken) list.value = records;
    }
    async function save(check) {
      const currentToken = token.value;
      let records = JSON.parse(edit.value);
      if (!Array.isArray(records)) records = [records];
      const r = await api("admin", {
        kind: kind.value,
        records,
        reason: reason.value,
        preview: check,
      });
      if (currentToken !== token.value) return;
      preview.value = check
        ? JSON.stringify(r, null, 2)
        : "已保存 " + r.changed + " 条";
      if (!check) {
        await load();
        await go("admin");
        if (center.value) {
          cy.destroy();
          center.value = "";
          data.value = null;
          history.value = [];
        }
        chats.value = [];
      }
    }
    const target = ref("");
    async function merge() {
      const currentToken = token.value;
      const body = {
        source: JSON.parse(edit.value).id,
        target: target.value,
        reason: reason.value,
        preview: true,
      };
      const plan = await api("merge", body);
      if (currentToken !== token.value) return;
      if (
        confirm(
          plan.source +
            " → " +
            plan.target +
            "，影响 " +
            plan.changed +
            " 条记录。请核对编号后确认合并。\n" +
            plan.affected.join(", "),
        )
      ) {
        await api("merge", { ...body, preview: false });
        location.reload();
      }
    }
    async function csvFile(event) {
      const file = event.target.files[0];
      if (file)
        edit.value = JSON.stringify(
          await api("import", { csv: await file.text() }),
          null,
          2,
        );
      preview.value = "";
    }
    async function download(fmt) {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(await api("export/" + fmt, null, true));
      link.download = "triples." + fmt;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 5000);
    }
    return {
      api,
      page,
      en,
      t,
      q,
      results,
      data,
      center,
      animated,
      toggleMotion,
      fitGraph,
      bilingual,
      history,
      stats,
      error,
      busy,
      chats,
      language,
      simple,
      token,
      adminPanel,
      desk,
      processing,
      enterPanel,
      openCandidate,
      afterPublication,
      kind,
      filter,
      list,
      edit,
      reason,
      preview,
      offset,
      fields,
      labels,
      go,
      search,
      relabel,
      detail,
      focus,
      back,
      reset,
      ask,
      load,
      save,
      download,
      merge,
      target,
      csvFile,
    };
  },
})
  .component("processing", Processing)
  .component("expert-desk", ExpertDesk)
  .component("source-metadata", SourceMetadata)
  .component("cited-text", CitedText)
  .component("chat-sources", ChatSources)
  .component("notes", {
    props:["record","en"],
    template:`<section>
      <details v-for="(p,i) in record.figures" :key="p.slug" :open="i===0">
        <summary>{{p.title}} · PDF {{p.page}}</summary>
        <small>{{p.book}} · 原图可点击放大</small>
        <a :href="p.url" target="_blank" rel="noopener"><img :src="p.url" :alt="p.title" loading="lazy" style="width:100%;display:block"></a>
        <p>{{p.note}}</p><p v-if="p.extra">{{p.extra}}</p>
      </details>
      <details v-if="record.exercises?.length"><summary>附加习题 · 不作为知识结论</summary>
        <evidence :items="Array.from(new Map(record.exercises.flatMap(x=>x.sources).map(s=>[s.id,s])).values())" :en="en"/>
      </details>
    </section>`
  })
  .component("evidence", {
    props: ["items","en"],
    template:
      '<details v-for="s in items" :key="s.id"><summary>{{s.book}} · PDF {{s.page}} · {{s.chapter}}</summary><source-metadata :source="s" :en="en"/><small>{{s.presentation||"OCR"}}</small><p>{{s.text}}</p></details>',
  })
  .use({
    install(app) {
      app.config.errorHandler = (e) =>
        (app._instance.setupState.error = e.message);
    },
  })
  .mount("#app");
