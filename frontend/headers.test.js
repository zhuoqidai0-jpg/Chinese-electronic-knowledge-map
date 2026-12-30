import assert from "node:assert/strict";
import test from "node:test";
import { apiHeaders } from "./headers.js";

test("reader requests preserve browser authentication even after admin use", () => {
  for (const path of ["stats", "search?q=admin", "graph/x", "source/x", "ask", "retrieve", "knowledge"]) {
    for (const token of ["", "test"]) {
      assert.equal("Authorization" in apiHeaders(path, token), false);
    }
  }
});

test("admin requests send a Bearer header only with a token", () => {
  for (const path of ["admin", "admin/node", "processing?state=pending", "processing/decision", "processing/expert?state=expert", "processing/expert/publish", "merge", "import", "export/csv"]) {
    assert.equal(apiHeaders(path, "test").Authorization, "Bearer test");
    assert.equal("Authorization" in apiHeaders(path, ""), false);
  }
});
