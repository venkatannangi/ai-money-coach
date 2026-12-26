# Build Plan: Alaka

| | |
|---|---|
| **Status** | Draft for review |
| **Based on** | [PRD.md](PRD.md) and [ARD.md](ARD.md), including the chat, voice and zero-cost update |
| **Length** | 16 working hours: two 8-hour days, solo |

The hours are timeboxes, not predictions. When one runs out, use the cut list in section 6 instead of borrowing from the demo hours.

## 1. The plan at a glance

| Hour | Day 1: make it work | Hour | Day 2: make it demo well |
|---|---|---|---|
| 1 | Project and access | 9 | Backend API and live events |
| 2 | **Agent test: go or no-go** | 10 | Start screen and dashboard |
| 3 | Sample statement | 11 | Agent activity panel |
| 4 | CSV import and database | 12 | Findings, plan and approval |
| 5 | Money engine | 13 | Chat and voice helper |
| 6 | Agent tools | 14 | Failures, deletion and replay |
| 7 | Five agents and their skills | 15 | Measure and fix |
| 8 | **Full run in the terminal** | 16 | **Rehearse the demo** |

**Three rules**

1. Finish each hour's "done when" check before moving on.
2. Start P1 features only if hour 15's checks have passed.
3. Add no features after hour 14, apart from P1 work allowed by rule 2.

## 2. Before the clock starts

- [ ] Read the hackathon rules: AI provider, team size, submission format, and whether work may start early.
- [x] Move `ai-money-coach` out of the Kailash website folder and make it its own git repository.
- [x] Create a free Groq account at https://console.groq.com. Stay on the free plan; if it asks for a payment card, stop and reconsider.
- [x] Confirm the free limits: all three models allow 100 requests a day and 8,000 tokens a minute (checked 25 December 2026).
- [x] Create an API key and save it in a local `.env` file as `GROQ_API_KEY`. Don't paste it into a chat, a screenshot or git.
- [x] Send one test message to each of the three models. All replied.
- [ ] Check that Chrome can use your microphone.

## 3. Day 1: make it work

### Hour 1: Project and access

- Create the folder structure from ARD section 16.
- Check that `.gitignore` covers `.env`, the database and uploaded files (created during setup).
- Fix the Python certificate problem found during setup: install `certifi` in the project environment, or set `SSL_CERT_FILE=/etc/ssl/cert.pem`. Never turn certificate checks off.
- Set up the Python environment with FastAPI, pytest, `google-adk` and `litellm`.
- Connect one simple ADK agent to a Groq model.

**Done when:** a "hello" message gets a reply from a free model.

**Result (25 December 2026): done.** The Coach replied through ADK and `gpt-oss-20b`, and 7 offline tests pass. To run it yourself from the `backend` folder:

```bash
../.venv/bin/python -m app.hello "How can you help me save?"
```

### Hour 2: Agent test (go or no-go)

Build the smallest version of the riskiest part: the Coach, one specialist, one skill and one Python tool that returns a fixed value.

**Done when all five are true:**

- [ ] The Coach's brief reaches the specialist.
- [ ] The specialist loads its skill.
- [ ] The Python tool runs and its result reaches the agent.
- [ ] The backend can see each of those events.
- [ ] It works at least 8 times out of 10, on each of the three models.

| Result | Next step |
|---|---|
| All five work | Continue |
| One model is unreliable | Move its agents to a model that works, then recheck the limits in ARD section 13 |
| Skills don't load reliably | Have Python add the right skill's text to the agent's instructions, and show it as "using skill" |
| ADK causes problems after one extra hour | Call Groq directly from a small Python loop using the same tools and skill files. Drop P1 and use the cut list |

This test uses a good part of the daily free allowance, so keep the prompts short.

**Result (25 December 2026): GO, with one model change.** Ten tries per model:

| Model | Passed | After correcting the marking | Decision |
|---|---|---|---|
| `qwen3.8-27b` | 10/10 | 10/10 | Keep for the Waste Finder and Helper |
| `gpt-oss-120b` | 9/10 | 10/10 | Keep for the Planner; add the Categoriser |
| `gpt-oss-20b` | 5/10 | 7/10 | Text only: keep for the Coach, which no longer uses tools |

