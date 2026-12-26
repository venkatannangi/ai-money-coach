import type { AgentEvent, Status } from "./api";
import { COACH_NAME } from "./brand.ts"; // the full name, so the tests can run without a build

export const TEAM = {
  coach: { name: COACH_NAME, job: "Leads the team. Gives each agent a task, then writes your summary." },
  categoriser: { name: "Categoriser", job: "Works out what each unfamiliar payment was for." },
  waste_finder: { name: "Waste Finder", job: "Checks subscriptions, price rises and possible double charges." },
  planner: { name: "Planner", job: "Turns what the team found into savings that could reach your goal." },
} as const;

export type Role = keyof typeof TEAM;
export type State = "waiting" | "working" | "paused" | "done" | "stopped" | "skipped";

const BEFORE_START: Record<Role, string> = {
  coach: "About to start.",
  categoriser: `Waiting for a task from ${COACH_NAME}.`,
  waste_finder: `Waiting for a task from ${COACH_NAME}.`,
  planner: "Waiting for the Categoriser and the Waste Finder.",
};

/** What to show for one agent, worked out from the steps so far. */
export function agentView(role: Role, events: AgentEvent[], run: Status) {
  const own = events.filter((e) => e.agent === role);
  const last = own.at(-1);
  const skills = [
    ...new Set(own.filter((e) => e.kind === "skill_loaded").map((e) => /the (\S+) skill/.exec(e.message)?.[1] ?? "")),
  ].filter(Boolean);

  // Keep showing the task or result: skills have their own line, old waits are over, and "Planner finished" says little.
  const worthShowing = (e: AgentEvent) =>
    !["skill_loaded", "waiting"].includes(e.kind) && e.message !== `${TEAM[role].name} finished`;
  const latest = last?.kind === "waiting" ? last : (own.findLast(worthShowing) ?? last);
  let state: State;
  let message = latest ? `${latest.message}.` : BEFORE_START[role];

  if (!last) {
    state = run === "analysing" ? "waiting" : run === "ready" ? "skipped" : "stopped";
    if (state === "skipped") message = "There was nothing left for this agent to do.";
    if (state === "stopped") message = "Didn’t get to start.";
  } else if (last.kind === "finished") {
    // The Coach comes back at the end to write the summary.
    const waitingForTeam = role === "coach" && run === "analysing" && own.filter((e) => e.kind === "finished").length < 2;
    state = waitingForTeam ? "waiting" : "done";
  } else if (run === "failed") {
    state = "stopped";
  } else {
    state = last.kind === "waiting" ? "paused" : "working";
  }
  return { state, message, skills };
}

/** Whole seconds from the first step until the last one, or until now while the team is working. */
export function secondsTaken(events: AgentEvent[], run: Status, now: number): number {
  if (!events.length) return 0;
  const end = run === "analysing" ? now : Date.parse(events.at(-1)!.created_at);
  return Math.max(0, Math.round((end - Date.parse(events[0].created_at)) / 1000));
}
