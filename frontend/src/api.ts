export type Status = "imported" | "analysing" | "ready" | "failed";

export type Goal = { name: string; pence: number; date: string };

export type Transaction = {
  id: number;
  date: string;
  description: string;
  merchant: string;
  amount_pence: number;
  category: string | null;
  needs_review: boolean;
};

export type Finding = {
  id: number;
  title: string;
  reason: string;
  certainty: "confirmed" | "possible";
  monthly_pence: number;
  one_off_pence: number;
  old_pence: number | null;
  new_pence: number | null;
  transaction_ids: number[];
};

export type Action = {
  id: number;
  type: "cancel" | "reduce" | "trim_category" | "query_charge";
  title: string;
  reason: string;
  effort: "easy" | "medium" | "hard";
  status: "proposed" | "approved" | "rejected";
  finding_id: number | null;
  monthly_pence: number;
  percent: number | null;
  new_pence: number | null;
  current_pence: number | null;
};

export type Plan = {
  actions: Action[];
  approved_monthly_pence: number;
  approved_one_off_pence: number;
  proposed_monthly_pence: number;
  forecast: {
    needed_per_month_pence: number;
    finish_month: string | null;
    on_track: boolean;
    short_by_per_month_pence: number;
  } | null;
  forecast_problem: string;
};

export type Figure = { label: string; pence: number };
export type InputType = "typed" | "voice";
export type Message = { role: "user" | "helper"; text: string; figures: Figure[]; input_type: InputType };
export type Screen = "Dashboard" | "Findings" | "Plan";

export type ActionChange = { status?: Action["status"]; new_pence?: number; percent?: number };

export type Run = {
  id: string;
  status: Status;
  is_sample: boolean;
  summary: string;
  problem: string;
  /** The date a saved run was recorded, or "" for a live one. */
  recorded_on: string;
  goal: Goal | null;
  overview: {
    from: string;
    to: string;
    months: number;
    money_in_pence: number;
    money_out_pence: number;
    recurring_pence: number;
    by_category: { category: string; pence: number; monthly_pence: number }[];
    by_month: { month: string; in_pence: number; out_pence: number }[];
    needs_review: number;
  };
  recurring: { merchant: string; monthly_pence: number; essential: boolean }[];
  transactions: Transaction[];
  findings: Finding[];
  plan: Plan;
  messages: Message[];
};

/** One step an agent took. The message is written by the backend and ready to show. */
export type AgentEvent = { id: number; agent: string; kind: string; message: string; created_at: string };

/** A problem with a message that is ready to show. */
export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function call<T>(path: string, options?: RequestInit): Promise<T> {
  const offline = new ApiError("The app can't reach its server. Check that the backend is running, then try again.", 0);
  const response = await fetch(`/api/runs${path}`, options).catch(() => {
    throw offline;
  });
  if (response.status === 204) return undefined as T;
  // The backend always answers in JSON; anything else came from the dev server.
  const body = await response.json().catch(() => {
    throw offline;
  });
  if (!response.ok) throw new ApiError(body.detail ?? "Something went wrong. Try again.", response.status);
  return body;
}

const MAX_BYTES = 2 * 1024 * 1024;

export const createSampleRun = () => call<{ id: string }>("?sample=true", { method: "POST" });

export const createSavedRun = () => call<{ id: string }>("?saved=true", { method: "POST" });

export const deleteEverything = () => call<void>("", { method: "DELETE" });

export async function uploadStatement(file: File) {
  // The backend checks this too, but would cut the upload off before the browser could read its message.
  if (file.size > MAX_BYTES)
    throw new ApiError("This file is larger than 2 MB. Export a shorter period and try again.", 422);
  return call<{ id: string }>("", { method: "POST", headers: { "Content-Type": "text/csv" }, body: file });
}

export const getRun = (id: string) => call<Run>(`/${id}`);

export const startAnalysis = (id: string, goal: Goal) =>
  call<{ status: Status }>(`/${id}/analyse`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(goal),
  });

export const changeAction = (runId: string, actionId: number, change: ActionChange) =>
  call<Plan>(`/${runId}/actions/${actionId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(change),
  });

export const askHelper = (runId: string, text: string, screen: Screen, input_type: InputType) =>
  call<{ text: string; figures: Figure[] }>(`/${runId}/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, screen, input_type }),
  });

/**
 * Follows a run's agents from the first step, then calls onEnd. Returns a function that stops following.
 * The browser resumes after a dropped connection; this also starts again if the backend was down for a while.
 */
export function followAgents(id: string, onEvent: (event: AgentEvent) => void, onEnd: () => void, onLost: () => void) {
  let source: EventSource;
  let retry: ReturnType<typeof setTimeout>;
  let last = 0;
  const connect = () => {
    source = new EventSource(`/api/runs/${id}/events`);
    source.onmessage = (message) => {
      const sequence = Number(message.lastEventId);
      if (sequence <= last) return; // a new connection repeats the steps we already have
      last = sequence;
      onEvent({ id: sequence, ...JSON.parse(message.data) });
    };
    source.addEventListener("end", () => {
      source.close();
      onEnd();
    });
    source.onerror = () => {
      if (source.readyState !== EventSource.CLOSED) return; // the browser is already reconnecting
      onLost();
      retry = setTimeout(connect, 3000);
    };
  };
  connect();
  return () => {
    clearTimeout(retry);
    source.close();
  };
}
