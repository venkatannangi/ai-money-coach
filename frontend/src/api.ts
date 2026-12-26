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

export type Run = {
  id: string;
  status: Status;
  is_sample: boolean;
  summary: string;
  problem: string;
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
  findings: unknown[];
  plan: { actions: unknown[] };
};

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
