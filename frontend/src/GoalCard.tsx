import { useState, type FormEvent } from "react";
import { startAnalysis, type Run } from "./api";
import { SavedRunButton } from "./SavedRun";
import { goalMonths, money, readPounds, showMonth } from "./format";

const SAMPLE_GOAL = { name: "Holiday", pence: 120000, date: "2027-08-01" };

type Props = { run: Run; onStarted: () => Promise<void>; onReview: () => void };

export function GoalCard({ run, onStarted, onReview }: Props) {
  const months = goalMonths(run.overview.to, new Date());
  const first = run.goal ?? (run.is_sample ? SAMPLE_GOAL : null);
  const firstMonth = first?.date.slice(0, 7) ?? "";
  const [name, setName] = useState(first?.name ?? "");
  const [amount, setAmount] = useState(first ? String(first.pence / 100) : "");
  const [month, setMonth] = useState(months.includes(firstMonth) ? firstMonth : "");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");

  if (run.goal && (run.status === "analysing" || run.status === "ready")) {
    return (
      <section className="card goal" aria-labelledby="goal">
        <h2 id="goal">
          {run.goal.name}: {money(run.goal.pence)} by {showMonth(run.goal.date)}
        </h2>
        {run.status === "analysing" ? (
          <p role="status">
            <span className="dot" aria-hidden="true" />{" "}
            {run.recorded_on
              ? "Playing back the AI team’s work. This takes about 15 seconds."
              : "The AI team is looking through your payments. This usually takes about a minute."}
          </p>
        ) : (
          <>
            <p>{run.summary}</p>
            <button className="primary" onClick={onReview}>
              Review your plan
            </button>
          </>
        )}
      </section>
    );
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const pence = readPounds(amount);
    if (!name.trim()) return setProblem("Give your goal a name, such as Holiday.");
    if (pence === null || pence < 100) return setProblem("Enter an amount of at least £1, such as 1200 or 1,200.50.");
    if (!month) return setProblem("Choose the month you want the money by.");
    setBusy(true);
    setProblem("");
    try {
      await startAnalysis(run.id, { name: name.trim(), pence, date: `${month}-01` });
    } catch (error) {
      setProblem((error as Error).message);
      setBusy(false);
      return;
    }
    await onStarted();
    setBusy(false);
  }

  return (
    <section className="card goal" aria-labelledby="goal">
      <h2 id="goal">What are you saving for?</h2>
      {run.status === "failed" && (
        <div className="alert" role="alert">
          <p>
            <strong>The analysis didn’t finish.</strong> {run.problem} Your dashboard still works.
          </p>
          <SavedRunButton />
        </div>
      )}
      <form onSubmit={(event) => void submit(event)} noValidate>
        <label>
          Goal
          <input value={name} maxLength={60} placeholder="Holiday" onChange={(e) => setName(e.target.value)} />
        </label>
        <label>
          Amount (£)
          <input value={amount} inputMode="decimal" placeholder="1200" onChange={(e) => setAmount(e.target.value)} />
        </label>
        <label>
          Ready by the start of
          <select value={month} onChange={(e) => setMonth(e.target.value)}>
            <option value="">Choose a month</option>
            {months.map((m) => (
              <option key={m} value={m}>
                {showMonth(m)}
              </option>
            ))}
          </select>
        </label>
        <button className="primary" disabled={busy}>
          {busy ? "Starting…" : run.status === "failed" ? "Try the analysis again" : "Start AI analysis"}
        </button>
      </form>
      {problem && (
        <p className="field-problem" role="alert">
          {problem}
        </p>
      )}
      <p className="quiet">This sends your payment details, without account numbers, to Groq, a third-party AI provider.</p>
    </section>
  );
}