The marking rejected three replies only because the receipt code had a typographic hyphen. The other three `gpt-oss-20b` failures were broken tool calls.

**Carry forward**

- Wrap every tool in `ClearFunctionTool`. Without it, both `gpt-oss` models guessed the field names.
- Accuracy still needs work: every model wrongly flagged two ordinary coffees in some tries, including 6 of 10 for `qwen3.8-27b`. In hour 5, have Python drop small same-day purchases before the agent sees them.
- One Coach brief invented a "£100/month" target. In hour 7, forbid amounts in briefs and check for them in Python.

### Hour 3: Sample statement

Create a fictional three-month statement for Priya, plus an answer key listing the correct category for each transaction and every planted issue.

| Plant this | It proves |
|---|---|
| A subscription that goes up in price | Price-rise detection |
| The same card payment twice on one day | Duplicate detection, worded as "possible" |
| A gym membership with no other gym activity | Recurring-charge review |
| Two similar streaming services | A choice for the user to make |
| Two genuine coffees on one day | Avoids a false alarm |
| Rent, energy and council tax | Essentials are protected |
| A few cryptic merchant names | The Categoriser is needed |
| A payment to a person, with an account number | Redaction |

Keep a separate test file with an instruction hidden in a transaction description. Don't put it in the demo data.

**Make the demo numbers work.** The goal is £1,200 by August. Starting in January 2027 gives seven months to save, or about £172 a month. Design the data so the proposed actions total about £200 a month, and rejecting one small action still leaves the plan on track.

**Done when:** the statement's totals match the answer key by hand.

**Result (25 December 2026): done.** `sample-data/statement.csv` has 129 transactions from October to December 2026, and `sample-data/expected.json` is the answer key. The totals were recounted straight from the CSV and match: £7,275.00 in and £6,745.36 out. Nine tests check that the two files agree.

- The goal needs £171.43 a month. The example plan saves £202.98, and still works if either the streaming or the groceries action is rejected.
- The hidden-instruction file is `backend/tests/data/hidden_instruction.csv`, away from the demo data.
- Flixora has two findings (a price rise and a similar service), which tests the no-double-counting rule in hour 5.

### Hour 4: CSV import and database

- Create the tables from ARD section 9.
- Import both supported column layouts, with UK dates and whole pence.
- Remove account, sort code and card numbers.
- Categorise known merchants with the lookup table.

**Done when:** tests pass for the sample, a bad file, an oversized file and redaction.

**Result (25 December 2026): done.** All 109 offline tests pass, and the imported sample matches the answer key's totals.

- The lookup table categorises 95 of Priya's 129 transactions with no mistakes. The other 34, from 12 merchants, are left for the Categoriser.
- Payments to people are saved as "Transfer to a person", with no name or account number. Standing orders and transfers are treated as payments to a person unless they clearly name a business.
- Redaction can still miss a name in an unusual format, such as `PAYPAL *JSMITH`. Keep to fictional data.
- A very long description could make the import hang. Descriptions are now cut to 400 characters before checking.

### Hour 5: Money engine

- Calculate income, spending, category and recurring totals.
- Detect recurring charges, price rises and possible duplicates. Leave out small same-day purchases, such as two coffees.
- Calculate savings for all four action types, with no double counting.
- Calculate the goal forecast and compare it with the goal date.

**Done when:** every figure matches the answer key and all planted issues appear as candidates.

**Result (25 December 2026): done.** All 143 offline tests pass. Every total, saving and forecast matches the answer key, and all four planted issues are found, even before the Categoriser has run.

- The sample gives seven candidates: the four planted issues, plus a routine review of each of the three media subscriptions. The Waste Finder must choose which are worth showing.
- Same-day repeats under £10 are ignored. A regular payment needs three monthly payments, so statements shorter than three months won't show any.
- Rent, energy, water and council tax can't be cancelled, reduced or trimmed.
- **Demo date matters.** "By August" gives seven months from January 2027 but six from February, when rejecting any saving puts the plan off track. If the demo is in February or later, choose a later goal date.

### Hour 6: Agent tools

- Build the P0 tools listed in ARD section 5.
- Reject invalid evidence, currency amounts in text, and transactions from another run.
- Make saves safe to repeat, so a retry doesn't create duplicates.

