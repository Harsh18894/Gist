# Demo scenarios

Five walkthroughs from the roadmap (J3). Each one was run in the app on Pulse v2 (synthetic), first on 2026-11-27 and again after the plain-language update on 2026-12-05. Each shows what Gist knows, how it knows it, and what it cannot tell you. Start the app with `GIST_DATASET_VERSION=v2 npm run dev`. The public demo still runs the 2026-11-27 version, so its wording differs from the quotes below.

Scenarios C and E use **stored AI runs**, so they cost nothing to view. Running new AI requests needs paid mode or a public-demo access code.

---

## A. Find the biggest onboarding complaints

**Where:** Opportunities → Area: *Onboarding* (sorted by most evidence).

![Onboarding opportunities](screenshots/a-onboarding-opportunities.jpg)

**What you see**
- 11 opportunities whose main area is Onboarding. The largest is **"Account access: password reset · group 1 of 3"**, with the quote "I used the reset email, changed my password, and the old one is still the only one that works." It has **16 records** (+1 that mentions it alongside another problem), **6 linked support tickets** and **82% negative**.
- Names come from the issue category and feature recorded on most of a group's records. When several groups share a topic they are numbered largest first, and the quote under each name shows how they differ.
- Each row has a trend (falling, rising or steady), the customer groups affected, and an **evidence checklist** ("evidence 3 of 4 checks"). It is not a "confidence score". When a group holds both positive and negative records, the row says "records disagree".

**Evidence and limits shown in the app**
- The banner says opportunities are *evidence summaries, not recommendations*: frequency is not business value, and revenue, churn and effort are unknown.
- Clicking a card opens the quotes, every supporting record and the linked tickets. Each record ID opens its entry in the Evidence explorer.
- Sorting arranges the evidence; it is not a priority order. Priorities does that, transparently.

---

## B. Analyze conflicting customer feedback

**Where:** Ask Gist → "Do customers like the new project digest emails?" → *Find sources* (free, local retrieval).

![Conflicting digest feedback](screenshots/b-conflicting-digest-feedback.jpg)

**What you see**
- A counted summary sits above the results, marked "Counted from the records themselves; no AI": "Gist found 5 sources that match your question: 5 feedback records, dated Apr 17, 2025 to Nov 8, 2025, all about Notifications. All 5 feedback records are labelled negative. 2 of them repeat the same sentence…, so they may be follow-ups or copies rather than separate reports."
- The five sources disagree in what they describe. Some say *"I woke up to 38 project emails; I thought the point of a digest was fewer messages"* (digest overload, April). Others say *"I like the calmer inbox; I don't like discovering an escalation in tomorrow's digest"* (October–November).
- The second group is a **look-alike problem**. After the September notification change, the inbox got calmer but urgent alerts arrived late. The benchmark answer key treats these as different issues: digest noise vs. alert delay.

- For a disagreement the labels do capture, ask "What do customers say about the August loading update?". The summary then says "The feedback records don't agree: 2 labelled positive and 1 labelled negative. Read both sides before summarising."

**Evidence and limits shown in the app**
- Free mode finds and ranks records and writes nothing ("Local retrieval · no AI-written text", "No API cost"). Each record shows its sentiment label ("labelled negative").
- Every result opens the original text. Support tickets open as a customer/support conversation, with the original text word for word below it. "Why Gist picked this" says which match it was on your exact words and on meaning.
- The sentiment labels come from the records, and some look wrong: "I like the calmer inbox…" is labelled negative. Gist repeats the labels; it doesn't judge them.
- In paid mode Gist writes a cited answer; when the sources only partly cover a question it marks the answer **partial** and says what is missing.
- **Known weakness:** contradictory and multi-source questions were the weakest category in held-out testing.

---

## C. Investigate an activation decline

**Where:** Investigate. Open the saved run "Why did the share of new users who activate fall in October?" (INV-6850a9be3e, AI-planned, $0.0022 when it was saved), or run the free rules planner on "Why did onboarding activation drop in October?".

![Investigation answer](screenshots/c-investigation-answer.jpg)

