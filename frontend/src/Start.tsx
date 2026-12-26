import { useRef, useState } from "react";
import { createSampleRun, uploadStatement } from "./api";
import { CAPTION, NAME_MEANING } from "./brand";
import { SavedRunButton } from "./SavedRun";

export function Start({ onCreated }: { onCreated: (id: string) => void }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const picker = useRef<HTMLInputElement>(null);

  async function create(send: () => Promise<{ id: string }>) {
    setBusy(true);
    setProblem("");
    try {
      onCreated((await send()).id);
    } catch (error) {
      setProblem((error as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="start">
      <h1>{CAPTION}</h1>
      <p className="lead">
        Add a bank statement and set a savings goal. A team of AI agents looks for waste and suggests a plan, and
        nothing goes into the plan until you approve it.
      </p>

      <section className="card notice" aria-labelledby="notice">
        <h2 id="notice">Before you add a statement</h2>
        <ul>
          <li>Your statement is read on this computer. Account numbers and sort codes are removed.</li>
          <li>
            When you start the AI analysis, payment details such as shop names, dates and amounts are sent to{" "}
            <strong>Groq, a third-party AI provider</strong>. Nothing is sent before then.
          </li>
        </ul>
      </section>

      <div className="choices">
        <section className="card">
          <h2>Try it with sample data</h2>
          <p>Three months of payments from a made-up person in Manchester.</p>
          <button className="primary" disabled={busy} onClick={() => void create(createSampleRun)}>
            Try sample data
          </button>
        </section>
        <section className="card">
          <h2>Use your own statement</h2>
          <p>A CSV file from your bank, up to 2 MB. It needs a date, a description and an amount.</p>
          <input
            ref={picker}
            type="file"
            accept=".csv,text/csv"
            aria-label="Statement CSV file"
            hidden
            onChange={(event) => {
              const file = event.target.files?.[0];
              event.target.value = ""; // so the same file can be chosen again after a fix
              if (file) void create(() => uploadStatement(file));
            }}
          />
          <button disabled={busy} onClick={() => picker.current?.click()}>
            Choose a CSV file
          </button>
        </section>
      </div>

      <section className="card saved-choice">
        <div>
          <h2>Short on time, or offline?</h2>
          <p>Watch the AI team’s earlier work on the sample data. It doesn’t use the AI service.</p>
        </div>
        <div>
          <SavedRunButton />
        </div>
      </section>

      <section aria-labelledby="about">
        <h2 id="about">About the name</h2>
        <p>{NAME_MEANING}</p>
      </section>

      {busy && <p role="status">Reading the statement…</p>}
      {problem && (
        <div className="alert" role="alert">
          <p>
            <strong>We couldn’t open that statement.</strong> {problem}
          </p>
        </div>
      )}
    </div>
  );
}
