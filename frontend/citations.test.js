import test from "node:test"
import assert from "node:assert/strict"
import { cite } from "./citations.js"

test("facts and answers share references, keeping different excerpts on the same page distinct", () => {
  const record = {
    facts: ["绕组[3d26e6a3cf-125-20]"],
    answer: "三相电路[3d26e6a3cf-125-3][3d26e6a3cf-125-20]。",
    sources: [{id: "3d26e6a3cf-125-3"}, {id: "3d26e6a3cf-125-20"}],
  }
  const result = cite(record, "turn1")
  assert.equal(result.facts[0][1], result.answer[3])
  assert.equal(result.answer[1].source, record.sources[0])
  assert.equal(result.answer[1].number, 2)
  assert.notEqual(result.answer[1].target, cite(record, "turn2").answer[1].target)
})

test("allow lazy loading of omitted sources and preserve ordinary brackets", () => {
  const record = {facts: [], answer: "[注]电压[V][0123456789abcdef-12-3]", sources: []}
  const {answer, references} = cite(record, "turn1")
  assert.equal(answer[0], "[注]电压[V]")
  assert.equal(references[0].id, "0123456789abcdef-12-3")
  assert.equal(record.sources.length, 0)
})
