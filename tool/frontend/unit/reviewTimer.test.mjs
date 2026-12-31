import assert from "node:assert/strict";
import { test } from "node:test";
import { ReviewTimer } from "../src/hooks/reviewTimer.js";

function setup() {
  const clock = { ms: 0 };
  return { clock, timer: new ReviewTimer(() => clock.ms) };
}

test("counts only the open question while the tab is visible", () => {
  const { clock, timer } = setup();
  clock.ms = 5000;
  timer.focus("a");
  clock.ms = 7000;
  timer.setVisible(false);
  clock.ms = 60000;
  assert.equal(timer.seconds("a"), 2);
  timer.setVisible(true);
  clock.ms = 61500;
  assert.equal(timer.seconds("a"), 3.5);
  timer.focus("b");
  clock.ms = 71500;
  assert.equal(timer.seconds("a"), 3.5);
  assert.equal(timer.seconds("b"), 10);
});

test("returning to a question continues its time, and saving starts over", () => {
  const { clock, timer } = setup();
  timer.focus("a");
  clock.ms = 1000;
  timer.focus("b");
  clock.ms = 2000;
  timer.focus("a");
  clock.ms = 4000;
  assert.equal(timer.seconds("a"), 3);
  timer.clear("a");
  assert.equal(timer.seconds("a"), 0);
  clock.ms = 4500;
  assert.equal(timer.seconds("a"), 0.5);
  assert.equal(timer.seconds("b"), 1);
});

test("opening a question in a hidden tab or closing it counts nothing", () => {
  const { clock, timer } = setup();
  timer.setVisible(false);
  timer.focus("a");
  clock.ms = 9000;
  assert.equal(timer.seconds("a"), 0);
  timer.setVisible(true);
  timer.focus(null);
  clock.ms = 20000;
  assert.equal(timer.seconds("a"), 0);
});
