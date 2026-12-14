import assert from "node:assert/strict";
import { test } from "node:test";

import { chipLabel, segments } from "./citations.ts";

const OBS = "3c65036d-d175-f867-c8f4-1e611fd9259a";
const CHUNK = "100f764d-bf12-9539-5926-bb518bf462b7:0";
const GUIDE = "guideline:uspstf-hypertension-screening:2";

test("splits text and grouped citations, leaving other brackets as text", () => {
  assert.deepEqual(segments(`BMI 28.84 [${OBS}]. On [NuvaRing] [${CHUNK}, ${GUIDE}].`), [
    { kind: "text", text: "BMI 28.84 " },
    { kind: "cite", ids: [OBS] },
    { kind: "text", text: ". On [NuvaRing] " },
    { kind: "cite", ids: [CHUNK, GUIDE] },
    { kind: "text", text: "." },
  ]);
});

test("chip labels are short", () => {
  assert.equal(chipLabel(OBS), "…d9259a");
  assert.equal(chipLabel(CHUNK), "note …f462b7:0");
  assert.equal(chipLabel(GUIDE), "uspstf hypertension screening §2");
});
