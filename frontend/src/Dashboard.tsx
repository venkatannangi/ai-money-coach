import { useCallback, useRef, useState } from "react";
import { AgentPanel } from "./AgentPanel";
import type { Plan, Run } from "./api";
import { money, showDay, showMonth } from "./format";
import { Findings } from "./Findings";
import { GoalCard } from "./GoalCard";
import { PlanReview } from "./PlanReview";
import { SavedRunLabel } from "./SavedRun";

const NEEDS_REVIEW = "Needs review";

function ReviewMark() {
  return (
    <span className="review">
      <span aria-hidden="true">!</span> {NEEDS_REVIEW}
    </span>
  );
}

function Totals({ run }: { run: Run }) {
  const { overview } = run;
  const months = overview.months === 1 ? "1 month" : `${overview.months} months`;
  return (
    <dl className="totals">
      <div>
        <dt>Income</dt>
        <dd>{money(overview.money_in_pence)}</dd>
        <dd className="quiet">over {months}</dd>
      </div>
      <div>
        <dt>Spending</dt>
        <dd>{money(overview.money_out_pence)}</dd>
        <dd className="quiet">over {months}, after refunds</dd>
      </div>
      <div>
        <dt>Regular payments</dt>
        <dd>{money(overview.recurring_pence)}</dd>
        <dd className="quiet">every month</dd>
      </div>
    </dl>
  );
}

function Categories({ run }: { run: Run }) {
  const rows = run.overview.by_category;
  const largest = Math.max(...rows.map((r) => r.pence), 1);
  return (
    <section className="card" aria-labelledby="categories">
      <h2 id="categories">Spending by category</h2>
      <table className="bars">
        <thead>
          <tr>
            <th scope="col">Category</th>
            <th scope="col" colSpan={2}>
              Total
            </th>
            <th scope="col">Monthly average</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.category}>
              <th scope="row">{row.category === NEEDS_REVIEW ? <ReviewMark /> : row.category}</th>
              <td className="track" aria-hidden="true">
                <div
                  className={row.category === NEEDS_REVIEW ? "bar unsorted" : "bar"}
                  style={{ width: `${(Math.max(row.pence, 0) / largest) * 100}%` }}
                />
              </td>
              <td className="number">{money(row.pence)}</td>
              <td className="number quiet">{money(row.monthly_pence)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function Months({ run }: { run: Run }) {
  return (
    <section className="card" aria-labelledby="months">
      <h2 id="months">Month by month</h2>
      <table>
        <thead>
          <tr>
            <th scope="col">Month</th>
            <th scope="col" className="number">Income</th>
            <th scope="col" className="number">Spending</th>
            <th scope="col" className="number">Left over</th>
          </tr>
        </thead>
        <tbody>
          {run.overview.by_month.map((m) => (
            <tr key={m.month}>
              <th scope="row">{showMonth(m.month)}</th>
              <td className="number">{money(m.in_pence)}</td>
              <td className="number">{money(m.out_pence)}</td>
              <td className="number">{money(m.in_pence - m.out_pence)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function Regular({ run }: { run: Run }) {
  const rows = [...run.recurring].sort((a, b) => b.monthly_pence - a.monthly_pence);
  return (
    <section className="card" aria-labelledby="regular">
      <h2 id="regular">Regular payments</h2>
      {rows.length === 0 ? (
        <p>No regular payments found in this statement.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th scope="col">Paid to</th>
              <th scope="col" className="number">Each month</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.merchant}>
                <th scope="row">
                  {r.merchant} {r.essential && <span className="quiet">Essential</span>}
                </th>
                <td className="number">{money(r.monthly_pence)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function Transactions({ run }: { run: Run }) {
  const [show, setShow] = useState("all");
  const categories = [...new Set(run.transactions.map((t) => t.category).filter((c) => c !== null))].sort();
  const reviewCount = run.overview.needs_review;
  // After the analysis the chosen group may be gone, so fall back to everything.
  const chosen = (show === "review" && reviewCount > 0) || categories.includes(show) ? show : "all";
  const rows = run.transactions.filter(
    (t) => chosen === "all" || (chosen === "review" ? t.needs_review : t.category === chosen),
  );
  return (
    <section className="card" aria-labelledby="transactions">
      <div className="heading">
        <h2 id="transactions">Transactions</h2>
        <label>
          Show{" "}
          <select value={chosen} onChange={(e) => setShow(e.target.value)}>
            <option value="all">All</option>
            {reviewCount > 0 && <option value="review">{`${NEEDS_REVIEW} (${reviewCount})`}</option>}
            {categories.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
      </div>
      {reviewCount > 0 && (
        <p>
          <ReviewMark /> marks {reviewCount} {reviewCount === 1 ? "payment" : "payments"} without a definite category.
          {run.status !== "ready" && " The AI analysis will try to sort them."}
        </p>
      )}
      <p className="quiet" role="status">
        Showing {rows.length} of {run.transactions.length}
      </p>
      <div className="scroll" tabIndex={0} role="region" aria-labelledby="transactions">
        <table>
          <thead>
            <tr>
              <th scope="col">Date</th>
              <th scope="col">Description</th>
              <th scope="col">Category</th>
              <th scope="col" className="number">Amount</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((t) => (
              <tr key={t.id}>
                <td className="date">{showDay(t.date)}</td>
                <td className="description">{t.description}</td>
                <td>
                  {t.category} {t.needs_review && <ReviewMark />}
                </td>
                <td className="number">{t.amount_pence > 0 ? `+${money(t.amount_pence)}` : money(t.amount_pence)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

type Props = { run: Run; onChanged: () => Promise<void>; onPlan: (plan: Plan) => void };

export function Dashboard({ run, onChanged, onPlan }: Props) {
  const [attempt, setAttempt] = useState(0); // each new analysis gets a fresh panel
  const planCard = useRef<HTMLElement>(null);
  const refresh = useCallback(() => void onChanged(), [onChanged]);
  return (
    <div className="dashboard">
      <SavedRunLabel run={run} />
      <div>
        <h1>Your money</h1>
        <p className="quiet">
          {showDay(run.overview.from)} to {showDay(run.overview.to)}
          {run.is_sample && " · Sample data, not a real person"}
        </p>
      </div>
      <Totals run={run} />
      <GoalCard
        run={run}
        onStarted={async () => {
          setAttempt((n) => n + 1);
          await onChanged();
        }}
        onReview={() => {
          planCard.current?.focus({ preventScroll: true });
          planCard.current?.scrollIntoView();
        }}
      />
      {run.status !== "imported" && <AgentPanel key={attempt} run={run} onChanged={refresh} />}
      {run.status === "ready" && (
        <>
          <Findings run={run} />
          <PlanReview run={run} onPlan={onPlan} ref={planCard} />
        </>
      )}
      <Categories run={run} />
      <div className="pair">
        <Months run={run} />
        <Regular run={run} />
      </div>
      <Transactions run={run} />
    </div>
  );
}
