# ARD: Alaka

Architecture Requirements Document

| | |
|---|---|
| **Status** | Accepted 25 December 2026; updated the same day to add chat, voice and a zero-cost design (for review) |
| **Date** | 25 December 2026 |
| **Based on** | [PRD.md](PRD.md), accepted 25 December 2026 |
| **Assumptions** | Solo build, laptop demo in Chrome, Groq free plan allowed by the hackathon rules |

## 1. Architecture in brief

A React app talks to a Python backend. The backend stores the data, does all the maths and runs a team of AI agents. The agents are built with Google's Agent Development Kit (ADK), a free, open-source Python framework. They think using open AI models on Groq's free plan, and reach the user's data only by calling our Python tools.

**The main principle:** agents decide what matters and explain why. Code calculates, checks and stores. The user approves.

## 2. What drives the design

| PRD requirement | Architectural response |
|---|---|
| Totals match exactly | Python calculates; money is stored as whole pence |
| Every finding has evidence | The backend rejects findings without valid transaction IDs |
| Only the user approves | Approval is a UI action; agents have no approval tool |
| Show agents and skills working | ADK agent team with a live activity feed |
| Plan in under 90 seconds | Rules handle known merchants; agents receive summaries, not raw files |
| Buildable in 1-2 days | One backend, one database file, no login |
| Reliable demo | Agent events are saved and can be replayed |
| Chat and voice help everywhere | One Helper agent with read-only tools; voice uses the browser's built-in speech features |
| Zero running cost | Free software, free AI plan with no payment card, and built-in limits |

## 3. System overview

```
┌──────────────────────── Laptop ─────────────────────────┐
│  React app                                              │
│  upload · dashboard · agent activity · findings · plan  │
│  chat + voice helper                                    │
│      │ REST                        ▲ live events (SSE)  │
│      ▼                             │                    │
│  FastAPI backend                                        │
│  ┌────────────────────────────────────────────────────┐ │
│  │ ADK agents                                         │ │
│  │ Coach → Categoriser + Waste Finder → Planner       │ │
│  │ Helper (separate, read-only)                       │ │
│  │ each agent loads its own skills                    │ │
│  └───────┬───────────────────────────────┬────────────┘ │
│          ▼                               ▼              │
│  Python tools + money engine       Rate limiter ────────┼──► Groq
│          ▼                                              │    (free plan)
│  SQLite database                                        │
└─────────────────────────────────────────────────────────┘
```

SSE (server-sent events) is a simple way for a server to push live updates to a browser.

## 4. Technology choices

| Layer | Choice | Why |
|---|---|---|
| Frontend | React, TypeScript, Vite | Matches your stack; quick to set up |
| Charts | Plain HTML and CSS | One bar chart needs no chart library; the table shows every figure as text |
| Backend | Python 3.11+, FastAPI, Pydantic | Typed APIs and strict checking of agent output |
| Database | SQLite | One file, nothing to install or host |
| CSV and maths | Python `csv`, `datetime` and integer pence | Exact and easy to test |
| Agents and skills | Google ADK for Python (`google-adk`, 2.x) | Free and open source; supports agent teams, `SKILL.md` skills and event streaming |
| AI models | Open models on Groq's free plan, through ADK's `LiteLlm` connector | No charge, fast, and can be swapped for another provider |
| Voice | Browser Web Speech API | No extra service, key or charge |
| Tests | pytest | Covers the money engine and tool checks |

## 5. Agents

| Agent | Model on Groq | Skills | Python tools |
|---|---|---|---|
| **Coach** (lead) | `openai/gpt-oss-20b` | None to load | None: Python gives it the categories and plan, without amounts |
| **Categoriser** | `openai/gpt-oss-120b` | `uk-transaction-categories` | `save_categories` |
| **Waste Finder** | `qwen/qwen3.8-27b` | `subscription-audit` | `save_findings` |
| **Planner** | `openai/gpt-oss-120b` | `savings-plan` | `save_actions` |
| **Helper** (separate) | `qwen/qwen3.8-27b` | `app-helper` | `get_run_overview`, `query_spending`, `get_plan`, `simulate_plan` |

Groq's free limits apply to each model separately, so the work is spread across three. The largest model goes to the Planner, which has the hardest job, and the Categoriser. The hour 2 test found that `gpt-oss-20b` often sends broken tool calls, so it only writes text.

**Rules for every agent**

