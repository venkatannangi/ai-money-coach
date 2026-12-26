import type { Finding, Run } from "./api";
import { money, showDay } from "./format";

function amount(finding: Finding): string {
  if (finding.old_pence !== null && finding.new_pence !== null)
    return `${money(finding.old_pence)} → ${money(finding.new_pence)} a month`;
  if (finding.one_off_pence) return `${money(finding.one_off_pence)} possible refund`;
  return `${money(finding.monthly_pence)} a month`;
}

export function Findings({ run }: { run: Run }) {
  return (
    <section className="card" aria-labelledby="findings">
      <h2 id="findings">What the team found</h2>
      {run.findings.length === 0 && <p>Nothing in this statement looks like waste.</p>}
      <ul className="items">
        {run.findings.map((finding) => {
          const evidence = run.transactions.filter((t) => finding.transaction_ids.includes(t.id));
          return (
            <li key={finding.id}>
              <div className="item-top">
                <h3>{finding.title}</h3>
                <strong className="number">{amount(finding)}</strong>
              </div>
              <p>{finding.reason}</p>
              <details>
                <summary>
                  {finding.certainty === "confirmed" ? "Confirmed by" : "Worth checking:"} {evidence.length}{" "}
                  {evidence.length === 1 ? "payment" : "payments"}
                </summary>
                <table>
                  <thead>
                    <tr>
                      <th scope="col">Date</th>
                      <th scope="col">Description</th>
                      <th scope="col" className="number">Amount</th>
                    </tr>
                  </thead>
                  <tbody>
                    {evidence.map((t) => (
                      <tr key={t.id}>
                        <td className="date">{showDay(t.date)}</td>
                        <td className="description">{t.description}</td>
                        <td className="number">{money(t.amount_pence)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </details>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
