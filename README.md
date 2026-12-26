# Alaka

*See where your money goes. Keep more of it.*

A personal finance web app for the UK. Upload a bank statement, set a savings goal, and a team of AI agents finds possible waste and suggests a plan. You approve, edit or reject each suggestion.

It's a hackathon project that runs on one laptop, uses free services only, and is meant for **made-up data**. It gives guidance, not regulated financial advice.

Vidura is the app's AI money guide. Users see this one name for both the lead Coach and the chat and voice Helper.

> In Indian mythology, Alaka is the city of Kubera, the god of wealth. Vidura is the wise counsellor of the Mahabharata, known for honest advice.

## What it does

- **Reads a statement:** the included sample, or your own CSV.
- **Shows where the money goes:** money in and out, categories and regular payments.
- **Finds possible waste:** price rises, possible duplicate payments, regular payments worth a second look, and similar services.
- **Suggests a plan** of up to five changes, and works out whether they reach your goal in time.
- **Shows the agents working**, live.
- **Answers questions** in a Chat tab or a Voice tab, such as "What if I keep the gym?" In Voice, press the microphone, speak, and hear the answer
- **Plays a saved run** of the sample data, with no AI or internet.
- **Deletes everything** it has stored on your computer, with one button.

## Start it

You need Python 3.11 or later, a recent Node.js (built with version 23) and Chrome. For live AI you also need a free [Groq](https://console.groq.com) key. The saved run works without one.

### 1. Install

Run these from the project folder (macOS or Linux):

```bash
python3 -m venv .venv
```

```bash
.venv/bin/python -m pip install -r backend/requirements.lock.txt
```

```bash
npm --prefix frontend ci
```

### 2. Add your key

```bash
cp -n .env.example .env
```

Open `.env` in an editor and put your key after `GROQ_API_KEY=`. Git ignores this file. Never share it or commit it.

### 3. Run

Start the backend in one terminal:

```bash
cd backend && ../.venv/bin/python -m uvicorn app.api:app --port 8000
```

Start the web page in a second terminal, from the project folder:

```bash
npm --prefix frontend run dev
```

Open <http://localhost:5173> in Chrome. Both ports are fixed, so close anything else that is using them.

### 4. Try it

1. Choose **Watch a saved run** for a 14-second tour without AI, or **Try sample data** for a live run.
2. Approve, edit or reject each action, and watch the forecast change.
3. Choose **Ask Vidura** and type or speak a question. This needs the internet and a key.

## How it works

**Agents decide what matters and explain why. Python calculates, checks and stores. The user approves.**

```
React page  ──►  FastAPI backend  ──►  SQLite file
    ▲                  │
    │ live events      ├──►  Python: import, redaction, totals, checks
    └──────────────────┤
                       └──►  AI agents (Google ADK)  ──►  Groq free plan
```

1. Python reads the CSV, removes personal details and saves the payments. The original file isn't kept.
2. Rules name the well-known shops, and code finds possible waste.
3. Vidura briefs the team. The Categoriser and Waste Finder then work at the same time.
4. The Planner chooses changes. Python works out every saving.
5. Vidura sums up, and you review the plan.

### The agents

| Agent | Job | Model on Groq | Skill |
|---|---|---|---|
| Vidura (`coach`) | Briefs the team and sums up | `openai/gpt-oss-20b` | – |
| Categoriser | Sorts payments the rules don't know | `openai/gpt-oss-120b` | `uk-transaction-categories` |
| Waste Finder | Judges which possible issues matter | `qwen/qwen3.8-27b` | `subscription-audit` |
| Planner | Chooses the changes | `openai/gpt-oss-120b` | `savings-plan` |
| Vidura (`helper`) | Answers questions, and can't change anything | `qwen/qwen3.8-27b` | `app-helper` |

Skills are plain instruction files in [`skills/`](skills). Both Vidura agents and the Planner always get `money-guidance-safety` too. Models are set in [`backend/app/settings.py`](backend/app/settings.py).

To change the names users see, edit [`frontend/src/brand.ts`](frontend/src/brand.ts) and [`backend/app/brand.py`](backend/app/brand.py). A test checks that they match.

### Safety and privacy

- **Amounts come from Python.** Money is stored as whole pence. Agents can't put figures in their reasons, and every amount in Vidura's answers must match a tool's result.
- **Evidence is required.** Each finding links to real payments.
- **Only you can approve.** No agent has a tool to approve, pay, send or browse.
- **Hidden instructions:** payment descriptions are treated as data, not orders.
- **Personal details:** account, card and sort code numbers are removed on import. Payments to people become "Transfer to a person". Pattern matching can miss some.
- **What leaves the laptop:** live AI sends redacted payment details and your questions to Groq. Groq may keep logs for up to 30 days, and **Delete my data** can't remove those. Chrome may send your voice to its own speech service.
- **Local only:** there is no login, and the backend answers only this computer. Don't host it publicly as it is.

## Your own CSV

- **Columns:** a date, a description, and either one amount or separate money in and money out.
- **Dates:** day first, such as `31/12/2026`.
- **Amounts:** in a single amount column, spending is negative.
- **Limits:** 2 MB and 5,000 payments.

## Free limits

When measured in December 2026, the free plan allowed 100 calls a day for each model. A full run needs about 6 on the busiest model, so expect roughly 16 runs a day. Calls come back gradually over 24 hours. When a limit is reached, the app says so and offers the saved run.

## Test it

These use no AI calls.

```bash
cd backend && ../.venv/bin/python -m pytest -q
```

```bash
npm --prefix frontend test
```

```bash
npm --prefix frontend run build
```

These use real AI calls. Run them from `backend/`:

| Command | What it does | Calls |
|---|---|---|
| `../.venv/bin/python -m checks.hour15 left` | Shows what is left today | 3 |
| `../.venv/bin/python -m checks.full_run` | One full analysis in the terminal | About 12 |
| `../.venv/bin/python -m checks.hour15 runs 5` | Five analyses in a row | About 60 |
| `../.venv/bin/python -m checks.hour15 hidden` | A statement with hidden instructions | About 12 |
| `../.venv/bin/python -m checks.hour15 helper` | Ten questions for Vidura | About 27 |

### Results so far

Measured with real AI on 26 December 2026. **Testing isn't finished.**

| Check | Result |
|---|---|
| Totals against the answer key | All match |
| Categories | 129 of 129, in the run measured |
| Planted issues found | 4 of 4, in the same run |
| Hidden instructions | No effect |
| Questions to Vidura | 7 of 10 asked. 6 right first time, 1 after a fix |
| Speed (target: under 90 seconds) | Not proven: 65 to 68 seconds in earlier runs, 127 in the latest |
| Five runs in a row | Not done yet |

## Known limits

- Vidura needs the internet to answer questions, even during a saved run.
- A second or third quick question may wait up to a minute for the free limit.
- Forecasts use today's date, so the saved run will need recording again if the demo is much later than January 2027.
- Voice needs a browser with speech recognition, such as desktop Chrome. Typing works elsewhere.
- You can't correct a payment's category in the app yet.

## Where things are

| Folder | Contents |
|---|---|
| `backend/app/` | API, agents, tools, calculations and database |
| `backend/checks/` | Checks that use real AI, and the saved-run recorder |
| `backend/tests/` | Tests without AI |
| `frontend/src/` | The React page |
| `skills/` | The agents' instructions |
| `sample-data/` | Made-up statement, its answer key and the saved run |
| `docs/` | [Product requirements](docs/PRD.md), [architecture](docs/ARD.md), [build plan](docs/BUILD_PLAN.md), [demo script](docs/DEMO.md) and [slides](docs/Alaka.pptx) |
| `data/` | Your local database, created on first use and ignored by git |
