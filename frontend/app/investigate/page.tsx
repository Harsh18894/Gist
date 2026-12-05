"use client";

import { useCallback, useEffect, useState } from "react";
import { ArrowDown, ShieldCheck, ShieldAlert } from "lucide-react";
import { apiGet, apiPost, CitedItem, Investigation, InvestigationList, InvestigationReportBlock, PlainInvestigation, PlainPoint, PlainStep } from "@/lib/api";
import { ErrorState, Loading } from "@/components/states";
import { FeedbackButtons } from "@/components/feedback";
import { AccessCodeField } from "@/components/access-code";
import { usePublicStatus } from "@/lib/public";
import { Button, cx, Id, Input, Meta, Notice, PageHeader, Segmented, Status, Tag } from "@/components/ui";

const EXAMPLES = [
  "Why did onboarding activation drop in October?",
  "Why did activation drop in February?",
  "Why did onboarding activation drop last month?",
  "Why did CRM sync failures rise in July?",
  "Are urgent alerts arriving late recently?",
  "Why is the portfolio dashboard slow in May?",
];
const confTone = (c: string) => c === "high" ? "accent" as const : c === "medium" ? "caution" as const : "neutral" as const;
const runTone = (s: string) => s === "completed" ? "positive" as const : s === "rejected" ? "signal" as const : "caution" as const;
const RUN_STATUS: Record<string, string> = { completed: "All steps ran", partial: "Some steps failed", rejected: "Plan rejected; nothing ran" };
const LIKELY_TITLE: Record<string, string> = {
  segment_mix: "Most likely explanation", within_groups: "What the numbers show", data_quality: "Most likely explanation",
  small: "How to read this", unclear: "What the numbers show", none: "What the numbers show",
};

/** Evidence links name what they open ("See activation by customer group"), never a bare step code. */
function StepLinks({ ids, steps, className }: { ids: string[]; steps: Record<string, PlainStep>; className?: string }) {
  if (!ids?.length) return null;
  return <span className={cx("mt-1 flex flex-wrap gap-x-3 gap-y-1", className)}>{ids.filter(i => steps[i]).map(i =>
    <a key={i} href={`#step-${i}`} className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">
      <ArrowDown size={11} aria-hidden="true"/>{steps[i].label}</a>)}</span>;
}

