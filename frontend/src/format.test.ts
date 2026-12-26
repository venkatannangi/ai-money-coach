import assert from "node:assert/strict";
import { test } from "node:test";
import { goalMonths, money, readPounds, showDay, showMonth } from "./format.ts";

test("money shows pounds and pence", () => {
  assert.equal(money(727500), "£7,275.00");
  assert.equal(money(-895), "-£8.95");
  assert.equal(money(0), "£0.00");
});

test("dates don't move with the time zone", () => {
  assert.equal(showDay("2026-10-01"), "1 Oct 2026");
  assert.equal(showMonth("2027-08-01"), "August 2027");
  assert.equal(showMonth("2026-12"), "December 2026");
});

test("typed amounts become whole pence", () => {
  for (const [text, pence] of [["1200", 120000], ["£1,200.5", 120050], [" 19.99 ", 1999], ["1.15", 115]] as const)
    assert.equal(readPounds(text), pence);
  for (const text of ["", "abc", "-5", "1.234", "12,00", "1e3"]) assert.equal(readPounds(text), null);
});

test("goal months start one month after saving can begin", () => {
  assert.deepEqual(goalMonths("2026-12-30", new Date(2026, 11, 26), 2), ["2027-02", "2027-03"]);
  assert.deepEqual(goalMonths("2025-03-31", new Date(2026, 10, 5), 2), ["2026-12", "2027-01"]);
});