- Python always adds the `money-guidance-safety` skill for the Coach, Planner and Helper, so safety doesn't depend on a model choosing to load it.
- Python also adds the Helper's own `app-helper` skill, which saves one AI call per question.
- If the Helper's model has no room left this minute, it uses the Planner's model for that question.
- Python keeps to one cancellation per group of similar services, and raises the Planner's chosen cuts (within the limits) if a plan falls short.
- Python puts each specialist's list (merchants, possible waste or plan options) in its first message. An agent that had to fetch its own list once guessed instead, and the run timed out.
- An agent stops as soon as its work is saved. If it stops without saving, it is reminded once. A specialist that fails is tried once more, unless a free limit caused it.
- It gets only the tools listed above. There is no shell, web, file-writing or approval tool.
- The Coach writes a brief for each specialist based on the user's goal, and the final summary. Python controls the order of the steps, so a run can't loop or skip a check.
- Save tools accept lists, because the `gpt-oss` models can't call several tools at once on Groq.
- Tool results are short summaries, aimed at keeping each model call under about 2,000 tokens.
- A run may make at most 20 model calls.

Model names live in one settings file, so an agent can be moved to another model without changing its code.

## 6. Skills

Each skill is a folder containing a `SKILL.md` file. The agent sees a short description and opens the full instructions when they are relevant.

| Skill | Contents |
|---|---|
| `uk-transaction-categories` | Category list, UK merchant patterns, how to treat transfers and refunds, when to mark as uncertain |
| `subscription-audit` | How to judge a recurring charge, price rise or duplicate; wording for uncertain cases |
| `savings-plan` | Protect essentials, prefer easy wins, propose 3-5 actions, balance effort and impact |
| `money-guidance-safety` | Topics to decline, required wording, when to signpost MoneyHelper or StepChange |
| `app-helper` | What each screen does, example questions, and how to give short answers that work when spoken |

Skills hold judgement and wording. Rules that must never be broken, such as evidence checks, live in Python.

## 7. How a run works

1. **Import.** The backend parses the CSV, redacts it and saves the transactions.
2. **Rules first.** Known UK merchants are categorised by a lookup table. Code also detects candidate recurring charges, price rises and duplicates.
3. **Brief.** The Coach reads the goal and overview, then writes a short brief for each specialist.
4. **Parallel work.** The Categoriser and Waste Finder work at the same time.
5. **Plan.** When both finish, the Planner proposes actions.
6. **Check.** Every saved category, finding and action is validated by Python as it arrives.
7. **Ready.** The Coach writes a short summary and the run becomes ready for review.
8. **Approve.** The user approves, edits or rejects actions. Python recalculates the total and goal forecast without another AI call.

The helper is separate from this flow, so it can answer questions while the analysis runs. See section 12.

**Run states:** `imported → analysing → ready`, or `failed` with a **Try again** button.

**If something goes wrong**

| Problem | Behaviour |
|---|---|
| An agent sends invalid data | The tool returns a clear error; the agent gets one chance to correct it |
| A per-minute limit is reached | The rate limiter waits, and the activity panel shows "Waiting for the free AI service" |
| The daily limit is reached | The app says so and offers the replay |
| Run exceeds 180 seconds or 20 model calls | The run is stopped and marked failed; the dashboard still works |
| Some merchants stay unknown | They appear as "Needs review" |
| AI service is unavailable | The user can open the replay, clearly labelled as a saved run |

## 8. Keeping the numbers honest

1. **Agents never supply a saving.** The Planner picks findings and an action type; `save_actions` calculates the amount.
2. **Evidence comes from Python.** Agents pick a candidate by its ID, and the backend attaches the transactions. An ID from another run is rejected.
3. **No numbers in agent-written reasons.** The backend rejects findings and actions whose text contains a number, currency or percentage. The UI shows calculated figures beside the text.
4. **Run identity comes from the backend.** Tools never accept a run ID from the agent, so it can't ask for another user's data.
5. **Savings aren't counted twice.** Each finding can support only one active action, and `trim_category` ignores transactions already covered by another action.
6. **Helper answers are checked.** Amounts in an answer must match values returned by tools in that turn. If they don't, the backend asks for one correction, then shows the tool figures without the text.

**Supported action types**