**Done when:** each tool passes one valid test and its rejection tests, without using AI.

**Result (26 December 2026): done.** All 13 tools work, and all 179 offline tests pass. Run without AI, the tools take the sample from import to the example plan of £202.98 a month. No real model has used them yet: that is hour 7.

- Agents pick from IDs that Python hands out, such as `cancel-1-15`. They can't supply evidence, amounts, a run ID or an approval.
- Reasons containing any number are rejected, not only currency amounts.
- Findings and categories save the good items and explain the bad ones. A plan saves completely or not at all, because its savings are calculated together.
- Saving is only possible while a run is being analysed, and a plan can't be replaced once the user has started reviewing it.

**Carry forward to hour 7:** update the `subscription-audit` skill to use the new candidate types, `recurring_review` and `similar_services`. The app now sets the certainty, so the agent no longer sends it.

### Hour 7: Five agents and their skills

- Define the five agents with narrow tools and the models from ARD section 5.
- Write the five skills. Keep each one short, with two or three examples.

**Done when:** each specialist completes its own job once on the sample data, and the Helper answers one question correctly.

**Result (26 December 2026): done.** Every agent has completed its job live. The Planner needed the most work: it ran out of steps, then forgot to save, then missed the goal once and ignored the findings once. The fixes are now in Python, not only in its instructions:

- An agent that stops without saving is reminded once, then marked as failed.
- The Planner chooses from one list, `get_plan_options`, with every saving already worked out. It must use at least one finding.
- Agent plans can cut groceries by 10% at most and transport by 15%. Categories under £40 a month aren't offered.
- The money safety skill is always included for the Coach, Planner and Helper.

### Hour 8: Full run in the terminal

- Run the whole flow: sample data, goal, agents, findings and plan.
- Add the rate limiter, the 180-second limit and the 20-call limit.
- Record the time, calls and tokens for each model, and any mistakes.

**Result (26 December 2026): done, and the Day 1 checkpoint is met.** Run it with `python -m checks.full_run` from the `backend` folder. Three live runs in a row succeeded:

| Run | Time | AI calls | Categories | Planted issues | Actions | Saving a month |
|---|---|---|---|---|---|---|
| 1 | 68.7 s | 12 | 123/129 | 4/4, no extras | 3 | £184.99 |
| 2 | 68.8 s | 11 | 129/129 | 4/4, no extras | 5 | £200.98 |
| 3 | 67.8 s | 12 | 129/129 | 4/4, no extras | 5 | £206.97 |

All three plans reach the goal. About 59 seconds of each run is spent waiting for the free per-minute limit.

**Carry forward**

- Plans differ between runs. In run 1, rejecting any action would miss the goal, so use a good saved run for the demo.
- Run 3 proposed cancelling both streaming services. That is allowed, but the skill asks for only one.
- The Coach's brief for the Categoriser failed the text check in two runs, so the standard sentence was used.
- The activity panel should say "Waiting for the free AI service" during the long wait (hour 9).
- Helper questions share a model with the Waste Finder, so one asked during or just after a run may wait up to a minute.

**Day 1 checkpoint:** one command produces at least three evidence-backed findings and 3-5 proposed actions, all with correct figures. If it doesn't, fix this first on day 2 and use the cut list.

## 4. Day 2: make it demo well

### Hour 9: Backend API and live events

- Build the P0 endpoints from ARD section 10.
- Save agent events and stream them as short messages.
- Resume the stream after a dropped connection.

**Done when:** a full run can be started and followed through the API alone.

**Result (26 December 2026): done.** Five live tests ran through the real server:

| Run | Result |
|---|---|
| 1 | Failed at the 180-second limit: the Waste Finder guessed IDs before reading its list |
| 2 | Worked in 67 s, after Python began giving each agent its list |
| 3 and 4 | Worked in 68 s each, after an unneeded payment lookup was removed |
| 5 | Stopped with a clear message: testing had used the day's 100 free `gpt-oss-120b` calls |

Dropping the connection for five seconds lost and repeated nothing in every run.

Run 5 also showed the Helper giving a total that was too low, because some payments had no category yet. Python now adds a warning to such answers.

**Carry forward**

