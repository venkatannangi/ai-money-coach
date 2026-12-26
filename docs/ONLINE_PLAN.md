# Putting Alaka online, with real statements

| | |
|---|---|
| **Status** | Proposed 26 December 2026. Nothing here is built or approved |
| **Goal** | Several people can sign in, upload their own statement and see only their own data |
| **Demo** | Not affected. The hackathon demo stays on the laptop |

This is a plan, not legal advice. Points marked **Check** need an answer from the provider, the regulator or an adviser.

## Release in three stages

| Stage | Who | Data | Opens when |
|---|---|---|---|
| **1. Online test** | You and invited testers | Sample data only | Steps 1 to 7 are done |
| **2. Private trial** | Up to about 10 invited adults | Their own statements | Steps 8 to 10 and every item in "Before the first real statement" are done |
| **3. Public** | Anyone | Their own statements | A paid AI plan or a much larger allowance, professional legal advice and an outside security test |

Uploads are controlled by one server setting, `UPLOADS_ENABLED`, which is off by default. It can be switched off at once if something goes wrong.

## Design

| Part | Choice | Notes |
|---|---|---|
| Web page | Vercel Hobby | Personal, non-commercial use only |
| Backend | One Render free service, in Frankfurt if the free plan allows it | Exactly one copy runs. Sleeps after 15 minutes |
| Database and sign-in | Supabase free, London region | Google sign-in, so Alaka never handles passwords |
| AI | Groq, with Zero Data Retention switched on | One allowance is shared by all users |

The backend can't run as Vercel functions without a redesign: analyses continue after a request ends, and the server tracks them in memory.

## Build steps

### Stage 1: several users, sample data only

1. **Prepare.** Commit the current work. Create a branch. Add a list of exact Python package versions.
2. **Test the hosting first.** Run the backend on Render and measure memory, start-up time and one full AI run. Starting used about 307 MB on the Mac; Render's free plan is reported to have 512 MB. **Stop and rethink if it doesn't fit.**
3. **Move to Postgres.** Convert the tables, transactions and locking from SQLite. Keep all 270 tests passing. Stop a restart from failing runs that are still active elsewhere.
4. **Add sign-in.** The backend checks the sign-in token on every request. The saved run stays open without an account.
5. **Give every run an owner.** Every read, change, question and deletion checks the owner. Someone else's run looks as if it doesn't exist. **Delete my data** removes only that person's data. Database rules also block direct access from the browser.
6. **Share the AI fairly.** A queue shows the user's place. Suggested limits are one analysis and five questions a day each. The allowance covers about 16 analyses a day for everyone.
7. **Finish the web version.** Replace live progress with a check every one or two seconds. Allow only the real web address, limit repeated requests, add security headers, and keep keys only in the server's settings.

### Stage 2: real statements

8. **Make uploads safer.**
   - Read the file in memory, remove personal details, and never save or log the original.
   - Before anything goes to the AI, **show the user exactly what will be sent** and let them remove payments.
   - Test the removal of personal details against many UK bank formats. It uses patterns, so it can miss a name.
   - Never write payment descriptions or questions to logs or error reports.
9. **Give users control.**
   - Ask for a separate, clear yes before the first AI analysis. Without it, the dashboard still works and nothing goes to Groq.
   - Delete statements automatically after 30 days, and offer deletion at any time.
   - Add **Download my data** and **Delete my account**.
10. **Prove it's safe.**
    - Automated tests try every request as the wrong user and with no sign-in.
    - Test two people at once, a restart during an analysis, a full allowance and hostile CSV files.
    - Do a security review before any real statement is accepted.

## Before the first real statement

Real statements can reveal health, religion, politics or union membership through ordinary payments. Treat them as highly sensitive.

- [ ] **Data protection impact assessment.** The ICO says using AI will, in the vast majority of cases, trigger the legal need for one. It must be done before processing starts.
- [ ] **Lawful basis** written down, including for payments that reveal sensitive facts.
- [ ] **Privacy notice** in plain English: what is collected, why, who receives it, where it goes, how long it's kept, and how to complain.
- [ ] **ICO fee.** Use the ICO's self-assessment. The lowest published fee is £52 a year. **If it's due, the project is no longer zero cost.**
- [ ] **FCA position. Check** two things: whether showing information from an uploaded statement counts as an account information service, and whether anything said about debt counts as debt counselling. Alaka doesn't connect to a bank, but the guidance found so far doesn't settle this.
- [ ] **Groq.** Accept its data processing terms, switch on Zero Data Retention, and **Check** that the free plan offers it. **Check** where data is processed and the rules for sending it outside the UK.
- [ ] **Supabase, Render and Vercel.** Accept their data processing terms and record where each one stores data and logs.
- [ ] **Voice.** Chrome may send speech to Google. Say so clearly, and consider leaving voice off for real statements.
- [ ] **If something goes wrong.** Write down how to switch uploads off, who to tell, and the 72-hour deadline for reporting serious breaches to the ICO.
- [ ] **Terms of use:** adults only, guidance and not financial advice, and a trial with no promise of availability.

## Risks that remain on free plans

| Risk | Effect |
|---|---|
| One shared AI allowance | A few active people can use up the day |
| Removing personal details isn't perfect | A name could reach Groq. The preview and Zero Data Retention reduce the harm |
| No automatic backups on Supabase's free plan | A mistake could lose everyone's data |
| Supabase pauses after a week without use | The app stops until you restart it |
| Sign-in records are kept for only 24 hours | Harder to investigate a break-in |
| Sleeping backend | The first visit can take about a minute or more |

## Sources

Checked on 26 December 2026. Confirm each one again before relying on it.

- [Vercel function limits](https://vercel.com/docs/functions/limitations) and [Vercel terms](https://vercel.com/legal/terms)
- [Render sleep behaviour](https://render.com/articles/do-render-apps-sleep-or-have-cold-starts) and [Render regions](https://render.com/docs/regions)
- [Supabase pricing](https://supabase.com/pricing) and [Supabase regions](https://supabase.com/docs/guides/platform/regions)
- [Groq rate limits](https://console.groq.com/docs/rate-limits), [Groq data controls](https://console.groq.com/docs/your-data) and [Groq data processing terms](https://console.groq.com/docs/legal/customer-data-processing-addendum)
- [ICO: AI and accountability](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/artificial-intelligence/guidance-on-ai-and-data-protection/what-are-the-accountability-and-governance-implications-of-ai/) and [ICO data protection fee](https://ico.org.uk/for-organisations/data-protection-fee/data-protection-fee/)
- [FCA guidance on payment services](https://handbook.fca.org.uk/handbook/perg15)
