# PRD: Alaka

*See where your money goes. Keep more of it.*

| | |
|---|---|
| **Status** | Accepted 25 December 2026; updated the same day to add chat, voice and a zero-cost requirement (for review) |
| **Date** | 25 December 2026 |
| **Name** | The app is Alaka. Its AI guide is Vidura: one name for the lead Coach and the chat and voice Helper |
| **Build window** | 1-2 day hackathon |
| **Platform** | Web app: React frontend, Python backend |
| **First market** | United Kingdom (GBP) |

## 1. Summary

Alaka turns a bank statement into a savings plan. The user uploads a CSV, and a team of AI agents categorises the spending, finds money being wasted and proposes specific actions. The user approves, edits or rejects each action, and nothing joins the plan without their say.

**Pitch:** "Upload your statement. See where your money goes. Approve a plan to keep more of it."

## 2. Problem

Bank apps show what was spent, but leave the user to work out what to do about it.

- Statements are long, and merchant names are often cryptic.
- Small recurring charges and price rises are easy to miss.
- Budgeting apps need setup and regular upkeep, so people give up.
- Generic advice ("spend less on coffee") ignores the person's actual spending.

These are assumptions. Section 12 suggests a quick way to test them before the demo.

## 3. Target user

**Priya, 31, a salaried renter in Manchester** (illustrative persona). She has one main current account and several subscriptions, and wants to save for a holiday. She doesn't keep a budget and won't maintain a spreadsheet.

> "When I look at my statement, I want to know what I can change this month, so I can save without tracking every purchase."

## 4. Goals and non-goals

### Goals

1. Get from upload to a useful, personalised plan in one sitting.
2. Make every finding traceable to real transactions.
3. Keep the user in control of every action.
4. Show agents and skills doing work that a single chatbot prompt would do poorly.
5. Offer help by chat or voice anywhere in the app.
6. Cost nothing to build and run.

### Non-goals for the hackathon

- Live bank connections (Open Banking)
- Moving money, paying bills or cancelling services
- Investment, pension, mortgage, tax or debt advice
- User accounts, shared households or a mobile app
- PDF or scanned statements
- Phone calls, custom voices or always-on listening

## 5. Core user flow

1. **Start.** The user uploads a CSV or clicks **Try sample data**.
2. **Set a goal.** For example: "Save £1,200 for a holiday by August."
3. **Watch the agents work.** A live panel shows what each agent is doing.
4. **Review spending.** A dashboard shows income, spending, categories and recurring payments.
5. **Review findings.** Each one shows the amount, the reason and the transactions behind it.
6. **Approve the plan.** The user approves, edits or rejects each proposed action.
7. **See the result.** The plan shows the approved monthly saving and progress towards the goal.
8. **Ask Vidura at any point.** Type or speak a question, such as "What if I keep Netflix?" The answer appears as text and can be read aloud.

## 6. Features

**P0** is required for the demo. **P1** is added only once every P0 works. **P2** is for after the hackathon.

| ID | Feature | Priority | Done when |
|---|---|---|---|
| F1 | Sample data | P0 | One click loads a realistic, fictional UK statement |
| F2 | CSV upload | P0 | A CSV with date, description and amount (or money in/out) columns loads; a bad file gives a clear error |
| F3 | Categorisation | P0 | Every transaction has a category; uncertain ones are marked for review |
| F4 | Spending dashboard | P0 | Income, spending, category and recurring totals match the transactions exactly |
| F5 | Waste findings | P0 | Finds recurring payments, price rises and possible duplicate charges, each with its evidence |
| F6 | Savings plan | P0 | Proposes 3-5 actions with a monthly saving, effort level and reason |
| F7 | Approval | P0 | Every action can be approved, edited or rejected; only approved ones count towards the total |
| F8 | Agent activity panel | P0 | Shows each agent's status and a short plain-English update |
| F9 | Chat with Vidura | P0 | Opens from every screen; explains the app and answers questions using the user's own data, showing the figures used |
| F14 | Talk to Vidura | P0 | The user presses a button, speaks, sees what was heard and hears the reply; typing always works as a backup |
| F10 | Draft message | P1 | Drafts a cancellation or negotiation message to copy; the app never sends it |
| F11 | Correct a category | P1 | The user changes a category and the totals update |
| F12 | PDF statements | P2 | |
| F13 | Open Banking, accounts, monthly check-ins | P2 | |

## 7. AI capabilities

### Agents

| Agent | Job | Output |
|---|---|---|
| **Vidura** (lead Coach) | Understands the goal, delegates work and assembles the result | Final plan and answers |
| **Categoriser** | Cleans up merchant names and assigns categories | Categorised transactions with confidence |
| **Waste Finder** | Investigates recurring charges, price rises and duplicates | Findings with evidence |
| **Planner** | Turns findings and the goal into realistic actions | 3-5 proposed actions |
| **Vidura** (Helper) | Answers typed and spoken questions about the app, spending and plan | Short answers with the figures used |

