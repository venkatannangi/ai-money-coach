import { useEffect, useRef, useState, type FormEvent } from "react";
import { askHelper, type InputType, type Message, type Run, type Screen } from "./api";
import { COACH_NAME, GREETING } from "./brand";
import { money } from "./format";
import { canListen, listen, NOTHING_HEARD, speak, stopSpeaking } from "./speech";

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

type Mode = "chat" | "voice";

function MicIcon() {
  return (
    <svg className="mic-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
      <rect x="9" y="2" width="6" height="12" rx="3" />
      <path d="M5 11a7 7 0 0 0 14 0M12 18v4M8 22h8" />
    </svg>
  );
}

export function Helper({ run }: { run: Run | null }) {
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<Mode>("chat");
  const opener = useRef<HTMLButtonElement>(null);
  const close = () => {
    setOpen(false);
    opener.current?.focus();
  };
  return (
    <>
      <button ref={opener} className="primary helper-button" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? "Close" : `Ask ${COACH_NAME}`}
      </button>
      {open && (
        <aside className="helper" aria-label={COACH_NAME} onKeyDown={(e) => e.key === "Escape" && close()}>
          {run ? <Chat run={run} mode={mode} setMode={setMode} /> : <Welcome />}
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
      <p>Once a statement is open, you can ask me about your spending and your plan, by chat or by voice.</p>
    </div>
  );
}

// Kept outside the panel, so closing and opening it doesn't lose the conversation.
const conversations = new Map<string, Message[]>();
export const forgetConversations = () => conversations.clear();

function Chat({ run, mode, setMode }: { run: Run; mode: Mode; setMode: (mode: Mode) => void }) {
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
  const mic = useRef<HTMLButtonElement>(null);
  const focus = () => (box.current ?? mic.current)?.focus(); // only one of them is on the page
  const end = useRef<HTMLDivElement>(null);
  const here = useRef(true);

  useEffect(() => {
    here.current = true;
    focus();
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
    if (!busy) return focus(); // after the answer, once the microphone button is enabled again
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
    }
  }

  function startListening() {
    stop();
    setNotice(false);
    setProblem("");
    setText("");
    setListening(true);
    let heard = "";
    let stopped = false;
    const abort = listen(
      (words) => {
        heard = words;
        setText(words);
        setInput("voice");
      },
      (failed) => {
        stopListening.current = () => {};
        setListening(false);
        setProblem(failed || (heard || stopped ? "" : NOTHING_HEARD));
        focus();
        // In the voice tab a finished question goes straight to Vidura. A stopped one never does.
        if (mode === "voice" && !failed && !stopped) void ask(heard, "voice");
      },
    );
    stopListening.current = () => {
      stopped = true;
      abort();
    };
  }

  const pressMic = () => (localStorage.getItem(NOTICE_SEEN) ? startListening() : setNotice(true));

  function choose(next: Mode) {
    if (next === mode) return;
    stop();
    setNotice(false);
    setProblem("");
    setMode(next);
  }

  const working = slow ? "Waiting for the free AI service. This can take up to a minute…" : "Looking at your figures…";

  return (
    <>
      <div className="modes" role="group" aria-label="How to ask">
        <button aria-pressed={mode === "chat"} onClick={() => choose("chat")}>
          Chat
        </button>
        <button aria-pressed={mode === "voice"} onClick={() => choose("voice")}>
          <MicIcon /> Voice
        </button>
      </div>
      <div className="messages">
        <h2>{mode === "voice" ? "Talk about your money" : "Ask about your money"}</h2>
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
              <button key={s} onClick={() => void ask(s, mode === "voice" ? "voice" : "typed")}>
                {s}
              </button>
            ))}
          </div>
        )}
        {mode === "chat" && <p role="status">{busy ? working : speaking ? "Reading the answer aloud…" : ""}</p>}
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
      ) : mode === "voice" ? (
        <div className="voice">
          {canListen ? (
            <>
              <button
                ref={mic}
                className={`mic ${listening ? "listening" : ""}`}
                disabled={busy}
                aria-label={listening ? "Stop listening" : speaking ? "Stop the answer" : "Speak your question"}
                onClick={listening || speaking ? stop : pressMic}
              >
                {listening || speaking ? <span className="stop-icon" aria-hidden="true" /> : <MicIcon />}
              </button>
              <p role="status">
                {busy
                  ? working
                  : listening
                    ? "Listening… I’ll answer when you stop talking."
                    : speaking
                      ? "Reading the answer aloud. Press to stop."
                      : "Press the microphone and ask your question."}
              </p>
              {listening && text && <p className="heard">“{text}”</p>}
              {problem && text && !busy && !listening && (
                <button onClick={() => void ask(text, "voice")}>Send “{text}” again</button>
              )}
            </>
          ) : (
            <p>This browser can’t listen to speech. Open Alaka in desktop Chrome to talk, or use Chat.</p>
          )}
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
                onClick={pressMic}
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