**What you see (October, saved run).** The answer comes first. Gist writes it from the measured numbers with fixed templates, with no AI involved. It has four numbered parts:
1. **What changed:** "A smaller share of new sign-ups activated in October 2025 than in July–September 2025: 51.2% compared with 58.2% (down about 7 percentage points). The number of people who activated did not fall: 194 in October 2025, compared with about 144 a month… The share fell because new sign-ups grew faster (379 in October 2025, about 247 a month before)." *What counts as activation?* opens the definition: a new user who creates their first task within 7 days of signing up, divided by everyone who signed up in the same period.
2. **Most likely explanation:** "Most of the drop comes from a change in who signed up… Individual accounts went from 6% to 41% of new sign-ups. Their own activation rate actually rose, from 29.5% to 38.7%."
3. **Numbers behind this:**
   - 431 of 740 new sign-ups activated, then 194 of 379;
   - −9.2 points from the changing mix of customer groups and +2.1 points from rates within them;
   - Enterprise accounts went the other way (61.4% → 55.5%);
   - the paid campaign went from 0% to 38% of sign-ups, with none at all in the earlier period;
   - checked and ruled out: invite acceptance rose (63.2% → 64.4%), and no day had missing tracking data.
4. **What we still don't know:** "Why more new sign-ups came from Individual accounts." Also: "One possible explanation is that the paid campaign brought in many of the new Individual accounts. Gist hasn't checked how the two overlap." Next check: compare by customer group and sign-up channel together.

Each point links to the step behind it with a label such as "See activation by customer group". That step's table shows each group's share of sign-ups and activation rate with counts, then the raw output and the run's original wording.

**February (saved AI run "Why did activation drop in February?", $0.0025).**
- Activation fell from 72.5% to 60.0%. "The change happened inside customer groups, not because of a change in who signed up: -11.4 points come from rates changing within each customer group, and -1.1 from the mix."
- The related invite acceptance rate also fell, from 90.1% to 65.1%.
- The AI report's top explanation is a change in the invite and verification experience: a product change, rated *medium* confidence. Its timing matches release 01, the workspace verification checklist, which is the planted cause in the answer key.

**Evidence and limits shown in the app**
- The AI report sits below the answer as "An AI model's written reading · Not validated". It is shown word for word, with a glossary for terms such as "segment mix" and step codes such as "s1".
- The report is checked before it is shown: citations must exist, numbers must appear in the tool results, and certainty language is rejected. A withheld report quotes the sentence that tripped the check.
- "Most likely explanation" is arithmetic (a mix part and a within-group part), not proof of a cause. Releases near a change are listed as "timing alone isn't evidence".
- The plan, trace, timings and result hashes are in a hash-chained audit log; the sidebar shows "Unchanged since saved: all N runs verified".

---

## D. Identify and prioritize product opportunities

**Where:** Priorities.

![Priorities](screenshots/d-priorities.jpg)

**What you see**
- 61 opportunities, ranked by an **evidence score** (0–100) built from five measured parts:

  | Part | Weight |
  |---|---|
  | Reach | 25% |
  | Recent frequency | 20% |
  | Negative sentiment | 15% |
  | Support pressure | 20% |
  | Evidence checks | 20% |

- "Strategic relevance" and "Effort" start as **not rated / not entered**. They are "someone's estimate (not from the records)", and only count once entered. Above the table: "No estimates have been entered yet, so this order comes entirely from the records."
- Selecting a row starts with **Why it ranks here**. For example: "Ranks 3 of 61, with a score of 87.3 out of 100. Biggest contributors: 16 feedback records mainly about it (the most of any opportunity); 6 linked support tickets, 1 of them high severity (the most support pressure of any opportunity). It sits below number 2 mainly on recent frequency: 3 records against 6 records."
- Below that is the table "From the records (counted, not estimated)": each part's raw value, score, weight and contribution, and the arithmetic.

**Evidence and limits shown in the app**
- Count-based parts are ranks among these opportunities, so scores are relative.
- Revenue, lifetime value, conversion and effort are never estimated by Gist.
- Changing any one weight by ±50% keeps 9.6 of the top 10 on average. The score still correlates 0.85 with reach, so volume drives much of it.

---

## E. Generate a product experiment

**Where:** Experiments.

![Experiments](screenshots/e-experiments.jpg)

**What you see**
- One card per opportunity, marked **"Untested idea · AI draft"**. Each card says: "Has this been tested? No. Gist doesn't run experiments or store their results."
- The card's heading and **"Facts from the records"** come from the data: records, % negative, a typical quote word for word, customer groups, the 90-day count and linked tickets.
- The **AI-drafted idea** sits in a separate box labelled "not tested, not validated": what the test would check, the change to try, who would see it, the main measure of success, measures that must not get worse, the design, risks and assumptions.
- 58 of 61 drafts passed automated checks (no invented numbers, currency or guarantees); 3 are withheld, with the reason shown.

**Evidence and limits shown in the app**
- Every suggestion is labelled "Suggestion — not validated".
- Baselines, sample sizes and expected effects are left to the team; Gist never invents them.
- The owner reviewed 10 random cards: **5 useful, 5 need work, 0 wrong**. Common weaknesses were a primary metric that measured the wrong thing, and proposing a fix before diagnosing the problem.