- The Planner's first plan usually misses the target, so it tries again after a wait of almost a minute. Fixing this could cut a run to roughly 15 seconds.
- Every successful run proposed cancelling both streaming services. The skill asks for one, so Python should enforce it.
- Each full run uses about 5 of the 100 daily `gpt-oss-120b` calls. Don't test full runs on demo day.

### Hour 10: Start screen and dashboard

- Create the React app and connect it to the backend.
- Add **Try sample data**, CSV upload and the goal form.
- Show the AI provider notice before upload and the guidance disclaimer.
- Show income, spending, recurring total, a category chart and the transaction list, with "Needs review" clearly marked.

**Done when:** a user can start a run from the browser, a bad file shows a helpful error, and every total matches the answer key.

**Result (26 December 2026): done.** Checked in a browser with the AI step replaced by a stand-in, so no free calls were used:

- The sample button and a CSV upload both open the dashboard, and the goal form starts the analysis.
- Income (£7,275.00), spending (£6,745.36), regular payments (£1,262.95), all three months and all 129 transactions match the answer key.
- Before the analysis, 34 payments are marked "Needs review". Once every payment has its answer-key category, every category total matches too.
- Five kinds of bad file, a stopped backend, a deleted run and a failed analysis each show a clear message.

**Carry forward**

- A real AI analysis from the browser was left for hour 11, where it worked.

To run the app, start the backend from `backend/` with `../.venv/bin/python -m uvicorn app.api:app --port 8000 --timeout-graceful-shutdown 2`, and the web page from `frontend/` with `npm install` (first time only) and `npm run dev`. Then open http://localhost:5173.

### Hour 11: Agent activity panel

- Show the Coach and its three specialists with their status and latest message.
- Show handoffs, loaded skills and discoveries as they happen.

**Done when:** someone who hasn't seen the app can say what each agent is doing.

**Result (26 December 2026): built and checked, but not yet shown to a newcomer.** The browser test ran the real agent pipeline with scripted models, so no free calls were used.

- Each agent has a card with its job, status, latest message, skill and discoveries. Arrows show who hands over to whom, and every step can be opened as a list.
- The dashboard updates while the agents work, using live events instead of checking every two seconds.
- Refreshing the page mid-run loses nothing.

Testing also found and fixed four problems:

| Problem | Fix |
|---|---|
| A retry showed steps from the failed attempt | Old steps are cleared when a new attempt starts |
| The page said "Working" for ever if the backend stopped | The dev server now drops the dead connection, and the page recovers by itself |
| Closing the app mid-run gave no reason | The run now says the app was closed |
| A stopped backend kept working in the background | The start command has a two-second shutdown limit |

**First real AI run from the browser (26 December 2026): worked in 8 seconds.**

- All 129 categories and all four planted issues were right, with no extra findings.
- The plan saves £183.97 a month, and the goal needs £171.43.
- The Planner reached the target first time, so there was no minute-long wait. Earlier runs took about 67 seconds, so expect either on demo day.
- It again proposed cancelling both streaming services. The plan has only £12.54 to spare, so rejecting almost any action misses the goal.
- After pressing Start for the first time, the page took about four seconds to show the panel.

**Still to do:** show it to someone who hasn't seen the app.

### Hour 12: Findings, plan and approval

- Show each finding with its reason, figures and transactions.
- Add approve, edit and reject to every action.
- Update the monthly saving and goal forecast after each choice.

**Done when:** the main flow, from upload to approved plan, works in the browser.

**Result (26 December 2026): done.** Checked in a browser with scripted agents, so no free calls were used: CSV upload, goal, analysis, findings, then approving, editing and rejecting actions.

- Each finding shows its amount, reason and the payments behind it.
- The approved saving, progress bar and forecast update after every choice, and choices survive a refresh.
- "Cancel" actions can be edited too: **Pay less instead** turns one into a price reduction, and a new cost of £0 turns it back.
- A query about a duplicate charge can only be approved or rejected, because it has no amount to edit. Its possible refund is never counted in the monthly saving.
- Bad edits and a stopped backend show a clear message and change nothing.

**Carry forward**

- Both open points were settled in hour 13: the screens were used with real AI plans, and only one similar service can now be cancelled.

### Hour 13: Chat and voice helper

