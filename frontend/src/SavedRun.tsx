import { useState } from "react";
import { createSavedRun, type Run } from "./api";
import { COACH_NAME } from "./brand";
import { showDay } from "./format";

/** Opens the saved run. It needs no internet and no AI, so it's also the way out when the AI isn't available. */
export function SavedRunButton() {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");

  async function open() {
    setBusy(true);
    setProblem("");
    try {
      location.hash = `run=${(await createSavedRun()).id}`;
    } catch (error) {
      setProblem((error as Error).message);
      setBusy(false);
    }
  }

  return (
    <>
      <button type="button" disabled={busy} onClick={() => void open()}>
        Watch a saved run
      </button>
      {problem && (
        <p className="field-problem" role="alert">
          {problem}
        </p>
      )}
    </>
  );
}

export function SavedRunLabel({ run }: { run: Run }) {
  if (!run.recorded_on) return null;
  return (
    <aside className="saved-run" aria-label="Saved run">
      <strong>Saved run</strong>
      <p>
        The AI team did this work on {showDay(run.recorded_on)}, using sample data. You’re watching it played back with
        the waits shortened. No AI is working now, and nothing is sent to Groq unless you ask {COACH_NAME} a question.
      </p>
    </aside>
  );
}
