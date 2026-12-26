import { useEffect, useRef, useState, type FormEvent } from "react";
import { askHelper, type InputType, type Message, type Run, type Screen } from "./api";
import { COACH_NAME, GREETING } from "./brand";
import { money } from "./format";
import { canListen, listen, speak, stopSpeaking } from "./speech";

const NOTICE_SEEN = "voice-notice-seen";

/** The section in the middle of the window, so "this" in a question makes sense. */
function currentScreen(): Screen {
  const middle = innerHeight / 2;
  for (const [id, screen] of [["findings", "Findings"], ["plan", "Plan"]] as const) {
    const box = document.getElementById(id)?.closest("section")?.getBoundingClientRect();
    if (box && box.top <= middle && box.bottom >= middle) return screen;
  }
  return "Dashboard";
}

function suggestions(run: Run): string[] {
  const cancel = run.plan.actions.find((a) => a.type === "cancel" && a.status !== "rejected");
  return [
    "How much did I spend on groceries?",
    ...(cancel ? [`What if I keep ${cancel.title.replace("Cancel ", "")}?`] : []),
    "What can you help with?",
  ];
}

export function Helper({ run }: { run: Run | null }) {
  const [open, setOpen] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  const close = () => {
    setOpen(false);
    opener.current?.focus();
  };
  return (
    <>
      <button ref={opener} className="primary helper-button" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? "Close chat" : `Ask ${COACH_NAME}`}
      </button>
      {open && (
        <aside className="helper" aria-label={COACH_NAME} onKeyDown={(e) => e.key === "Escape" && close()}>
          {run ? <Chat run={run} /> : <Welcome />}
        </aside>
      )}
    </>
  );
}

function Welcome() {
  return (
    <div className="messages">
      <p className="message reply">{GREETING}</p>
      <h2>How this works</h2>
      <p>Choose <strong>Try sample data</strong> to look around with made-up payments, or <strong>Choose a CSV file</strong> to use your own statement.</p>
      <p>Next, set a savings goal and start the AI analysis. You’ll see possible waste and a plan, and you approve each action yourself.</p>
      <p>Once a statement is open, you can ask me about your spending and your plan.</p>
    </div>
  );
}

// Kept outside the panel, so closing and opening it doesn't lose the conversation.
const conversations = new Map<string, Message[]>();
export const forgetConversations = () => conversations.clear();

function Chat({ run }: { run: Run }) {
  const [messages, setMessages] = useState<Message[]>(() => conversations.get(run.id) ?? run.messages);
  const [text, setText] = useState("");
  const [input, setInput] = useState<InputType>("typed");
  const [asked, setAsked] = useState(""); // the question being answered
  const busy = asked !== "";
  const [problem, setProblem] = useState("");
  const [notice, setNotice] = useState(false);
  const [listening, setListening] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [slow, setSlow] = useState(false);
  const stopListening = useRef(() => {});
  const box = useRef<HTMLInputElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const here = useRef(true);

  useEffect(() => {
    here.current = true;
    box.current?.focus();
    return () => {
      here.current = false;
      stopListening.current();
      stopSpeaking();
    };
  }, []);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" }); // newer browsers return a promise, so don't return it to React
  }, [messages, busy, problem]);

  useEffect(() => {
    setSlow(false);
    if (!busy) return;
    const timer = setTimeout(() => setSlow(true), 6000);
    return () => clearTimeout(timer);
  }, [busy]);

  function add(message: Message) {
    const next = [...(conversations.get(run.id) ?? run.messages), message];
    conversations.set(run.id, next);
    if (here.current) setMessages(next);
  }

  function stop() {
    stopListening.current();
    stopSpeaking();
    setSpeaking(false);
  }

  async function ask(question: string, type: InputType) {
    question = question.trim();
    if (!question || busy) return;
    stop();
    setProblem("");
    setAsked(question);
    setText("");
    try {
      const answer = await askHelper(run.id, question, currentScreen(), type);
      add({ role: "user", text: question, figures: [], input_type: type });
      add({ role: "helper", ...answer, input_type: type });
      setInput("typed");
      if (type === "voice" && here.current) {
        setSpeaking(true);
        speak(answer.text, () => setSpeaking(false));
      }
    } catch (error) {
      setText(question); // so it can be sent again
      setProblem((error as Error).message);
    } finally {
      setAsked("");
      box.current?.focus();
    }
  }

  function startListening() {
    stop();
    setNotice(false);
    setProblem("");
    setText("");
    setListening(true);
    stopListening.current = listen(
      (words) => {
        setText(words);
        setInput("voice");
      },
      (failed) => {
        stopListening.current = () => {};
        setListening(false);
        setProblem(failed);
        box.current?.focus();
      },
    );
  }

  return (
    <>
      <div className="messages">
        <h2>Ask about your money</h2>
        <p className="quiet">
          Questions go to Groq, a third-party AI provider. I can explain and explore, but only you can change your plan.
        </p>
        <p className="message reply">{GREETING}</p>
        {messages.map((m, i) => (
          <div key={i} className={`message ${m.role === "user" ? "user" : "reply"}`}>
            <span className="hidden">{m.role === "user" ? "You: " : `${COACH_NAME}: `}</span>
            {m.text}
            {m.figures.length > 0 && (
              <details>
                <summary>Figures used</summary>
                <ul>
                  {m.figures.map((f) => (
                    <li key={f.label + f.pence}>
                      {f.label}: {money(f.pence)}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </div>
        ))}
        {busy && <div className="message user">{asked}</div>}
        {messages.length === 0 && !busy && (
          <div className="suggestions">
            {suggestions(run).map((s) => (
              <button key={s} onClick={() => void ask(s, "typed")}>
                {s}
              </button>
            ))}
          </div>
        )}
        <p role="status">{busy ? (slow ? "Waiting for the free AI service. This can take up to a minute…" : "Looking at your figures…") : speaking ? "Reading the answer aloud…" : ""}</p>
        {problem && (
          <p className="field-problem" role="alert">
            {problem}
          </p>
        )}
        <div ref={end} />
      </div>
      {notice ? (
        <div className="voice-notice">
          <p>
            <strong>Before you speak:</strong> your browser may send your voice to its own online speech service to turn it
            into text. This app never records or stores audio.
          </p>
          <div className="buttons">
            <button
              className="primary"
              onClick={() => {
                localStorage.setItem(NOTICE_SEEN, "yes");
                startListening();
              }}
            >
              Use the microphone
            </button>
            <button onClick={() => setNotice(false)}>Not now</button>
          </div>
        </div>
      ) : (
        <form
          className="ask"
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            void ask(text, input);
          }}
        >
          <input
            ref={box}
            value={text}
            maxLength={500}
            aria-label="Your question"
            placeholder={listening ? "Listening…" : "Type a question"}
            onChange={(e) => {
              setText(e.target.value);
              if (!e.target.value) setInput("typed");
            }}
          />
          {listening || speaking ? (
            <button type="button" onClick={stop}>
              Stop
            </button>
          ) : (
            canListen && (
              <button
                type="button"
                disabled={busy}
                onClick={() => (localStorage.getItem(NOTICE_SEEN) ? startListening() : setNotice(true))}
              >
                Speak
              </button>
            )
          )}
          <button className="primary" disabled={busy || listening || !text.trim()}>
            Ask
          </button>
        </form>
      )}
    </>
  );
}