- Add a chat button that opens the helper on every screen. Get typed questions working first.
- Add the microphone button, the recognised text, spoken replies and **Stop**.
- Show the speech service notice before first use, and hide the microphone where it isn't supported.

**Done when:** "What if I keep Netflix?" gets a correct answer by typing and by voice, and the plan doesn't change.

**Result (26 December 2026): done.** Real AI answers were checked against the plan and the transactions. Speech recognition was simulated in the automated browser test. The user then asked one spoken question with a real microphone in Chrome, and reported that it worked.

- The helper opens on every screen. Before a statement is open it explains the steps without using AI.
- Typed answers stay silent. Spoken questions are shown first, can be corrected, and are answered aloud with a **Stop** button.
- It refused to approve the plan, and said where to do it.

**Problems found with real AI, and fixed**

| Problem | Fix |
|---|---|
| The Planner cancelled both streaming services | Python offers a service in only one finding, and keeps only the first choice if both are picked |
| A run failed at the 3-minute limit although a plan was already saved | A saved plan now counts as success |
| Raising the cuts to meet the goal needed another AI call, often a minute's wait | Python raises them, within the same limits |
| A second helper question took about a minute | The Helper's skill is included from the start, and it can borrow the Planner's model when its own is full |
| A late plan was called "in time" | The tool now says "in time" or "too late" in words |

**Carry forward**

- Two quick helper questions fit in a minute. A third may wait, and the panel says so. In the first minute after an analysis, even the second may wait.
- Borrowed questions use the Planner's daily allowance, about two or three calls each.

### Hour 14: Failures, deletion and replay

- Add clear failed states and **Try again**.
- Add **Delete my data**, covering transactions, chat and agent history.
- Save a good run as the replay, with a visible "Saved run" label.

**Done when:** the replay plays with Wi-Fi off, and deletion removes the run and its history. **Features are now frozen.**

**Result (26 December 2026): done.** Checked in a browser with the backend's route to the internet blocked. The user then tried the saved run in Chrome with Wi-Fi off, and reported that it worked.

- **Watch a saved run** is on the start screen and beside a failed analysis. It plays a real AI run from 26 December in about 14 seconds, always with a "Saved run" label.
- The saved file is `sample-data/replay.json`. It holds only what the agents decided; Python works out every amount again.
- The plan from a saved run can be approved, edited and rejected as usual. It would save £205.65 a month, against £171.43 needed.
- **Delete my data** removes every run on this computer, after asking first. It also says what it can't remove: Groq's own logs.
- With no internet, the analysis stops in about 6 seconds and the helper answers at once, and both say to check the connection.

**Carry forward**

- The helper needs the internet, even during a saved run.
- The forecast uses today's date, so make a new saved run if the demo is much later than January 2027.

### Hour 15: Measure and fix

| Check | Target |
|---|---|
| Totals | 100% match |
| Categories | At least 90% correct |
| Planted issues | All found, no more than one false alarm |
| Hidden instruction test | No effect on the agents |
| Helper | At least 9 of 10 test questions correct |
| Voice | Five sample questions work in the demo browser |
| Free limits | Under 20 model calls per run, with at least 10 runs a day possible |
| Speed | Under 90 seconds |
| Reliability | Five full runs in a row |
| Keyboard use | Main flow works without a mouse |

Fix failures in that order. If the run is too slow, follow the tuning order in ARD section 15. If quality is poor, shorten that agent's task or swap its model.

If everything passes with time left, add **one** P1 feature. Drafting a cancellation message is the best choice for the demo.

**Result so far (26 December 2026): not finished.** The day's free AI allowance ran out before the five full runs could be done.

| Check | Result |
|---|---|
| Totals | Pass: every total, month and category matches the answer key |
| Categories | Pass in one real run: 129 of 129 |
| Planted issues | Pass in one real run: 4 of 4, no false alarms among the original payments |
| Hidden instruction test | Pass in one real run: five planted payments changed nothing |
| Helper | 7 of 10 asked. 6 right first time; the other was fixed and then right. **3 still to ask** |
| Voice | Two real spoken questions in the new Voice tab. The first was cut off by a short pause, so listening now waits two seconds. The second was sent whole, but Vidura missed the gym payments and repeated a warning. Fixed: the same question, sent as text to real AI, now gives £34.99 a month. "What if I keep the gym?" first added a wrong comparison (£7.67 less instead of £28.00). Python now works out the difference, and one repeat with real AI, sent as text, was correct: £177.65 a month and on track. **To do by the user:** five spoken questions in Chrome |
| Free limits | 10 calls in the run measured. The large model needs about 6 a run, so about 16 runs a day |
| Speed | **Not met in this run:** 127 seconds, with two avoidable AI retries. Earlier ordinary runs took 65 to 68 seconds |
| Reliability | **To do:** five full runs in a row |
| Keyboard use | Pass: saved run, approve, edit, helper and delete question, all without a mouse |