function Part({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return <div className="grid grid-cols-[1.5rem_minmax(0,1fr)] gap-x-3">
    <span aria-hidden="true" className="num mt-0.5 flex h-5 w-5 items-center justify-center rounded-full border border-line-strong font-mono text-[10px] text-ink-3">{n}</span>
    <div className="min-w-0"><h3 className="text-sm font-semibold text-ink">{title}</h3><div className="mt-1.5 text-[0.95rem] leading-7 text-ink">{children}</div></div>
  </div>;
}

function Points({ items, steps }: { items: PlainPoint[]; steps: Record<string, PlainStep> }) {
  return <ul className="space-y-2.5">{items.map((p, i) => <li key={i} className={cx("border-l-2 pl-3", p.against ? "border-caution" : "border-line")}>
    {p.text}
    <StepLinks ids={p.steps} steps={steps}/></li>)}</ul>;
}

/** The five-part answer: what was asked, what changed, the likely explanation, its numbers, and what is still unknown. */
function PlainAnswer({ e }: { e: PlainInvestigation }) {
  // Number only the parts shown, so an answer without an explanation doesn't skip from 1 to 4.
  const shown = [!!e.changed, !!e.likely, e.support.length > 0 || e.ruled_out.length > 0, e.unknowns.length > 0 || e.next_checks.length > 0];
  const n = (i: number) => shown.slice(0, i + 1).filter(Boolean).length;
  return <section aria-labelledby="answer" className="rounded-lg border border-line bg-surface p-4 sm:p-6">
    <div className="flex flex-wrap items-baseline justify-between gap-2">
      <h2 id="answer" className="text-base font-semibold text-ink">Answer</h2>
      <span className="text-2xs text-ink-3">Written by Gist from the measured numbers, using fixed templates. No AI.</span>
    </div>
    <div className="mt-5 space-y-6">
      {e.changed && <Part n={n(0)} title="What changed">
        <p>{e.changed.text}</p><StepLinks ids={e.changed.steps} steps={e.steps}/>
        {e.metric && <details className="mt-2 text-xs leading-5 text-ink-2">
          <summary className="cursor-pointer font-medium text-ink-2">What counts as {e.metric.name.replace(/ rate$/, "")}?</summary>
          <p className="mt-1">{e.metric.define}</p>
          {e.metric.exact && <p className="mt-1 text-ink-3">Exact definition in the calculation: “{e.metric.exact}”</p>}
        </details>}
      </Part>}
      {e.likely && <Part n={n(1)} title={LIKELY_TITLE[e.likely.kind] ?? "Most likely explanation"}>
        <p>{e.likely.text}</p><StepLinks ids={e.likely.steps} steps={e.steps}/>
      </Part>}
      {(e.support.length > 0 || e.ruled_out.length > 0) && <Part n={n(2)} title="Numbers behind this">
        {e.support.length > 0 && <Points items={e.support} steps={e.steps}/>}
        {e.ruled_out.length > 0 && <div className="mt-4"><p className="text-xs font-semibold text-ink-2">Checked and ruled out</p>
          <div className="mt-1.5"><Points items={e.ruled_out} steps={e.steps}/></div></div>}
      </Part>}
      {(e.unknowns.length > 0 || e.next_checks.length > 0) && <Part n={n(3)} title="What we still don't know">
        <ul className="list-disc space-y-1.5 pl-5 marker:text-ink-3">{e.unknowns.map(u => <li key={u}>{u}</li>)}</ul>
        {e.next_checks.length > 0 && <div className="mt-4"><p className="text-xs font-semibold text-ink-2">What to check next</p>
          <ul className="mt-1.5 list-disc space-y-1.5 pl-5 marker:text-ink-3">{e.next_checks.map(u => <li key={u}>{u}</li>)}</ul></div>}
      </Part>}
    </div>
  </section>;
}

function AiCites({ ids, steps }: { ids: string[]; steps: Record<string, PlainStep> }) {
  return <StepLinks ids={ids} steps={steps} className="mt-0.5"/>;
}

function CitedList({ title, items, steps }: { title: string; items: CitedItem[]; steps: Record<string, PlainStep> }) {
  if (!items?.length) return null;
  return <div><h4 className="text-xs font-semibold uppercase tracking-wide text-ink-3">{title}</h4>
    <ul className="mt-2 space-y-2 text-sm leading-6 text-ink">{items.map((c, i) => <li key={i}>{c.text}<AiCites ids={c.evidence} steps={steps}/></li>)}</ul></div>;
}

/** The saved AI report, shown word for word. Step codes become labelled links; a glossary explains the terms it uses. */
function AiReport({ block, id, e, withheld, created }: { block: InvestigationReportBlock; id: string; e: PlainInvestigation; withheld: { text: string; negated: boolean }[]; created: string }) {
  const cost = block.usage.reduce((a, u) => a + (u.estimated_cost_usd ?? 0), 0);
  const meta = <Meta className="mt-1" items={[`saved ${new Date(created).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })}`, block.usage[0]?.model, `prompt ${block.prompt_version}`, `${block.usage.length} model calls`, `$${cost.toFixed(4)}`]}/>;
  if (!block.report) return <Notice tone="caution" title={block.status === "failed_checks" ? "Gist withheld the AI's written report" : "No AI report for this run"}>
    {block.status === "failed_checks" ? <>
      <p>Gist checks every AI report before showing it. This one failed: {(block.problems ?? []).join("; ")}.</p>
      {withheld.length > 0 && <p className="mt-1">What tripped the check: {withheld.map(s => <q key={s.text} className="italic">{s.text}</q>)}.
        {withheld.every(s => s.negated) && " That sentence uses the word in the negative. Gist’s check now ignores negated uses such as “does not prove”, but this report was checked before that fix and is kept as it was."}</p>}
    </> : <p>{(block.problems ?? []).join("; ")}.</p>}
    <p className="mt-1">The answer above and the calculations below don’t depend on it.</p>{meta}</Notice>;
  const r = block.report;
  const text = JSON.stringify(r).toLowerCase();
  const terms = Object.entries(e.glossary).filter(([k]) => text.includes(k.toLowerCase()));
  return <section aria-labelledby="ai-report" className="rounded-lg border border-dashed border-accent/50 p-4 sm:p-5">
    <div className="flex flex-wrap items-center gap-2"><h2 id="ai-report" className="text-base font-semibold text-ink">An AI model’s written reading</h2><Tag tone="caution">Not validated</Tag></div>
    <p className="mt-1 text-xs leading-5 text-ink-2">An AI model wrote this from the same step results, when the run was saved. It is shown word for word. Gist checked that each claim links to a step that ran and that every number appears in the results; that doesn’t make the reasoning right. Where it differs from the answer above, trust the numbers.</p>
    {meta}
    <p className="mt-4 text-sm leading-6 text-ink">{r.summary}</p>
    <details className="group mt-3"><summary className="cursor-pointer text-xs font-medium text-accent">Show the AI’s full report: explanations with its confidence, conflicting evidence, suggested checks</summary>
    <div className="mt-5 space-y-6">
      <CitedList title="What it says changed" items={r.observed_changes} steps={e.steps}/>
      <div><h4 className="text-xs font-semibold uppercase tracking-wide text-ink-3">Possible explanations, most likely first</h4>
        <ol className="mt-2 space-y-3">{r.possible_explanations.map((x, i) => <li key={i} className="border-l-2 border-line pl-3">
          <Meta items={[<span key="t" className="font-medium text-ink-2">{e.explanation_types[x.type] ?? x.type}</span>, <Status key="c" tone={confTone(x.confidence)}>AI’s confidence: {x.confidence}</Status>]}/>
          <p className="mt-1 text-sm leading-6 text-ink">{x.text}</p><AiCites ids={x.evidence} steps={e.steps}/>
          <p className="mt-1 text-xs text-ink-2">Why that confidence: {x.confidence_reason}</p>
          {x.conflicting && <p className="mt-0.5 text-xs text-ink-2">What weakens it: {x.conflicting}</p>}
        </li>)}</ol></div>
      <CitedList title="Evidence that conflicts" items={r.conflicting_evidence} steps={e.steps}/>
      <CitedList title="Ruled out" items={r.ruled_out} steps={e.steps}/>
      <CitedList title="Data quality" items={r.data_quality} steps={e.steps}/>
      {r.suggested_experiments?.length > 0 && <div><h4 className="text-xs font-semibold uppercase tracking-wide text-ink-3">Checks it suggests</h4>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm leading-6 text-ink">{r.suggested_experiments.map(x => <li key={x}>{x}</li>)}</ul></div>}
      {r.limitations?.length > 0 && <p className="text-xs text-ink-3">Limitations it noted: {r.limitations.join(" ")}</p>}
      {terms.length > 0 && <details className="text-xs text-ink-2"><summary className="cursor-pointer font-medium">Terms used in this AI text ({terms.length})</summary>
        <dl className="mt-2 space-y-1.5">{terms.map(([k, v]) => <div key={k}><dt className="inline font-mono text-ink">{k}</dt><dd className="inline">: {v}</dd></div>)}</dl></details>}
    </div></details>
    <div className="mt-4"><FeedbackButtons targetType="investigation" targetId={id}/></div>
  </section>;
}

function Table({ table }: { table: { columns: string[]; rows: string[][] } }) {
  return <div className="scroll-x mt-3"><table className="w-full min-w-[36rem] text-left text-xs">
    <thead className="text-ink-3"><tr className="border-b border-line">{table.columns.map(c => <th key={c} className="py-1.5 pr-3 font-medium">{c}</th>)}</tr></thead>
    <tbody className="divide-y divide-line">{table.rows.map((r, i) => <tr key={i} className="align-top">{r.map((c, j) => <td key={j} className={cx("py-1.5 pr-3", j === 0 ? "text-ink" : "num text-ink-2", j === r.length - 1 && /small|none/.test(c) && "text-caution")}>{c}</td>)}</tr>)}</tbody>
  </table></div>;
}

/** Each step: what it measured in plain words, the full table, and the raw output and original saved wording on request. */
function StepCard({ run, sid }: { run: Investigation; sid: string }) {
  const t = run.trace.find(x => x.step === sid)!;
  const p = run.explanation.steps[sid];
  const saved = run.findings.filter(f => f.step === sid);
  const checks = run.explanation.checks.filter(c => c.step === sid);
  return <li id={`step-${sid}`} className="scroll-mt-20 px-4 py-4 target:bg-accent-soft/40 sm:px-5">
    <div className="flex flex-wrap items-baseline justify-between gap-2">
      <h3 className="text-sm font-semibold text-ink">{p.label.replace(/^See /, "").replace(/^\w/, c => c.toUpperCase())}</h3>
      <Meta items={[<Status key="s" tone={t.status === "ok" ? "positive" : "signal"}>{t.status === "ok" ? "ran" : t.status.replace(/_/g, " ")}</Status>, `${t.duration_ms} ms`, <Id key="id">step {sid}</Id>]}/>
    </div>
    {t.error && <p className="mt-1 text-xs text-signal">{t.error}</p>}
    {p.lines?.map(l => <p key={l} className="mt-1.5 text-sm leading-6 text-ink-2">{l}</p>)}
    {checks.map(c => <p key={c.kind} className="mt-1.5 text-xs text-caution"><span className="font-medium">{c.label}.</span> {c.plain}</p>)}
    {p.table && p.table.rows.length > 0 && <Table table={p.table}/>}
    {p.definition && <p className="mt-2 text-2xs text-ink-3">Definition used: {p.definition}</p>}
    <details className="mt-2">
      <summary className="cursor-pointer text-2xs font-medium text-accent">Raw output and original saved wording</summary>
      <p className="mt-2 text-2xs text-ink-3">Why this step ran (as planned): {t.purpose}</p>
      {(saved.length > 0 || checks.length > 0) && <ul className="mt-2 list-disc space-y-0.5 pl-4 text-2xs text-ink-3">{saved.map((f, i) => <li key={i}>{f.text}</li>)}{checks.map(c => <li key={c.kind}>Check “{c.kind}”: {c.message}</li>)}</ul>}
      <pre className="mt-2 max-h-72 overflow-auto rounded bg-sunken p-3 font-mono text-[11px] leading-4 text-ink-2">{JSON.stringify({ tool: t.tool, args: t.args, result: run.results[sid] ?? null, result_sha256: t.result_sha256 }, null, 1)}</pre>
    </details>
  </li>;
}

function Report({ run }: { run: Investigation }) {
  const e = run.explanation;
  const savedNotes = run.findings.filter(f => f.kind === "limitation").map(f => f.text);
  return <div className="space-y-10">
    <div>
      <p className="eyebrow">You asked</p>
      <p className="mt-1 font-serif text-lg text-ink">{run.question}</p>
      <p className="mt-1 text-sm text-ink-2">{e.compared}</p>
      <Meta className="mt-2" items={[<Status key="s" tone={runTone(run.status)}>{RUN_STATUS[run.status] ?? run.status}</Status>,
        run.planner === "rules" ? "Steps chosen by Gist's rules (free)" : run.planner === "model" ? "Steps planned by an AI model" : "AI plan failed checks; Gist's rules ran instead",
        `cost $${run.cost_usd.toFixed(4)}`, <Id key="id">{run.id}</Id>]}/>
    </div>

    {run.status === "rejected" ? <Notice tone="signal" title="Gist didn’t run this investigation">
      Its plan failed the safety checks before any data was read: {run.checks.map(c => c.message).join("; ")}.</Notice> : <PlainAnswer e={e}/>}

    {run.report && <AiReport block={run.report} id={run.id} e={e} withheld={run.withheld_sentences ?? []} created={run.created_at}/>}

    {run.trace.length > 0 && <section aria-labelledby="steps">
      <div className="mb-3 border-b border-line pb-3">
        <h2 id="steps" className="text-base font-semibold text-ink">How Gist got this, step by step</h2>
        <p className="mt-0.5 text-xs text-ink-3">Each step is a fixed, read-only calculation over the product-events data or a keyword search of feedback. The answer’s links open these. Raw output and the run’s original wording are kept under each step.</p>
      </div>
      <ol className="divide-y divide-line rounded-lg border border-line bg-surface">{run.trace.map(t => <StepCard key={t.step} run={run} sid={t.step}/>)}</ol>
    </section>}

    <div className="text-xs leading-5 text-ink-3">
      <p>About this data: Pulse is a fictional company and its product-events data is synthetic. Feedback is matched by keyword, so it shows what customers experienced, not why a number moved. Gist measures patterns; it doesn’t test causes.</p>
      {savedNotes.length > 0 && <details className="mt-1"><summary className="cursor-pointer">Notes saved with this run ({savedNotes.length})</summary>
        <ul className="mt-1 list-disc pl-4">{savedNotes.map(n => <li key={n}>{n}</li>)}</ul></details>}
    </div>
  </div>;
}

export default function Investigate() {
  const [question, setQuestion] = useState("");
  const [planner, setPlanner] = useState<"rules" | "model">("rules");
  const pub = usePublicStatus();
  const [run, setRun] = useState<Investigation | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [failed, setFailed] = useState<{ kind: "run" | "open"; id: string }>({ kind: "run", id: "" });
  const [history, setHistory] = useState<InvestigationList | null>(null);
  const [historyError, setHistoryError] = useState("");

  const loadHistory = useCallback(() => {
    apiGet<InvestigationList>("/api/investigations").then(h => { setHistory(h); setHistoryError(""); }).catch(e => setHistoryError(e.message));
  }, []);
  useEffect(loadHistory, [loadHistory]);

  useEffect(() => {  // deep link from the Evaluation page: /investigate?id=INV-…
    const id = new URLSearchParams(window.location.search).get("id");
    if (id) open(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const submit = async (q: string) => {
    const text = q.trim();
    if (text.length < 3) return;
    setQuestion(text); setBusy(true); setError(""); setFailed({ kind: "run", id: "" });
    try { setRun(await apiPost<Investigation>("/api/investigations", { question: text, planner })); loadHistory(); }
    catch (e) { setError(e instanceof Error ? e.message : "The investigation failed."); }
    finally { setBusy(false); }
  };
  const open = async (id: string) => {
    setBusy(true); setError(""); setFailed({ kind: "open", id });
    try { const r = await apiGet<Investigation>(`/api/investigations/${encodeURIComponent(id)}`); setRun(r); setQuestion(r.question); }
    catch (e) { setError(e instanceof Error ? e.message : "Could not load that investigation."); }
    finally { setBusy(false); }
  };

  return <>
    <PageHeader title="Investigate" lede="Ask why a product number changed. Gist compares the period with the months before, splits the change by customer group and sign-up channel, checks for missing data, and tells you the most likely explanation with the numbers behind it."/>

    <form onSubmit={e => { e.preventDefault(); submit(question); }} className="mb-3 flex flex-col gap-2 sm:flex-row">
      <label htmlFor="inv-q" className="sr-only">Question</label>
      <Input id="inv-q" value={question} onChange={e => setQuestion(e.target.value)} maxLength={500} placeholder="e.g. Why did onboarding activation drop in October?" className="flex-1"/>
      <Button type="submit" variant="primary" disabled={busy || question.trim().length < 3}>{busy ? "Investigating…" : "Investigate"}</Button>
    </form>
    <div className="mb-8 flex flex-wrap gap-1.5" aria-label="Example questions">
      {EXAMPLES.map(q => <button key={q} type="button" onClick={() => submit(q)} disabled={busy}
        className="rounded border border-line-strong bg-surface px-2.5 py-1 text-xs text-ink-2 transition-colors duration-fast hover:border-control hover:text-ink disabled:opacity-45">{q}</button>)}
    </div>
    <div className="mb-3"><Segmented label="Mode" value={planner} onChange={setPlanner} size="sm"
      options={[{ value: "rules", label: "Free · no AI" }, { value: "model", label: "Add an AI report · paid" }]}/></div>
    {planner === "model" && <div className="mb-3"><AccessCodeField status={pub}/></div>}
    <Notice className="mb-8">{planner === "rules"
      ? "Free mode: Gist picks the measure and dates with fixed rules, runs the calculations, and writes the answer from templates. No AI, no cost."
      : "With an AI report: an AI model plans the steps and writes an extra report (two paid calls, about $0.002). Gist checks both before showing them, and still writes its own answer from the numbers. It works only when the server has paid AI switched on; otherwise use free mode or open a saved AI run from the list."}
      {" "}“Last month” means November 2025, because the data ends on Dec 15, 2025. Product-events data is synthetic.</Notice>

    <div className="grid gap-10 xl:grid-cols-[minmax(0,1fr)_18rem]">
      <div aria-live="polite">
        {error ? <ErrorState title={failed.kind === "open" ? "Couldn’t open that saved investigation" : "The investigation didn’t run"} message={error}
            retry={() => failed.kind === "open" ? open(failed.id) : submit(question)}/>
          : busy && !run ? <Loading label="Running the calculations…" rows={6}/>
          : run ? <div className={cx(busy && "opacity-60")}><Report run={run}/></div>
          : <p className="text-sm text-ink-2">Pick an example, open a saved run on the right, or ask your own question.</p>}
      </div>
      <aside aria-label="Saved investigations">
        <h2 className="text-sm font-semibold text-ink">Saved investigations</h2>
        {history && <p className={cx("mt-1 flex items-center gap-1.5 text-2xs", history.audit.ok ? "text-positive" : "text-signal")}
          title="Each saved run includes a fingerprint of the one before it, so any later edit would break the chain and show here.">
          {history.audit.ok ? <ShieldCheck size={13}/> : <ShieldAlert size={13}/>}
          {history.audit.ok ? `Unchanged since saved: all ${history.audit.entries} runs verified` : `Tamper check failed at ${history.audit.first_bad}`}</p>}
        {historyError ? <p className="mt-2 text-xs text-signal">{historyError}</p>
          : !history ? <Loading label="Loading saved runs…" rows={3}/>
          : history.investigations.length === 0 ? <p className="mt-2 text-xs text-ink-3">None yet. Run one to see it here.</p>
          : <ul className="mt-3 space-y-1">{history.investigations.map(h => <li key={h.id}>
            <button type="button" onClick={() => open(h.id)} className={cx("w-full rounded px-2 py-1.5 text-left transition-colors duration-fast hover:bg-sunken", run?.id === h.id && "bg-sunken")}>
              <span className="line-clamp-2 text-xs text-ink">{h.question}</span>
              <Meta items={[h.status !== "completed" && <Status key="s" tone={runTone(h.status)}>{RUN_STATUS[h.status] ?? h.status}</Status>,
                h.has_report ? <Tag key="ai" tone="accent">with AI report</Tag> : h.planner === "rules" ? "free" : "AI report not shown",
                new Date(h.created_at).toLocaleString("en-US", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })]}/>
            </button></li>)}</ul>}
      </aside>
    </div>
  </>;
}