| Type | How Python calculates the monthly saving |
|---|---|
| `cancel` | Current monthly cost of the recurring charge |
| `reduce` | Current monthly cost minus the new cost entered by the user; £0 until they enter one |
| `trim_category` | Average monthly category spend × a percentage from 5% to 30% |
| `query_charge` | £0 a month; a possible refund is shown separately as a one-off |

Goal forecast = target amount ÷ approved monthly saving, rounded up to whole months. The app compares that with the goal date and shows whether the plan is on track or how much more is needed each month. If the approved saving is zero, it shows "No forecast yet". Saving starts in the month after the statement ends, or in the current month if the statement is older. "By August" means the money is ready before August starts.

## 9. Data model

| Table | Main fields |
|---|---|
| `runs` | id, status, goal_name, goal_pence, goal_date, is_sample, created_at |
| `transactions` | id, run_id, date, description_redacted, merchant, amount_pence, category, category_source, confidence |
| `findings` | id, run_id, candidate_id, type, title, reason, certainty, monthly_pence, one_off_pence |
| `finding_evidence` | finding_id, transaction_id |
| `actions` | id, run_id, finding_id, type, parameters, reason, effort, monthly_saving_pence, status |
| `run_events` | id, run_id, sequence, agent, kind, message, created_at |
| `chat_messages` | id, run_id, role, text, figures, input_type (`typed` or `voice`), created_at |

- Money in is positive and money out is negative.
- `category_source` is `rule`, `agent` or `user`. A user's choice always wins.
- `actions.status` is `proposed`, `approved` or `rejected`. Agents can only create `proposed`.
- `actions.finding_id` is empty for `trim_category`, which is based on a category instead.

## 10. Backend API

| Method and path | Purpose |
|---|---|
| `POST /api/runs` | Create a run from sample data or an uploaded CSV |
| `POST /api/runs/{id}/analyse` | Save the goal and start the agents |
| `GET /api/runs/{id}/events` | Live agent activity (SSE), resumable after a dropped connection |
| `GET /api/runs/{id}` | Status, dashboard, findings and plan |
| `PATCH /api/runs/{id}/actions/{action_id}` | Approve, edit or reject an action. A new cost turns a cancellation into a reduction |
| `DELETE /api/runs/{id}` | Delete the run, its chat and its agent history |
| `DELETE /api/runs` | **Delete my data**: delete every run |
| `POST /api/runs?saved=true` | Play the saved run, without using AI |
| `POST /api/runs/{id}/messages` | Ask the helper; typed and spoken questions use the same endpoint |
| `PATCH /api/runs/{id}/transactions/{transaction_id}` | Correct a category (P1) |

Send a CSV as the request body, or use `POST /api/runs?sample=true`. One analysis runs at a time. The server only answers local addresses and refuses requests from other websites. If the app closes during a run, that run is marked failed and can be started again.

Python checks every amount in a Helper answer. If payments still have no category, Python adds a warning to the answer.

**Upload limits:** CSV only, 2 MB and 5,000 rows. Accepted columns are date, description and either one amount column or separate money-in and money-out columns. UK dates are read as day/month/year.

## 11. Agent activity panel

ADK reports each step an agent takes, including tool calls and skill loading. The backend turns those events into short messages, saves them in `run_events` and streams them to the browser.

| Agent event | Message shown |
|---|---|
| Coach hands over | "Coach handed out the tasks" |
| Specialist starts | "Waste Finder started" |
| Skill loaded | "Waste Finder loaded the subscription-audit skill" |
| Work list given | "Waste Finder has 7 possible issues to check" |
| Findings saved | "Waste Finder reported 4 findings", with each one named on its card |
| Specialist finishes | "Waste Finder finished" |
| Planner starts | "Planner took over with the team's results" |

**The first thing to prove in the build** is that a free Groq model can reliably load a skill and call our tools through ADK, because the whole demo depends on it.

Private model reasoning is never shown.

## 12. Chat and voice helper

Chat and voice are two ways into the same Helper agent, so they give the same answers and follow the same rules.

1. The user types in the **Chat** tab, or presses the microphone in the **Voice** tab and speaks. Both tabs share one conversation.
2. For voice, the browser turns speech into text and shows it. In the Voice tab it's sent after two seconds without a new word, unless they press **Stop** first. The **Speak** button in Chat lets them check or correct the text before sending.
3. The question goes to the Helper, with the name of the current screen.
4. The Helper calls read-only tools and writes a short answer.
5. The backend checks the figures, then the app shows the answer.
6. If voice was used, the browser reads the answer aloud. A **Stop** button is always visible.

