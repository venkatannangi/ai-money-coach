# Demo script: Alaka

**Length:** three minutes. **Uses:** the saved run, so the figures are always the same. Only the question to Vidura needs the internet and the free AI allowance.

> **Check the date.** These figures are right for a demo up to **31 January 2027**. From 1 February there is one month less to save, so keeping the gym would miss the goal. Make a new saved run and update this script.

**The one thing to remember:** *AI finds it. Python checks it. You decide.*

## The script

Say the words after **Say**. Steps in **Do** happen while you talk.

### 1. The problem (0:00 to 0:20)

**Do:** Show the welcome screen.

**Say:** "Meet Priya. She wants a twelve-hundred-pound holiday by August, but she can't see where her money goes. This is Alaka. It shows her where her money goes, and helps her keep more of it. Priya and her bank statement are made up."

### 2. The agents at work (0:20 to 0:55)

**Do:** Choose **Watch a saved run**. Scroll to the agent team.

**Say:** "To save time, I'm playing back a real AI run from earlier, and the app labels it clearly. Vidura, our AI money guide, leads the team and briefs two specialists, who work at the same time. One names unfamiliar payments. The other looks for waste. Each opens its own skill, a short guide to doing that job well. Then the Planner turns their findings into a plan. Live, this takes one to two minutes, on free AI models."

### 3. What they found (0:55 to 1:25)

**Do:** Scroll to **What the team found**. Under the opticians finding, open **Worth checking: 2 payments**.

**Say:** "Here's what they found. Her streaming service went up from nine ninety-nine to twelve ninety-nine. She may have paid her optician twice: here are both payments, on the same day. She has two similar streaming services, and a gym membership worth checking. Every finding links to real payments, so she can check it herself."

### 4. Ask Vidura (1:25 to 1:55)

**Do:** Choose **Ask Vidura**, then **Voice**. Press the microphone and ask. Your question is sent when you stop talking.

**Say:** "But Priya loves her gym. So let's ask."

**Ask aloud:** "What if I keep the gym?"

**Expect:** about **£177.65 a month**, still in time for the goal. The wording changes each time. Let the answer finish.

**Say:** "She can keep it. And Vidura can explain, but can't change her plan."

### 5. Priya decides (1:55 to 2:35)

**Do:** Choose **Close chat**, scroll to **Your plan**, and **Reject** *Cancel Ironleaf Gym*. Then **Approve** the other four from top to bottom. The last one turns the plan to **On track**.

**Say:** "So she rejects that one, and approves the rest. Watch the total. Nothing counts until she says yes. And there it is: a hundred and seventy-seven pounds sixty-five a month. She's on track, and her holiday money is ready by the end of July."

### 6. Close (2:35 to 3:00)

**Do:** Leave **On track** on screen.

**Say:** "You shouldn't have to take an AI's word about your money. In Alaka, AI does the reasoning, Python does the maths, and Priya makes every decision. It cost nothing to run. Alaka: see where your money goes. Keep more of it. Thank you."

## Before you go on

**The day before**

- Practise with the saved run, and ask Vidura only once or twice. That protects the free allowance.
- Record a backup video of the whole demo, including Vidura's spoken answer.

**One hour before**

- See what is left, from the `backend` folder: `../.venv/bin/python -m checks.hour15 left`. The question to Vidura needs about 3 calls on `qwen3.8-27b`.
- Start both parts of the app, as the [README](../README.md) shows, and open <http://localhost:5173> in Chrome.
- Ask one spoken question. This also gets Chrome's microphone permission out of the way.
- Close other tabs, turn on Do Not Disturb, turn the sound up and make the page larger if the room is big.
- Go back to the welcome screen.

## If something goes wrong

| Problem | What to do |
|---|---|
| The microphone doesn't hear you | Type "What if I keep the gym?" |
| Vidura is slow or has reached its limit | Say "Let's see it in the plan instead", and go to step 5. It shows the same £177.65 |
| No internet | Skip step 4. Everything else still works |
| You press the wrong button | Choose **Undo** on that action |
| The app won't open | Play the backup video, and say that it's a recording |
| You're running late | Skip step 4. That saves about 30 seconds |

## Questions you may be asked

**Is the AI real, or is this a recording?**
Both. The team's work is a saved run of real AI. Vidura's answer is live.

**What if the AI gets a number wrong?**
Python works out every amount in the plan. It also checks each amount in Vidura's answers against the data before showing it.

**What if someone hides an instruction in a payment description?**
We tested one statement with five payments like that, and the agents ignored them all. No agent has a tool to pay, send or approve anything.

**How accurate is it?**
In the run we measured, it put all 129 payments in the right category and found all four planted issues. That is our own made-up sample, not real customers.

**What happens to the data?**
Account and card numbers are removed when the statement is read. Shop names, dates and amounts go to Groq, the AI provider, which may keep logs for up to 30 days.

**Is this financial advice?**
No. It's budgeting guidance. It doesn't recommend products, and points people with debt worries to free help.

**Why several agents, not one?**
Each has one small job, its own skill and only the tools it needs. That makes each one easier to check, and lets small free models do the work.

**Why the names?**
In Indian mythology, Alaka is the city of Kubera, the god of wealth. Vidura is the wise counsellor of the Mahabharata, known for honest advice.

**What's next?**
Drafting cancellation messages, and correcting categories. A public launch would need logins, encryption, and advice on data protection and financial rules.

## Practice log

The demo is ready when it fits in three minutes twice in a row.

| Try | Time | What to fix |
|---|---|---|
| 1 | | |
| 2 | | |
| 3 | | |
