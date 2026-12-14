import assert from "node:assert/strict";
import { test } from "node:test";

import { SseParser } from "./sse.ts";

test("parses events split across network chunks", () => {
  const parser = new SseParser();
  assert.deepEqual(parser.push('event: token\ndata: {"text": "BM'), []);
  assert.deepEqual(parser.push('I"}\n\nevent: final\r\ndata: {"verified": true}\r\n\r\n'), [
    { event: "token", data: { text: "BMI" } },
    { event: "final", data: { verified: true } },
  ]);
});

test("keeps an unfinished block until it completes", () => {
  const parser = new SseParser();
  assert.deepEqual(parser.push('event: status\ndata: {"tool": "fhir_search"}\n'), []);
  assert.deepEqual(parser.push("\n"), [{ event: "status", data: { tool: "fhir_search" } }]);
});