**What it can do:** explain a screen, finding or category; answer spending questions; explore "what if" changes to the plan.

**What it can't do:** approve, edit or delete anything. `simulate_plan` calculates a result without saving it.

**Voice limits**

- Speech recognition isn't supported by every browser. The demo uses desktop Chrome with British English; elsewhere the Voice tab says so, Chat hides its **Speak** button, and typing still works.
- By default, the browser may send audio to its own online speech service. The app says so before first use and never stores audio.
- It works in turns: press, speak, listen. The microphone never turns on again by itself. Live, interruptible conversation would need a paid speech service and is out of scope.

## 13. Cost and free limits

| Part | Cost |
|---|---|
| React, FastAPI, SQLite, pytest, ADK | Free |
| Hosting | Free: it runs on your laptop |
| Voice | Free: built into the browser |
| AI models | Free within Groq's free-plan limits |

Groq's documentation lists these free limits for each of the three models: 10 requests a minute, 100 requests a day, 8,000 tokens a minute and 200,000 tokens a day. The account's own replies confirmed the daily request and per-minute token limits on 25 December 2026. The other two haven't been confirmed.

A fourth limit was found on 26 December 2026: `qwen3.8-27b` may write only 1,000 tokens a minute.

**Measured use per run** (three runs, 26 December 2026)

| Model | Used by | Calls per run | Tokens per run |
|---|---|---|---|
| `gpt-oss-20b` | Coach | 2 | about 1,000 |
| `gpt-oss-120b` | Categoriser, Planner | 6 to 7 | 8,400 to 11,300 |
| `qwen3.8-27b` | Waste Finder | 3 | 4,000 to 4,800 |

That allows roughly 14 runs a day, limited by `gpt-oss-120b`. Helper questions use the `qwen3.8-27b` allowance too, at two or three calls each, and sometimes the `gpt-oss-120b` one.

**Speed:** the three runs took 68 to 69 seconds, within the 90-second target. About 59 seconds of that was waiting for a per-minute limit. Groq reserves the maximum reply size before each call and gives back what isn't used, so the limiter does the same.

After hour 9's changes, a run makes about 9 calls, 5 of them to `gpt-oss-120b`. Runs still take about 68 seconds, because the Planner usually needs a second try and then waits.

**Staying free**

- Stay on the free plan and never add a payment card. At a limit, the app waits or stops; it can't create a bill.
- Use one account. Extra accounts to get round the limits would break the spirit of the free plan.
- Test the Python tools without AI, and build the UI against the saved replay.
- Avoid running the full flow repeatedly on demo day.

## 14. Security and privacy

| Risk | Control |
|---|---|
| Personal data sent to the AI provider | Account numbers, sort codes and card numbers are removed at import; the original CSV is not stored |
| User doesn't realise AI is involved | Before upload, a notice says a third-party AI provider will process the data; the app also states that it gives guidance, not regulated advice |
| Names in person-to-person payments | Recognised payments become "Transfer to a person"; pattern matching can miss some |
| Instructions hidden in a transaction | Agents are told to treat descriptions as data, and have no tools that send, pay, browse or approve |
| API key exposure | Credentials stay in the backend environment, never in React or git |
| Data kept by the AI provider | Agent history is stored only on the laptop, and **Delete my data** removes it; Groq's own handling is described below |
| One user seeing another's run | Run IDs are random; the backend listens only on `localhost` for the demo |

**What to be open about:** Groq's agreement says it doesn't train models on inputs or outputs. By default it doesn't keep request data, but it may hold logs for up to 30 days for reliability or abuse checks, in the United States. The app must therefore not promise that deletion instantly removes every copy.

**Before any public launch:** Groq's agreement allows apps with end users but also says its services are "not for consumer use". Get that clarified first. A fictional-data hackathon demo is a much smaller concern, but it's your account, so read the terms when you sign up.

The demo uses fictional data only. Public hosting would first need login, per-user access control, rate limits, encrypted storage and a UK GDPR assessment.

## 15. Testing

