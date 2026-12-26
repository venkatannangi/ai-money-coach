import { useCallback, useEffect, useState } from "react";
import { ApiError, getRun, type Run } from "./api";
import { Dashboard } from "./Dashboard";
import { Start } from "./Start";

const CHECK_EVERY_MS = 2000;

// The run's ID stays in the address, so a refresh doesn't lose the dashboard.
const idFromAddress = () => /^#run=([\w-]+)$/.exec(location.hash)?.[1] ?? null;

export function App() {
  const [runId, setRunId] = useState(idFromAddress);
  const [run, setRun] = useState<Run | null>(null);
  const [problem, setProblem] = useState("");

  useEffect(() => {
    const follow = () => setRunId(idFromAddress());
    addEventListener("hashchange", follow);
    return () => removeEventListener("hashchange", follow);
  }, []);

  const load = useCallback(async (id: string) => {
    try {
      const latest = await getRun(id);
      if (idFromAddress() !== id) return; // the user has moved on
      setRun(latest);
      setProblem("");
    } catch (error) {
      if (idFromAddress() !== id) return;
      setProblem((error as Error).message);
      if (error instanceof ApiError && error.status === 404) location.hash = "";
    }
  }, []);

  useEffect(() => {
    setRun(null);
    if (runId) {
      setProblem("");
      void load(runId);
    }
  }, [runId, load]);

  const working = run?.status === "analysing";
  useEffect(() => {
    if (!working || !runId) return;
    const timer = setInterval(() => void load(runId), CHECK_EVERY_MS);
    return () => clearInterval(timer);
  }, [working, runId, load]);

  return (
    <>
      <header className="top">
        <a className="brand" href="#">
          AI Money Coach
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
        {!runId && (
          <Start
            onCreated={(id) => {
              setProblem("");
              location.hash = `run=${id}`;
            }}
          />
        )}
        {runId && !run && !problem && <p role="status">Loading your dashboard…</p>}
        {runId && run && <Dashboard key={run.id} run={run} onChanged={() => load(run.id)} />}
      </main>
      <footer>
        <p>
          <strong>Guidance, not financial advice.</strong> AI Money Coach helps with budgeting and spending. It isn’t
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
