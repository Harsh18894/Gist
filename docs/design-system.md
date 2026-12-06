# Gist design system

Gist's interface direction is **"analyst's notebook"**: warm paper, ink-dark text, and one evergreen accent. It should feel calm and precise, and above all honest about evidence.

## Principles

1. **Voice vs. system.** Customer words (feedback, quotes, ticket bodies, source text) are set in the serif (`.voice`, Newsreader). Everything Gist says is in the sans (IBM Plex Sans). Record IDs use the mono (IBM Plex Mono, `<Id>`). You can always tell who is speaking.
2. **Every number opens its records.** Figures, bars, months and counts link to the filtered Feedback or Tickets view.
3. **Say what it isn't.** Association ≠ causation, checklists ≠ confidence, suggestions ≠ recommendations. Uncertainty is shown in words, never as a fabricated score.
4. **Answer first, working one click away.** Lead with the plain answer. Put methods, formulas, IDs, raw output and saved original wording behind a labelled link or a `<details>`, never in front of the answer.
5. **Name what is counted.** Write "41% of new sign-ups", not "41%". A falling share doesn't mean fewer people, so say which one changed.
6. **Say where each statement comes from.** Use "The records show…" for what a record states, a plain sentence for what Gist calculated, and "One possible explanation is…" for an interpretation. AI output is labelled "Not validated" and kept word for word.
7. **Plain language.** Write for a product manager with no technical background: the page should make sense in 30 seconds. See *Plain language* below.
8. **Spacing and hairlines before boxes.** Use `Section` (a title over a hairline) by default. Use `Panel` (a surface with a 1px border) only for primary data modules and tools. Never nest cards.

## Plain language

- **Answer first.** Signal-to-decision pages and Evaluation open with `PageAnswer`: one sentence that answers the page's question, at most three items, one caveat and one action. The text comes from `backend/app/explain.py`, built from numbers the page already has.
- **Delete helper text by default.** Ask of each grey line: "Would a PM get stuck without this?" If not, delete it. Page intros are at most 12 words, or none. No captions that repeat the data ("This table shows…").
- **Keep only text that changes what a PM does or believes:** real warnings ("Not validated", "Based on only 4 tickets"), empty and error states, and "Synthetic data".
- **Hide the working; don't delete it.** Methods, formulas, scores, IDs, settings and raw output go in `Working` ("How Gist worked this out") or "For technical reviewers".
- **Short sentences.** 20 words or fewer. No unexplained acronyms. Name what is counted ("14 of 17 negative", not "82%").
- **Simpler never means overclaiming.** Keep weaknesses visible (Evaluation shows a weak spot for every part) and keep "Not validated" on AI output.

| Instead of | Write |
|---|---|
| similarity / cluster / sub-theme | related feedback / group of similar complaints / specific problem; per-record "closeness" only in the working |
| rubric / confidence | checklist; say in words how strong the evidence is |
| weights / score / variant | what matters most in the ranking / rank / alternative ranking |
| strategic relevance | importance to strategy |
| robustness check | Does the order change if we value things differently? |
| baseline / hypothesis / guardrail metric | today's number / what we expect to happen / number that must not get worse |
| A/B test, staged rollout with holdout, fake-door test | split test (half of users see the change), gradual rollout with a group kept on today's version, offer it before building it and count who asks |
| hit rate @5 | Found the right records in the top 5 results (X of 20 test questions) |
| MRR @5, coverage @20, tokens | only under "For technical reviewers" |
| p50 / p95 latency | typical wait / slowest 1 in 20 waits |
| held-out / frozen final | tested on questions Gist had never seen / tested once, not tuned afterwards |
| ledger / audit log / regression guards | AI spend / activity record / checks that stop old bugs coming back |
| needs triage / unclustered | vague reports to sort by hand / records that didn't fit any group |

## Tokens (`frontend/app/globals.css`, mapped in `tailwind.config.ts`)

