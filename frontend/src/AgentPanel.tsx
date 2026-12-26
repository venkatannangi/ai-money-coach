import { useEffect, useState } from "react";
import { followAgents, type AgentEvent, type Run } from "./api";
import { agentView, secondsTaken, TEAM, type Role, type State } from "./team";

const LABELS: Record<State, string> = {
  waiting: "Waiting",
  working: "Working",
  paused: "Paused",
  done: "Done",
  stopped: "Stopped",
  skipped: "Not needed",
};
const MARKS: Record<State, string> = { waiting: "○", working: "●", paused: "‖", done: "✓", stopped: "×", skipped: "–" };

function Agent({ role, run, events }: { role: Role; run: Run; events: AgentEvent[] }) {
  const { state, message, skills } = agentView(role, events, run.status);
  const found = role === "waste_finder" ? run.findings : role === "planner" ? run.plan.actions : [];
  return (
    <li className={`agent ${state}`}>
      <div className="agent-top">
        <h3>{TEAM[role].name}</h3>
        <span className="state">
          <span aria-hidden="true">{MARKS[state]}</span> {LABELS[state]}
        </span>
      </div>
      <p className="quiet">{TEAM[role].job}</p>
      <p>{message}</p>
      {found.length > 0 && (
        <ul className="found">
          {found.map((item) => (
            <li key={item.id}>{item.title}</li>
          ))}
        </ul>
      )}
      {skills.length > 0 && <p className="quiet">Skill used: {skills.join(", ")}</p>}
    </li>
  );
}

export function AgentPanel({ run, onChanged }: { run: Run; onChanged: () => void }) {
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const [now, setNow] = useState(Date.now);
  const [open, setOpen] = useState(run.status !== "ready"); // closed only when coming back to a finished run

  useEffect(() => {
    setEvents([]);
    return followAgents(
      run.id,
      (event) => {
        setEvents((before) => [...before, event]);
        if (event.kind === "tool_finished") onChanged(); // something may have been saved, so update the dashboard
      },
      onChanged,
      onChanged,
    );
  }, [run.id, onChanged]);

  const working = run.status === "analysing";
  useEffect(() => {
    if (!working) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [working]);

  const seconds = secondsTaken(events, run.status, now);
  return (
    <section className="card" aria-labelledby="team">
      <div className="heading">
        <h2 id="team">Your AI team</h2>
        <span className="quiet">
          {run.recorded_on ? "Saved run" : working ? `Working for ${seconds}s` : `${run.status === "ready" ? "Finished in" : "Stopped after"} ${seconds}s`}
        </span>
        {run.status === "ready" && (
          <button aria-expanded={open} onClick={() => setOpen(!open)}>
            {open ? "Hide" : "Show what they did"}
          </button>
        )}
      </div>
      <p className="hidden" role="status">
        {working && events.at(-1)?.message}
      </p>
      <ol className="team" hidden={!open}>
        <li>
          <ul>
            <Agent role="coach" run={run} events={events} />
          </ul>
        </li>
        <li>
          <ul>
            <Agent role="categoriser" run={run} events={events} />
            <Agent role="waste_finder" run={run} events={events} />
          </ul>
        </li>
        <li>
          <ul>
            <Agent role="planner" run={run} events={events} />
          </ul>
        </li>
      </ol>
      <details hidden={!open}>
        <summary>Every step so far ({events.length})</summary>
        <ol className="steps">
          {events.map((event) => (
            <li key={event.id}>
              <span className="quiet">{secondsTaken([events[0], event], "ready", 0)}s</span> {event.message}
            </li>
          ))}
        </ol>
      </details>
    </section>
  );
}
