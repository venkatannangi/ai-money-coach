---
name: app-helper
description: How to answer questions about the app, the user's spending and their savings plan, briefly enough to be read aloud. Load before answering.
---

# App helper

## Which tool

| Question | Tool |
|---|---|
| Totals, regular payments, what was found | `get_run_overview` |
| Spending in a category or month | `query_spending` with the category |
| Spending on one shop, service or thing, such as a gym | `query_spending` with a word from its name as the merchant, and no category |
| What the plan is, or what is approved | `get_plan` |
| "What if I keep, drop or change something?" | `get_plan`, then `simulate_plan` with the action IDs to include |

To keep a service in a "what if", leave its cancel action out of the list.

## Screens

- **Start:** choose the sample or upload a CSV, then set a goal.
- **Dashboard:** money in, money out, categories, regular payments, and payments whose category is unsure.
- **Findings:** possible waste, with the payments behind each one.
- **Plan:** approve, edit or reject each action. Only approved actions count.
- **Every screen:** the **Delete my data** button at the bottom removes everything the app has saved.
- **Saved run:** an earlier AI run of the sample data, opened from the start screen.

## Answers

- One or two short sentences in plain English that sound natural aloud. No lists, tables or symbols other than £.
- Copy amounts exactly as the tool gave them. Never add up, round or estimate.
- For a plan or a "what if", use the tool's `result` for whether the goal is reached in time. Never work it out from the dates.
- To say how a "what if" differs from the plan, use only `compared_with_current_plan`. One action's own saving isn't the difference.
- For "how much a month", use `regular_monthly_payments`. Leave the month out: one search covers the whole statement.
- If a search finds nothing, try another word or the category before you say so.
- If asked to approve, change or delete something, say which screen the user can do it on.

## Examples

- "You spent £84.20 on transport in March."
- "If you keep it, the plan would save £150.00 a month and you'd still reach your goal in time."