| Role | Token | Light | Dark |
|---|---|---|---|
| App background | `paper` | #F5F3EE | #151513 |
| Raised surface | `surface` | #FFFFFC | #1D1C1A |
| Recessed fill | `sunken` | #EDEAE3 | #262522 |
| Text | `ink` / `ink-2` / `ink-3` | 15.5 / 7.0 / 4.9 :1 | 15.0 / 8.2 / 5.3 :1 |
| Hairline / strong line | `line` / `line-strong` | decorative | decorative |
| Control border | `control` | ≥3:1 non-text | ≥3:1 |
| Accent (action, evidence, data) | `accent` (+`-soft`, `-ink`) | #1D5E4E | #7DBFA6 |
| Negative / high severity | `signal` | #A63D26 | #EE9078 |
| Partial / caution / triage | `caution` | #7D5A12 | #D8B260 |
| Positive / resolved | `positive` | #2E6B3A | #8CC38F |

Contrast ratios are WCAG values on `paper`. All text tokens are ≥4.5:1 on every surface in both themes. Dark is designed separately (warm charcoal, lifted sage accent), not inverted. The theme follows the OS by default; the sidebar switch (System / Light / Dark) is stored per device.

**Type scale:** 12 / 13 / 14 / 16 / 20 / 28 / 36 px. **Radius:** 4px (controls), 6px (notices), 8px (panels, sheets); nothing is pill-shaped. **Elevation:** none on content; `shadow-pop` on active segments and tooltips; `shadow-overlay` on dialogs and the command menu only. **Motion:** 120–240ms `cubic-bezier(.2,.8,.2,1)`, used only for state changes (sheet in, drawer slide, fade). All motion is disabled under `prefers-reduced-motion`.

## Components

- **`components/ui.tsx`:** `PageHeader`, `PageAnswer` (the answer block: sentence, up to three items, caveat, action), `Working` (a labelled `<details>` for the method), `Section`, `Panel`, `Button`/`buttonClass`, `IconButton`, `Field`, `Select`, `Input`, `SearchField`, `Segmented` (radiogroup with arrow keys), `Kbd`, `Id`, `Meta` (dot-separated metadata that wraps without a stray dot), `Status` (dot + word, never colour alone), `Tag`, `TrendMark`, `Figure`, `Notice`, `EmptyState`, `FilterChip`, `Pagination`, `useFlash` (announced confirmations), `useMediaQuery`.
- **`components/dialog.tsx`:** one `Dialog` for every overlay. It is a right drawer on desktop (so context stays visible), a centred modal when asked, and a bottom sheet on phones. It traps focus, closes on Esc or the backdrop, restores focus, and locks scroll.
- **`components/ticket.tsx`:** `ticketTitle` (drops the generic "Customer request 043:" prefix and marks a subject the source cut off with "…") and `TicketText` (a support ticket as a customer/support conversation, with a quick read built from its own sentences and the original text word for word).
- **`components/scope.tsx`:** date range, segment and area filters, shared by Overview and Ask. They fold behind a "Filters (n)" button on phones.
- **`components/charts.tsx`:** single-series charts in the accent colour, drawn at the measured container width (labels stay 11px on phones), with a hover/focus tooltip, keyboard-operable months and a table view.
- **`components/shell.tsx`:** sidebar navigation grouped by goal (Overview, Ask · Evidence · *Signal to decision* 1–4), a ⌘K command menu (jump to any page, ask a question, search feedback, switch theme), a phone bottom bar, and the single persistent "Pulse · synthetic data" label.

## Adding a screen

Start from `PageHeader` and, for a page that answers a question, `PageAnswer`. Put filters in one row above the content. Use `Section` for groups and `Panel` only for the main module. Show loading with `Loading` (a skeleton that names what is loading), failures with `ErrorState` (what happened plus *Try again*), and nothing-found with `EmptyState` (why it's empty plus the next action). Write copy as a competent colleague would: specific verbs, no hype. Explain uncertainty in context ("We found only four relevant tickets"), not with a bare badge. Error messages say what happened and what to do next. Evidence links say what they open ("See activation by customer group"), not "s1".
