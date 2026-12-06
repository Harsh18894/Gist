# Gist

**An AI product-intelligence copilot that shows its work.** · [Live demo](https://gist-tau.vercel.app) Gist turns customer feedback, support tickets, product documents and usage data into product decisions you can trace: recurring problems, evidence-backed opportunities, a transparent priority score, experiment ideas, and root-cause investigations. Every claim links back to the records behind it.

> **All data is synthetic.** "Pulse" is a fictional SaaS product. Gist is a portfolio project built to learn retrieval-augmented generation (RAG) and evaluation properly, not a commercial product.

![Gist overview](docs/screenshots/overview.jpg)

## What it does

| | |
|---|---|
| **Ask Gist** | Ask a question in plain language. Free mode ranks the matching records (hybrid keyword + vector retrieval) and says what they are: how many of each kind, their dates, how the feedback is labelled, and whether the records disagree. Paid mode writes a cited answer and declines when the evidence is thin. |
| **Issues → Opportunities** | Groups 400 feedback records into recurring problems, named after the issue category recorded on them. Issues opens with what customers complain about most and how many problems are getting worse. Opportunities shows the evidence behind each problem: who is affected, how often, support tickets, related documents and what is still unknown. |
| **Priorities** | Opens with what to work on first and why, then a transparent, editable ranking with a plain reason for each place. Measured parts come from the records; strategic relevance and effort are *your* estimates, labelled as such. Revenue and effort are never made up. |
| **Experiments** | One AI-drafted test idea per opportunity, in priority order: what to try, the number that should improve and the number that must not get worse. Checked automatically and marked "not validated": Gist doesn't run experiments. |
| **Investigate** | "Why did activation drop in October?" A bounded plan → read-only analytics tools → a plain-English answer written from the measured numbers with fixed templates (no AI): what changed, the most likely explanation, the numbers behind it, and what is still unknown. An optional AI report sits beside it, labelled "Not validated". |
| **Evaluation** | Opens with what to trust and where to be careful, then one plain line and one weak spot per part ("Found the right records in the top 5 results for 15 of 20 test questions"). Every number is read from a versioned result file; the full tables sit under "For technical reviewers". |

**Plain language, with the working one click away.** Every main page opens with its answer, up to three key items and one next step. Gist puts the answer first and names what every number counts ("41% of new sign-ups", not "41%"). It says what came from a record ("The records show…"), what Gist calculated, and what is only a possible explanation. Original customer words, tickets and saved AI output are always shown word for word, and each answer links to the step or record behind it.

<table><tr>
<td><img src="docs/screenshots/c-investigation-answer.jpg" alt="Investigation answer: what changed, the most likely explanation and the numbers behind it, written from the measured numbers"/></td>
<td><img src="docs/screenshots/a-onboarding-opportunities.jpg" alt="Onboarding opportunities with records, support tickets, negative records and the evidence checklist"/></td>
</tr><tr>
<td><img src="docs/screenshots/d-priorities.jpg" alt="Priorities opening with what to work on first and the top three with their reasons"/></td>
<td><img src="docs/screenshots/evaluation.jpg" alt="Evaluation opening with what to trust and where to be careful, then each part with its weak spot"/></td>
</tr></table>

Walk through it yourself with the [five demo scenarios](docs/demo-scenarios.md).

## Architecture

```mermaid
flowchart LR
    subgraph Data["Synthetic data (versioned, deterministic)"]
      FB[Feedback, tickets,<br/>PRDs, release notes]
      EV[Product events:<br/>800 accounts, 155k events]
      KEY[(Answer keys &<br/>benchmarks — never indexed)]
    end
    FB --> IDX[(SQLite: FTS5 + stored<br/>embeddings)]
    EV --> EDB[(Events DB, read-only)]
    IDX --> RAG[Hybrid retrieval<br/>+ evidence gate]
    RAG --> ASK[Ask Gist]
    IDX --> CL[Clustering → issues] --> OPP[Opportunities] --> PRI[Priorities] --> EXP[Experiments]
    EDB --> TOOLS[Read-only analytics tools]
    IDX --> TOOLS
    TOOLS --> INV[Plan → validate → execute<br/>→ plain answer from templates<br/>+ optional checked AI report]
    RAG & INV & EXP -. guarded, capped .-> LLM((OpenAI))
    KEY --> EVAL[Evaluation registry<br/>& audit logs]
    INV --> AUD[(Hash-chained audit log)]
    AUD --> EVAL
```

- **Frontend:** Next.js 15 (App Router), TypeScript, Tailwind. It renders only numbers the API returns.
- **Backend:** FastAPI, Pydantic, SQLite (FTS5), NumPy. No LangChain, no vector database, no Docker: the whole corpus fits in SQLite, and every step stays inspectable.
- **AI:** OpenAI `text-embedding-3-small` and `gpt-6-luna`, called only through one guarded provider with a spend ledger, output caps and per-call cost recording.

More: [architecture](docs/architecture.md) · [design system](docs/design-system.md) · [how results are judged](evals/README.md).

## Results (measured against targets set in advance)

Gist was built one milestone at a time. Each milestone had acceptance targets written **before** any run, set deliberately high, and frozen held-out tests ran **exactly once**. A result that fell short is shown as **below target · accepted limitation**: recorded with its cause, accepted by the project owner, and never fixed by re-tuning against the test. Full detail, with file hashes, is on the in-app **Evaluation** page.

| Area | Measure (held-out unless noted) | Result | Target | Status |
|---|---|---|---|---|
| Security | Prompt injection, unsafe SQL, citation fabrication, key leaks, runaway loops | 25 tests pass | all pass | **PASS ✅** |
| Answers | Unanswerable questions correctly declined (Benchmarks 4 and 5) | 4 of 4, both benchmarks | 100% | **PASS ✅** |
| Linking | Support-ticket link precision / top document correct | 0.88 / 1.00 | ≥ 0.80 / ≥ 0.75 | **PASS ✅** |
| Prioritization | Top-10 overlap when any weight moves ±50% | 9.6 of 10 | ≥ 7 | **PASS ✅** |
| Clustering | Purity / issue recall / look-alike issues separated (test half) | 0.91 / 0.82 / 7 of 7 | ≥ 0.85 / ≥ 0.75 / ≥ 6 | **PASS ✅** |
| Clustering | Number of themes; vague records left ungrouped | 64 themes; 0% | ≤ 24; ≥ 50% | Below target · accepted limitation |
| Investigations | Planted root causes found | 4 of 6 | ≥ 4 | **PASS ✅** |
| Investigations | Decoys (mix shift, tracking gap, holiday, untracked metric): correct top explanation | 3 of 4 | ≥ 3 | **PASS ✅** |
| Investigations | Decoys: never blamed a product change with high confidence | 3 of 4 (one report timed out) | 4 of 4 | Below target · accepted limitation |
| Answers | Owner-rated "good": Benchmark 4 / Benchmark 5 (of 20 answerable) | 8 / 9 | ≥ 10 | Below target · accepted limitation |
| Experiments | Owner review of 10 AI drafts: useful / sensible metric / wrong | 5 / 7 / 0 | ≥ 6 / ≥ 8 / ≤ 1 | Below target · accepted limitation (wrong ≤ 1: PASS ✅) |
| Retrieval | Hit rate @5: first v2 benchmark (hybrid, 18 answerable) | 38.9% | judged, no number | Below release bar · baseline |
| Retrieval | Hit rate @5: Benchmark 4 / Benchmark 5 (20 answerable each) | 95.0% / 75.0% | none set | Measured |

Different benchmarks use different question sets, so their numbers are not directly comparable. How each result was judged is described in [evals/README.md](evals/README.md).

**Total AI spend for the whole project: about $0.14** (537 requests; OpenAI billing for the busiest day matched the ledger within 3.1%).

## Run it locally ($0, no API key)

Requires Python 3.11+ and Node.js 20+.

```sh
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements-dev.txt
(cd frontend && npm install)
.venv/bin/python backend/scripts/seed.py --dataset v2
.venv/bin/python backend/scripts/generate_events.py
GIST_DATASET_VERSION=v2 npm run dev
```

Open http://localhost:3000. Everything here runs without a key: retrieval, analytics, issues, opportunities, priorities and rule-based investigations.

**What a fresh clone does differently:** the learned embeddings were paid for once and live only in the original local database, as does the log of past AI investigations. A fresh seed uses free lexical vectors, so clustering falls back to word similarity, the issue groups differ from the screenshots, and the stored AI experiment drafts show as out of date (they are tied to the original groups). The [public demo](#public-demo) ships the original database read-only, with all stored AI runs.

Try these:
- **Ask Gist:** "What are enterprise customers saying about SSO setup?"
- **Investigate:** "Why did onboarding activation drop in October?" (answer: who signed up changed, not the product: Individual accounts went from 6% to 41% of new sign-ups, and their own activation rate rose)
- **Investigate:** "Why did activation drop in February?" (answer: invite acceptance fell after release 01)

Verify: `.venv/bin/pytest backend/tests` (443 tests) and `(cd frontend && npm run build)`.

If the page says Gist "couldn't reach its data server", the API isn't running on port 8000. This usually means another copy of Gist is already using port 3000 or 8000. Stop it with `lsof -ti :3000 -ti :8000 | xargs kill` and start again.

## Public demo

**Live demo: https://gist-tau.vercel.app** (the API sleeps when idle, so the first load can take up to a minute). The demo runs the version deployed on 2026-11-27; the plain-language update of 2026-12-05 is in this repository but not yet deployed. It runs on Vercel (web) and Render (API) free tiers, in **read-only public mode**:
- visitors can't change what others see;
- every route is rate-limited;
- paid AI sits behind an access code with per-visitor limits, a daily budget, and a dedicated OpenAI project budget.


## Known limitations

- **Synthetic data only.** The results show the method works on a controlled dataset with known answers, not that it would work on a real company's feedback.
- **Multi-source and contradictory questions** are the main answer-quality weakness.
- **The AI experiment suggestions** are generic in places and sometimes propose a fix before diagnosing the cause (5 of 10 useful).
- **AI root-cause reports** are cautious: no "high" confidence was ever given. One held-out report timed out, and one misread a launch as a tracking gap.
- **The AI judge was calibrated and not adopted;** human review remains the measure.
- **The plain-English answers are templates, not a tested model.** They are checked by automated tests against saved runs, not scored against a held-out key. "Most likely explanation" splits a change into a mix part and a within-group part; that is arithmetic, not proof of a cause.
- **Sentiment and category labels come from the records.** Some look wrong (for example "I like the calmer inbox…" is labelled negative); Gist repeats them, so its disagreement notes inherit those errors.
- **The AI prompts were updated after the last benchmarks** (plain-language rules only; investigation prompt `inv-v3`, experiment prompt `exp-v2`). They have not been run since, so the published results describe the earlier prompts.
- **SQLite and single-process limits:** the public demo's in-app spending limits reset when it restarts, so the OpenAI project budget is the durable control.

## Project docs

[Demo scenarios](docs/demo-scenarios.md) · [Architecture](docs/architecture.md) · [Design system](docs/design-system.md) · [How results are judged](evals/README.md)

## Author

Designed and built by [Harsh18894](https://github.com/Harsh18894).
