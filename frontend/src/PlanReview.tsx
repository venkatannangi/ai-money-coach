import { useRef, useState, type FormEvent, type Ref } from "react";
import { changeAction, type Action, type ActionChange, type Goal, type Plan, type Run } from "./api";
import { money, readPounds, showMonth } from "./format";

const EFFORT = { easy: "Easy", medium: "Some effort", hard: "Hard" };

type Save = (change: ActionChange) => Promise<string>; // the problem, or "" if it was saved

function EditForm({ action, busy, onSave, onClose }: { action: Action; busy: boolean; onSave: Save; onClose: () => void }) {
  const trim = action.type === "trim_category";
  const [text, setText] = useState(trim ? String(action.percent) : action.new_pence ? String(action.new_pence / 100) : "");
  const [problem, setProblem] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    let change: ActionChange;
    if (trim) {
      if (!/^\d{1,3}$/.test(text.trim())) return setProblem("Enter a whole number, such as 15.");
      change = { percent: Number(text) };
    } else {
      const pence = readPounds(text);
      if (pence === null) return setProblem("Enter an amount, such as 12.50.");
      change = { new_pence: pence };
    }
    const failed = await onSave(change);
    if (failed) setProblem(failed);
    else onClose();
  }

  return (
    <form className="edit" onSubmit={(event) => void submit(event)} noValidate>
      <label>
        {trim ? "Spend less by (%), from 5 to 30" : `New monthly cost (£). It’s ${money(action.current_pence ?? 0)} now`}
        <input value={text} inputMode={trim ? "numeric" : "decimal"} autoFocus onChange={(e) => setText(e.target.value)} />
      </label>
      <button className="primary" disabled={busy}>
        Save
      </button>
      <button type="button" onClick={onClose}>
        Discard change
      </button>
      {problem && (
        <p className="field-problem" role="alert">
          {problem}
        </p>
      )}
    </form>
  );
}

function ActionItem({ action, basis, busy, onSave }: { action: Action; basis?: string; busy: boolean; onSave: Save }) {
  const [editing, setEditing] = useState(false);
  const [problem, setProblem] = useState("");
  const item = useRef<HTMLLIElement>(null);
  const set = async (status: Action["status"]) => {
    setProblem(await onSave({ status }));
    item.current?.focus({ preventScroll: true }); // the pressed button has gone
  };
  const needsPrice = action.type === "reduce" && action.new_pence === null;
  const button = (label: string, onClick: () => void, primary = false) => (
    <button className={primary ? "primary" : ""} disabled={busy} aria-label={`${label}: ${action.title}`} onClick={onClick}>
      {label}
    </button>
  );

  return (
    <li className={`action ${action.status}`} ref={item} tabIndex={-1} aria-label={`${action.title}: ${action.status}`}>
      <div className="item-top">
        <h3>{action.title}</h3>
        <strong className="number">
          {action.type === "query_charge" ? "Possible refund" : `Saves ${money(action.monthly_pence)} a month`}
        </strong>
      </div>
      <p>{action.reason}</p>
      <p className="quiet">
        {EFFORT[action.effort]}
        {action.type === "reduce" && action.new_pence !== null && ` · Pay ${money(action.new_pence)} instead of ${money(action.current_pence ?? 0)}`}
        {basis && ` · Based on: ${basis}`}
        {needsPrice && " · Add the new price to count a saving"}
      </p>
      {editing ? (
        <EditForm action={action} busy={busy} onSave={onSave} onClose={() => {
            setEditing(false);
            item.current?.focus({ preventScroll: true });
          }}
        />
      ) : (
        <div className="buttons">
          {action.status === "proposed" ? (
            <>
              {button("Approve", () => void set("approved"), true)}
              {action.type !== "query_charge" &&
                button(action.type === "cancel" ? "Pay less instead" : "Edit", () => setEditing(true))}
              {button("Reject", () => void set("rejected"))}
            </>
          ) : (
            <>
              <span className="decision">
                <span aria-hidden="true">{action.status === "approved" ? "✓" : "×"}</span>{" "}
                {action.status === "approved" ? "Approved" : "Rejected"}
              </span>
              {action.status === "approved" &&
                action.type !== "query_charge" &&
                button(action.type === "cancel" ? "Pay less instead" : "Edit", () => setEditing(true))}
              {button("Undo", () => void set("proposed"))}
            </>
          )}
        </div>
      )}
      {problem && (
        <p className="field-problem" role="alert">
          {problem}
        </p>
      )}
    </li>
  );
}

function Progress({ plan, goal }: { plan: Plan; goal: Goal }) {
  const { forecast, approved_monthly_pence: approved } = plan;
  if (!forecast) return <p>{plan.forecast_problem}</p>;
  const needed = forecast.needed_per_month_pence;
  const undecided = plan.actions.filter((a) => a.status === "proposed").length;
  return (
    <div className="progress">
      <p className="saving">
        <strong>{money(approved)}</strong> a month approved
      </p>
      <div className="meter" aria-hidden="true">
        <div style={{ width: `${Math.min(100, (approved / needed) * 100)}%` }} />
      </div>
      <p role="status">
        {forecast.on_track ? (
          <>
            <strong>✓ On track.</strong> You’d have {money(goal.pence)} for {goal.name} by the end of{" "}
            {showMonth(forecast.finish_month!)}.
          </>
        ) : (
          <>
            You need {money(needed)} a month to be ready by the start of {showMonth(goal.date)}
            {approved > 0 && (
              <>
                , so you’re {money(forecast.short_by_per_month_pence)} a month short. At this rate you’d get there by the
                end of {showMonth(forecast.finish_month!)}
              </>
            )}
            .
          </>
        )}
      </p>
      {undecided > 0 && (
        <p className="quiet">
          {undecided} still to decide. Approving {undecided === 1 ? "it" : "them all"} would make it{" "}
          {money(plan.proposed_monthly_pence)} a month.
        </p>
      )}
      {plan.approved_one_off_pence > 0 && (
        <p className="quiet">
          You might also get {money(plan.approved_one_off_pence)} back once. That isn’t counted above.
        </p>
      )}
    </div>
  );
}

type Props = { run: Run; onPlan: (plan: Plan) => void; ref: Ref<HTMLElement> };

export function PlanReview({ run, onPlan, ref }: Props) {
  const [busy, setBusy] = useState(false);
  const { plan, goal } = run;

  async function save(action: Action, change: ActionChange) {
    setBusy(true);
    try {
      onPlan(await changeAction(run.id, action.id, change));
      return "";
    } catch (error) {
      return (error as Error).message;
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card plan" aria-labelledby="plan" ref={ref} tabIndex={-1}>
      <h2 id="plan">Your plan</h2>
      <p>The team suggests these changes. Only the ones you approve count. You make the changes yourself; the app never contacts anyone.</p>
      {goal && <Progress plan={plan} goal={goal} />}
      <ul className="items">
        {plan.actions.map((action) => (
          <ActionItem
            key={action.id}
            action={action}
            basis={run.findings.find((f) => f.id === action.finding_id)?.title}
            busy={busy}
            onSave={(change) => save(action, change)}
          />
        ))}
      </ul>
    </section>
  );
}
