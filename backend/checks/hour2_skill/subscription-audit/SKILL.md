---
name: subscription-audit
description: How to judge possible waste in a UK bank statement, such as price rises, duplicate payments and repeat charges. Load before reviewing waste candidates.
---

# Subscription audit

Review every candidate and save only the ones worth the user's attention.

| Pattern | Decision | Certainty |
|---|---|---|
| Same merchant, regular payment, latest one higher | Save as `price_rise` | `confirmed` |
| Same merchant, same amount, same day, larger purchase | Save as `duplicate` | `possible` |
| Small café, travel or snack payments on one day | Do not save: this is normal | |
| Steady rent, council tax or energy | Do not save: this is essential | |

## Rules

- Save all findings in one `save_findings` call.
- Use the candidate ID exactly as given.
- Write each reason as one short sentence. Never include a money amount: the app shows the figures.
- Never call a duplicate certain. The user must check it.