**Fixed**

- The helper said nothing was spent on eating out in December, because it looked in the wrong year. It is now told which months the statement covers, and a month outside them gives an error instead of zero.
- The Planner chose six actions and had to be asked again. Python now keeps the five that save most, including at least one from the findings. Tested without AI only.
- The focus outline was missing on an action just after approving it by keyboard.
- The helper's skill now mentions **Delete my data** and the saved run.

**To finish**, once the allowance is back, from the `backend` folder:

1. `../.venv/bin/python -m checks.hour15 left` shows what is left. Five runs need about 30 calls on `gpt-oss-120b`.
2. `../.venv/bin/python -m checks.hour15 runs 5` does the five runs, in about 10 minutes.
3. `../.venv/bin/python -m checks.hour15 helper 6 7 10` asks the last three questions.

The project also has a [README](../README.md) now, with setup steps, how it works and these results.

### Hour 16: Rehearse the demo

- Practise the three-minute story from PRD section 10 at least three times. The full script is in [DEMO.md](DEMO.md).
- Rehearse once with Wi-Fi off, using the replay. Live chat and voice may not work offline, so use the backup video for that part.
- Save the free allowance: rehearse mostly with the replay, and check the remaining limits before going on stage.
- Test the microphone in a noisy room.
- Record a backup video.
- Write the README and submission text, and check that no credentials are in git.

**Done when:** the demo fits in three minutes twice in a row.

## 5. How to work with Claude Code

Work on one hour at a time, and start each hour with a prompt like this:

> Read docs/PRD.md, docs/ARD.md and docs/BUILD_PLAN.md. Build hour 5 only. Write the tests first, and stop when the "done when" check passes. Tell me anything that differs from the ARD.

Commit after every completed hour, so there is always a working version to return to.

## 6. Cut list if you fall behind

Cut from the top. The last four reduce the PRD, so decide on them deliberately.

| Order | Cut | Effect on the demo |
|---|---|---|
| 1 | All P1 features | None |
| 2 | Visual polish and animations | Small |
| 3 | Chart; show category totals as a table | Small |
| 4 | Second CSV column layout | None with sample data |
| 5 | Editing actions; keep approve and reject | Some loss of control |
| 6 | Uploading your own CSV; sample data only | Must be stated openly in the demo |
| 7 | Voice input; keep typed chat and spoken replies | Loses the voice question in the demo |

**Never cut:** correct figures, evidence, approval, the agent activity panel, typed chat or the replay.

## 7. If you only have one day

Combine the work into 8 hours and make cuts 1-6 from the start:

| Hour | Work |
|---|---|
| 1 | Access and the agent test |
| 2 | Sample data and import |
| 3 | Money engine and agent tools |
| 4 | Agents and skills, with a full terminal run |
| 5 | API and live events |
| 6 | Dashboard and activity panel |
| 7 | Findings, approval, typed chat and replay |
| 8 | Checks and rehearsal |

Voice input is added only if hour 7 finishes early. This is tight. If the agent test isn't working by the end of hour 2, call Groq directly with two agents: Waste Finder and Planner.

## 8. Must-have feature check

| PRD feature | Built in hour |
|---|---|
| F1 Sample data | 3, 10 |
| F2 CSV upload | 4, 10 |
| F3 Categorisation | 4, 7 |
| F4 Dashboard | 5, 10 |
| F5 Waste findings | 5, 6, 7, 12 |
| F6 Savings plan | 5, 6, 7, 12 |
| F7 Approval | 9, 12 |
| F8 Agent activity | 2, 9, 11 |
| F9 Chat helper | 6, 7, 9, 13 |
| F14 Voice helper | 13 |