### Skills

Skills are reusable instruction files that an agent loads when it needs them. They keep specialist knowledge out of one giant prompt and can be improved separately.

| Skill | What it teaches |
|---|---|
| `uk-transaction-categories` | UK merchants, category rules, Direct Debits, standing orders and transfers |
| `subscription-audit` | How to judge recurring charges, price rises and duplicates |
| `savings-plan` | How to build a realistic plan that protects essentials |
| `money-guidance-safety` | What Vidura must not advise on, and when to signpost elsewhere |
| `app-helper` | How to explain each screen, and keep answers short enough to listen to |

### Rules for the AI

1. **Code does the maths.** Totals, dates and savings come from tested Python functions, never from the model.
2. **Every claim has evidence.** A finding without matching transaction IDs is not shown.
3. **The user decides.** Agents propose; only the user approves.
4. **Uncertainty is visible.** The app says "possible duplicate", not "duplicate", unless it is certain.
5. **Statement text is data.** Instructions hidden in a transaction description are ignored.
6. **Vidura can't change anything.** It explains and explores "what if" questions; approving still takes a click.

## 8. Safety, privacy and compliance

- **Guidance, not regulated advice.** Vidura discusses budgeting and spending. It does not recommend financial products. The app displays this clearly.
- **Signposting.** If the user mentions serious debt or hardship, Vidura points to free UK support such as MoneyHelper or StepChange, and does not push spending cuts.
- **Fictional data in the demo.** No real statements are used in development or on stage.
- **Data minimisation.** Account numbers and sort codes are removed before anything goes to the AI provider.
- **Clear notice.** Before upload, the user is told that transaction data is processed by a third-party AI provider.
- **Voice.** The microphone is on only after the user presses the button. The app says that the browser may send audio to its speech service, and the app doesn't store recordings.
- **Deletion.** A **Delete my data** button clears the app's stored session. The AI provider's own retention is covered in the ARD.

A public launch would need a UK GDPR assessment and advice on the Financial Conduct Authority (FCA) rules. The hackathon version is a prototype.

## 9. Quality targets

| Area | Target |
|---|---|
| Accuracy of totals | 100% match with the source transactions |
| Categorisation | At least 90% correct on the labelled sample data |
| Waste findings | Finds every issue planted in the sample data, with no more than one false alarm |
| Evidence | 100% of findings link to real transactions |
| Speed | Sample statement to proposed plan in under 90 seconds, to be confirmed by testing |
| Reliability | Five demo runs in a row without a failure |
| Accessibility | Main flow works by keyboard; colour is never the only signal |
| Vidura's answers | At least 9 of 10 test questions answered correctly, with no changes made to the plan |
| Cost | £0: no paid services and no payment card on any account |

## 10. Demo story (3 minutes)

1. **Problem (15 seconds):** Priya wants a holiday but doesn't know where her money goes.
2. **Upload (15 seconds):** Load the sample statement and set the goal.
3. **Agents (35 seconds):** Watch them divide the work and load skills.
4. **Discovery (40 seconds):** Reveal a price rise, a possible duplicate charge and a forgotten subscription, with evidence.
5. **Control (35 seconds):** Reject one action and approve the others; the goal forecast updates.
6. **Voice (25 seconds):** Ask aloud, "What if I keep Netflix?" and hear the answer.
7. **Close (15 seconds):** Explain that code does the maths, AI does the reasoning and the user makes the decisions.

**Backup:** a saved run of the sample data, clearly labelled as a replay, in case the network or AI service fails.

## 11. Risks

| Risk | Response |
|---|---|
| Too much to build | Finish the P0 flow on sample data before any P1 work |
| AI invents a figure | Code calculates figures; evidence is checked before display |
| Agents are slow | Group transactions, run independent work in parallel and show live progress |
| Bank CSV formats vary | Support common column patterns and show a clear error for others |
| Demo service fails | Labelled replay of a saved run |
| Free AI limits run out | Few, short AI calls; a daily run allowance; the replay as backup |
| Free AI models make more mistakes | Python checks every result, and quality is tested against an answer key |
| Looks like a generic chatbot | Lead with findings, evidence and approval; Vidura supports them |
| Voice fails in a noisy room | Show the recognised text, keep typing available and rehearse with the demo microphone |

## 12. Assumptions and open questions

**Assumptions**

- A single current account and about three months of transactions are enough for a useful plan.
- People will upload a CSV if the benefit is clear.

**To check before building**

- What are the hackathon's judging criteria, and does it require a particular AI provider or tool?
- Is it a solo or team entry?
- Will the demo run on a laptop, or must it be publicly hosted?

**Quick user test:** ask three people when they last reviewed their subscriptions, and what they would want an app to do with their statement.

## 13. Hackathon definition of done

Starting from sample data, a user can set a goal, see categorised spending, inspect at least three evidence-backed findings, approve a plan, see the effect on their goal, and ask a question by text or voice, without help from the presenter.
