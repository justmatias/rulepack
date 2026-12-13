import assert from "node:assert/strict";
import test from "node:test";
import { compare } from "./quality.mjs";

const baseline = { complex: 4, duplication: 4, average: 3, maintainability: 80 };

test("existing debt and changes within the duplication budget pass", () => {
  assert.equal(compare(baseline, baseline).failed, false);
  assert.equal(compare(baseline, { ...baseline, average: 9, maintainability: 10 }).failed, false);
  assert.equal(compare({ ...baseline, duplication: 1 }, { ...baseline, duplication: 3 }).failed, false);
});

test("each regression fails and remains visible in the summary", () => {
  for (const metric of ["complex", "duplication"]) {
    const result = compare(baseline, { ...baseline, [metric]: 5 });
    assert.equal(result.failed, true);
    assert.match(result.summary, /4.*5.*Fail/);
  }
});
