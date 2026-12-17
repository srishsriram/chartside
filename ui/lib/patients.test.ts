import assert from "node:assert/strict";
import { test } from "node:test";

import { label, matches } from "./patients.ts";

const PATIENT = {
  id: "81e7dab0-274e-c20e-2644-5c147739ad24",
  name: "Testá Fakename",
  gender: "male",
  age_years: 61,
  active_problems: 3,
  last_visit: null,
};

test("finds a patient by name without accents or case", () => {
  for (const filter of ["testa", "TESTÁ", "fake", "testa fakename", " "]) assert.ok(matches(PATIENT, filter), filter);
  assert.ok(!matches(PATIENT, "nobody"));
});

test("finds a patient by sex, exact age or the start of the id", () => {
  for (const filter of ["male", "61", "81e7"]) assert.ok(matches(PATIENT, filter), filter);
  for (const filter of ["female", "6"]) assert.ok(!matches(PATIENT, filter), filter);
});

test("a patient without a name is found and shown by id", () => {
  assert.ok(matches({ ...PATIENT, name: null }, "81e7"));
  assert.equal(label(null, PATIENT.id), "81e7dab0-274e…");
  assert.equal(label("Testá Fakename", PATIENT.id), "Testá Fakename");
});
