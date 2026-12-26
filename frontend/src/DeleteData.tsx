import { useRef, useState } from "react";
import { deleteEverything } from "./api";
import { COACH_NAME } from "./brand";
import { forgetConversations } from "./Helper";

export function DeleteData({ onDeleted }: { onDeleted: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");

  async function remove() {
    setBusy(true);
    setProblem("");
    try {
      await deleteEverything();
      forgetConversations();
      dialog.current?.close();
      onDeleted();
    } catch (error) {
      setProblem(`Nothing was deleted. ${(error as Error).message}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button
        onClick={() => {
          setProblem("");
          dialog.current?.showModal();
        }}
      >
        Delete my data
      </button>
      <dialog ref={dialog} aria-labelledby="delete">
        <h2 id="delete">Delete all your data?</h2>
        <p>
          This removes every statement, finding, plan, agent step and {COACH_NAME} message that this app has saved on
          this computer. You can’t undo it.
        </p>
        <p>
          It can’t remove anything already sent to Groq, the AI provider, which may keep logs for up to 30 days. Your
          original statement file isn’t touched.
        </p>
        {problem && (
          <p className="field-problem" role="alert">
            {problem}
          </p>
        )}
        <div className="buttons">
          <button autoFocus disabled={busy} onClick={() => dialog.current?.close()}>
            Keep my data
          </button>
          <button className="danger" disabled={busy} onClick={() => void remove()}>
            {busy ? "Deleting…" : "Delete everything"}
          </button>
        </div>
      </dialog>
    </>
  );
}
