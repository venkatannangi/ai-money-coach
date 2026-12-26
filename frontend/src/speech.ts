// The browser's own speech features. Nothing here records or stores audio.

type Heard = { results: ArrayLike<ArrayLike<{ transcript: string }>> };
type Recogniser = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: (event: Heard) => void;
  onerror: (event: { error: string }) => void;
  onend: () => void;
  start: () => void;
  stop: () => void;
  abort: () => void;
};

// Not in every browser, and Chrome still uses the older name.
const Recognition: (new () => Recogniser) | undefined =
  typeof window === "undefined" ? undefined : ((window as any).SpeechRecognition ?? (window as any).webkitSpeechRecognition);

export const canListen = Boolean(Recognition);

// Left alone, Chrome ends at the first short pause, which cuts a question in half.
const PAUSE_MS = 2000;

export const NOTHING_HEARD = "I didn’t hear anything. Try again, or type your question.";
const PROBLEMS: Record<string, string> = {
  "not-allowed": "The microphone is blocked. Allow it in your browser’s settings for this page, or type your question.",
  "service-not-allowed": "This browser doesn’t allow speech recognition here. You can type your question.",
  "audio-capture": "No microphone was found. You can type your question.",
  "no-speech": NOTHING_HEARD,
  network: "The browser’s speech service can’t be reached. You can type your question.",
};

/** Listens for one question, until two seconds without a new word. onText gets the words so far; onEnd gets a problem, or "". Returns a stop function. */
export function listen(onText: (text: string) => void, onEnd: (problem: string) => void): () => void {
  const recogniser = new Recognition!();
  let problem = "";
  let pause: ReturnType<typeof setTimeout> | undefined;
  recogniser.continuous = true;
  recogniser.lang = "en-GB";
  recogniser.interimResults = true;
  recogniser.onresult = ({ results }) => {
    onText(Array.from(results, (result) => result[0].transcript).join(""));
    clearTimeout(pause);
    pause = setTimeout(() => recogniser.stop(), PAUSE_MS);
  };
  recogniser.onerror = ({ error }) => {
    if (error !== "aborted") problem = PROBLEMS[error] ?? "Speech recognition stopped. Try again, or type your question.";
  };
  recogniser.onend = () => {
    clearTimeout(pause);
    onEnd(problem);
  };
  recogniser.start();
  return () => recogniser.abort();
}

/** Reads text aloud with a British voice if there is one. */
export function speak(text: string, onEnd: () => void) {
  if (!("speechSynthesis" in window)) return onEnd();
  speechSynthesis.cancel();
  const words = new SpeechSynthesisUtterance(text);
  words.lang = "en-GB";
  words.onend = words.onerror = onEnd;
  speechSynthesis.speak(words);
}

export const stopSpeaking = () => window.speechSynthesis?.cancel();
