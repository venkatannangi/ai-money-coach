---
name: savings-plan
description: How to turn findings and spending into a realistic savings plan that protects essentials. Load before proposing actions.
---

# Savings plan

1. Read the options in your first message. They show what every option saves, so you don't need to work anything out.
2. Choose 3 to 5 options whose savings add up to `aim_for_total_per_month`.
3. Call `save_actions` once with all of them. The user can only see saved actions.
4. If the plan falls short, the app raises your trims for you, up to fair limits. If the result still has a `next_step`, follow it and save all the actions once more.

## Choosing

- Start with easy wins: memberships and overlapping services from the findings.
- Then trim the largest flexible categories, such as eating out or shopping, before everyday needs such as groceries.
- The target is a little above what is needed, so the user can reject one small action. Don't go far beyond it.
- Use one option per finding, and never use the same payment twice. For similar services, cancel only one.
- A finding with no options is already covered by another finding.
- A `query` option can recover money once, but saves nothing each month. Include it only if there is room.
- A `reduce` option saves nothing until the user enters a new price, so prefer `cancel` or a trim.
- `percent` is 0 for everything except trim options, where it must be one of the percentages shown.

If the goal can't be reached with fair cuts, propose a realistic plan anyway. The app shows the shortfall.

## Effort

`easy`: done once in a few minutes. `medium`: a small weekly habit. `hard`: a big change to daily life.

## Reasons

One short, kind sentence with no numbers, amounts or percentages. Never say that a service isn't used: you can't know.

- "Check that you still use this membership before the next payment."
- "One fewer takeaway each week is a gentle place to start."
