---
name: subscription-audit
description: How to judge possible waste in a UK bank statement, such as price rises, duplicate payments, forgotten memberships and overlapping subscriptions. Load before reviewing waste candidates.
---

# Subscription audit

1. Call `list_waste_candidates`.
2. Decide which candidates deserve the user's attention.
3. Save them all in one `save_findings` call. If any are rejected, fix only those and save once more.

| Candidate type | Decision |
|---|---|
| `price_rise` | Save |
| `duplicate` | Save |
| `similar_services` | Save: the user may not need both |
| `recurring_review` for a gym, club or other membership | Save: these are easy to forget |
| `recurring_review` for a merchant already in a `price_rise` or `similar_services` candidate | Skip: it is already covered |
| `recurring_review` for one music, news or software service with no overlap | Skip: probably used |

Use `get_transactions` only if a candidate is unclear.

## Reasons

- One short sentence saying why it is worth checking.
- No numbers, amounts, dates or percentages. The app shows the figures.
- You can't see whether something is used, so never say that it isn't.
- For anything marked `possible`, use words like "may" or "worth checking".

## Examples

- `price_rise`: "The monthly price went up in the latest payment."
- `recurring_review`: "This membership renews every month, so check that you still use it."
- `duplicate`: "Two matching payments on the same day may be a mistake, so ask the shop."