| Test | Pass condition |
|---|---|
| Money engine | Totals, savings and forecasts match hand-checked answers |
| CSV import | Valid formats load; bad dates, columns and sizes give clear errors |
| Tool checks | Fake evidence, currency amounts in text and attempts to approve are all rejected |
| Categorisation | At least 90% correct on the labelled sample data |
| Findings | Every planted issue found, with no more than one false alarm |
| Hidden instruction | A malicious transaction description doesn't change agent behaviour |
| Helper | At least 9 of 10 test questions correct; requests to approve or delete are refused |
| Voice | Five sample questions work in the demo browser; typing works when the microphone is blocked |
| Accessibility | The main flow works by keyboard, and colour is never the only signal |
| Full run | Five consecutive successes; time and cost recorded for each |

The 90-second target is unproven until the full run is measured. If it is too slow, try these in order: improve the merchant rules, lower the effort of one agent at a time, then shorten the Coach's summary.

## 16. Project structure

```
ai-money-coach/
├── docs/                 PRD.md, ARD.md
├── skills/               one folder per skill, each with SKILL.md
├── backend/
│   ├── app/
│   │   ├── api.py        REST and live events
│   │   ├── importer.py   CSV parsing
│   │   ├── redaction.py  removes personal details
│   │   ├── merchants.py  categories and known UK merchants
│   │   ├── money.py      all calculations
│   │   ├── detectors.py  recurring, price-rise and duplicate candidates
│   │   ├── tools.py      Python tools the agents call
│   │   ├── agents.py     the five agents and their models
│   │   ├── runner.py     run order, rate limiter and event translation
│   │   └── db.py         SQLite
│   └── tests/
├── frontend/             React app
├── sample-data/          statement.csv, expected.json, replay.json
└── .env.example          names of required settings, never real keys
```

**Setup needs:** a free Groq account and an API key. The key goes in a local `.env` file as `GROQ_API_KEY`. That file is never committed to git or shared.

## 17. Key decisions

| Decision | Alternatives | Why |
|---|---|---|
| Google ADK | Our own agent loop; LangGraph; Claude Managed Agents | Free, runs locally and supports `SKILL.md` skills; Claude has no free API tier |
| Groq free plan | Gemini free tier; Cerebras; Ollama Cloud; a local model | See the comparison below |
| Five agents with narrow tools | One agent with every tool | Clear roles, tighter access and parallel work; it costs more than one agent |
| Rules before AI for categories | AI for every transaction | Faster, cheaper and more consistent |
| Python controls the order of steps | The Coach decides every step | Fewer model calls and more reliable; the Coach still briefs the specialists |
| Tools run in our backend | Send the CSV to the agents | Agents see less data, and every write is checked |
| Approval outside the agent | Agent asks for approval in chat | The model can't approve its own proposal |
| Separate Helper agent | Follow-up questions to the Coach | Available during analysis, read-only and cheap |
| Browser speech features | A paid speech or live voice service | Free and quick to add; less natural and depends on the browser |
| SQLite | Postgres | Enough for a local, single-user demo |

**Why the other free options were ruled out (checked 25 December 2026)**

| Option | Problem |
|---|---|
| Google Gemini free tier | Google's terms allow only paid services for apps offered to users in the UK |
| Cerebras | Needs a payment card and has no permanent free tier |
| Ollama Cloud | The $0 plan charges for each request |
| Local model on this Mac | Too slow and unreliable in a quick test: one tool call took 52 seconds with Llama 3.1 8B, and it picked the wrong item |

**Main dependency risk:** free limits can change without notice, and free models are less capable than paid ones. The Python tools, data and UI don't depend on the provider, so only the settings file needs to change if we switch. The saved replay protects the demo.

## 18. Open questions

| Question | If the answer differs from the assumption |
|---|---|
| Does the hackathon require another AI provider? | Change the models in section 5 and the limits in section 13; the rest stays |
| Must the app be publicly hosted? | Add access control and hosting; plan extra time |
| Is it a team entry? | Split work into backend and agents, and frontend and demo |

## 19. PRD coverage

| PRD feature | Covered in |
|---|---|
| F1 Sample data, F2 CSV upload | Sections 7, 10, 16 |
| F3 Categorisation | Sections 5, 6, 7 |
| F4 Dashboard | Sections 9, 10 |
| F5 Waste findings | Sections 5, 7, 8 |
| F6 Savings plan, F7 Approval | Sections 5, 8, 10 |
| F8 Agent activity | Section 11 |
| F9 Chat helper, F14 Voice helper | Sections 5, 8, 10, 12 |
| F11 Correct a category (P1) | Section 10 |
| F10 Draft message (P1) | The Helper writes the text in chat for the user to copy; no sending tool exists |
