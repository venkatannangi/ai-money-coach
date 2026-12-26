import assert from "node:assert/strict";
import { test } from "node:test";
import { COACH_NAME } from "./brand.ts";
import { agentView, secondsTaken, type Role } from "./team.ts";

// The order of steps in a real run on 26 December 2026.
const REAL_RUN: [Role, string, string][] = [
  ["coach", "started", `${COACH_NAME} is deciding what each agent should do`],
  ["coach", "finished", `${COACH_NAME} handed out the tasks`],
  ["categoriser", "started", "Categoriser started"],
  ["categoriser", "tool_finished", "Categoriser has 12 merchants to identify"],
  ["waste_finder", "started", "Waste Finder started"],
  ["waste_finder", "tool_finished", "Waste Finder has 7 possible issues to check"],
  ["waste_finder", "skill_loaded", "Waste Finder loaded the subscription-audit skill"],
  ["categoriser", "finished", "Categoriser finished"],
  ["waste_finder", "tool_finished", "Waste Finder reported 5 findings"],
  ["waste_finder", "finished", "Waste Finder finished"],
  ["planner", "started", "Planner took over with the team's results"],
  ["planner", "waiting", "Planner is waiting for the free AI service, which can take up to a minute"],
  ["planner", "tool_finished", "Planner proposed 5 actions"],
  ["planner", "finished", "Planner finished"],
  ["coach", "started", `${COACH_NAME} is writing your summary`],
  ["coach", "finished", `${COACH_NAME} finished your summary`],
];
const steps = (count: number) =>
  REAL_RUN.slice(0, count).map(([agent, kind, message], i) => ({
    id: i + 1, agent, kind, message, created_at: new Date(i * 1000).toISOString(),
  }));

test("agents wait, then work", () => {
  assert.equal(agentView("coach", steps(0), "analysing").state, "waiting");
  assert.equal(agentView("coach", steps(1), "analysing").state, "working");
  assert.deepEqual(agentView("planner", steps(6), "analysing"), {
    state: "waiting", message: "Waiting for the Categoriser and the Waste Finder.", skills: [],
  });
});

test("the Coach waits for the team, then finishes", () => {
  assert.equal(agentView("coach", steps(6), "analysing").state, "waiting");
  assert.equal(agentView("coach", steps(15), "analysing").state, "working");
  assert.equal(agentView("coach", steps(16), "analysing").state, "done");
});

test("a finished agent still shows what it did and the skill it used", () => {
  assert.deepEqual(agentView("waste_finder", steps(10), "analysing"), {
    state: "done", message: "Waste Finder reported 5 findings.", skills: ["subscription-audit"],
  });
});

test("loading a skill doesn't hide the task", () => {
  const view = agentView("waste_finder", steps(7), "analysing");
  assert.equal(view.message, "Waste Finder has 7 possible issues to check.");
  assert.deepEqual(view.skills, ["subscription-audit"]);
});

test("waiting for the free service is not shown as working", () => {
  assert.equal(agentView("planner", steps(12), "analysing").state, "paused");
  assert.equal(agentView("planner", steps(13), "analysing").state, "working");
});

test("a failed run leaves nobody looking busy", () => {
  assert.equal(agentView("categoriser", steps(4), "failed").state, "stopped");
  assert.equal(agentView("planner", steps(4), "failed").message, "Didn’t get to start.");
});

test("an agent with no work is skipped", () => {
  assert.equal(agentView("categoriser", steps(2), "ready").state, "skipped");
});

test("the clock stops when the run ends", () => {
  assert.equal(secondsTaken([], "analysing", 5000), 0);
  assert.equal(secondsTaken(steps(3), "analysing", 9000), 9);
  assert.equal(secondsTaken(steps(3), "ready", 9000), 2);
});
