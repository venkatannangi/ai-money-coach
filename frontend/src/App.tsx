import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, getRun, type Plan, type Run } from "./api";
import { APP_NAME } from "./brand";
import { Dashboard } from "./Dashboard";
import { DeleteData } from "./DeleteData";
import { Helper } from "./Helper";
import { Start } from "./Start";

// The run's ID stays in the address, so a refresh doesn't lose the dashboard.
const idFromAddress = () => /^#run=([\w-]+)$/.exec(location.hash)?.[1] ?? null;

export function App() {
  const [runId, setRunId] = useState(idFromAddress);
  const [run, setRun] = useState<Run | null>(null);
  const [problem, setProblem] = useState("");
  const [deleted, setDeleted] = useState(false);

  useEffect(() => {
    const follow = () => setRunId(idFromAddress());
    addEventListener("hashchange", follow);
    return () => removeEventListener("hashchange", follow);
  }, []);

  const newest = useRef(0);
  const load = useCallback(async (id: string) => {
    const request = ++newest.current;
    // Skip answers that arrive late, or after the user has moved on.
    const outdated = () => request !== newest.current || idFromAddress() !== id;
    try {
      const latest = await getRun(id);
      if (outdated()) return;
      setRun(latest);
      setProblem("");
    } catch (error) {
      if (outdated()) return;
      setProblem((error as Error).message);
      if (error instanceof ApiError && error.status === 404) location.hash = "";
    }
  }, []);

  useEffect(() => {
    setRun(null);
    if (runId) {
      setDeleted(false);
      setProblem("");
      void load(runId);
    }
  }, [runId, load]);

  const reload = useCallback(async () => {
    if (runId) await load(runId);
  }, [runId, load]);

  const showPlan = useCallback((plan: Plan) => {
    newest.current++; // an older answer must not undo this
    setRun((before) => before && { ...before, plan });
  }, []);

  return (
    <>
      <header className="top">
        <a className="brand" href="#">
          <img src="/logo.svg" alt="" width="52" height="52" />
          {APP_NAME}
        </a>
        {runId && <a href="#">Use another statement</a>}
      </header>
      <main>
        {problem && (
          <div className="alert" role="alert">
            <p>{problem}</p>
            {runId && <button onClick={() => void load(runId)}>Try again</button>}
          </div>
        )}
        {deleted && !runId && (
          <p className="card" role="status">
            Your data has been deleted from this computer.
          </p>
        )}
        {!runId && (
          <Start
            onCreated={(id) => {
              setProblem("");
              location.hash = `run=${id}`;
            }}
          />
        )}
        {runId && !run && !problem && <p role="status">Loading your dashboard…</p>}
        {runId && run && <Dashboard key={run.id} run={run} onChanged={reload} onPlan={showPlan} />}
      </main>
      <Helper key={runId} run={run?.id === runId ? run : null} />
      <footer>
        <div>
          <DeleteData
            onDeleted={() => {
              newest.current++; // ignore anything still loading
              setProblem("");
              setDeleted(true);
              location.hash = "";
              scrollTo(0, 0);
            }}
          />
        </div>
        <p>
          <strong>Guidance, not financial advice.</strong> {APP_NAME} helps with budgeting and spending. It isn’t
          regulated and doesn’t recommend financial products.
        </p>
        <p>
          Worried about debt? Get free help from{" "}
          <a href="https://www.moneyhelper.org.uk/" target="_blank" rel="noreferrer">
            MoneyHelper
          </a>{" "}
          or{" "}
          <a href="https://www.stepchange.org/" target="_blank" rel="noreferrer">
            StepChange
          </a>
          .
        </p>
      </footer>
    </>
  );
}
