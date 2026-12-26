// Amounts are whole pence everywhere, as in the backend. Only the text on screen is in pounds.

const pounds = new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP" });
const day = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const month = new Intl.DateTimeFormat("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });

export const money = (pence: number) => pounds.format(pence / 100);
export const showDay = (iso: string) => day.format(new Date(iso));
/** Accepts "2027-08" or "2027-08-01". */
export const showMonth = (iso: string) => month.format(new Date(`${iso.slice(0, 7)}-01`));

/** Reads an amount someone typed, such as "£1,200.50". Returns null if it isn't one. */
export function readPounds(text: string): number | null {
  const match = /^£?\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?$/.exec(text.trim());
  if (!match) return null;
  return Number(match[1].replaceAll(",", "")) * 100 + Number((match[2] ?? "").padEnd(2, "0"));
}

/** Months the user can aim for. Like the backend, saving starts after the statement ends and needs one full month. */
export function goalMonths(statementEnd: string, today: Date, count = 36): string[] {
  const number = (iso: string) => Number(iso.slice(0, 4)) * 12 + Number(iso.slice(5, 7)) - 1;
  const start = Math.max(number(statementEnd) + 1, today.getFullYear() * 12 + today.getMonth());
  return Array.from({ length: count }, (_, i) => {
    const n = start + 1 + i;
    return `${Math.floor(n / 12)}-${String((n % 12) + 1).padStart(2, "0")}`;
  });
}
