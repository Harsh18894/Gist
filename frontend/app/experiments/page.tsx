"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ArrowRight, ChevronDown, TriangleAlert } from "lucide-react";
import { apiGet, areas, Experiment, ExperimentList, ExperimentStatus } from "@/lib/api";
import { ErrorState, Loading } from "@/components/states";
import { buttonClass, cx, EmptyState, Id, Meta, PageAnswer, PageHeader, SearchField, Select, Status, Working } from "@/components/ui";

const STATUS: Record<ExperimentStatus, { label: string; tone: "accent" | "caution" | "neutral" }> = {
  draft: { label: "Not tested yet", tone: "accent" }, failed_checks: { label: "AI draft held back", tone: "caution" },
  stale: { label: "Draft out of date", tone: "caution" }, not_generated: { label: "No idea drafted yet", tone: "neutral" },
};

/** Plain names for the test designs (the stored type is shown beside it in the full plan). */
const DESIGN: Record<string, string> = { "A/B test": "Split test: half of users see the change", "Staged rollout with holdout": "Gradual rollout, with a group kept on today’s version",
  "Usability study": "Watch people try a prototype", "Fake-door test": "Offer it before building it, and count who asks", "Customer interviews": "Customer interviews" };
const design = (type: string) => DESIGN[type] ?? type;

function List({ title, items }: { title: string; items: string[] }) {
  return <div><h4 className="eyebrow">{title}</h4>
    <ul className="mt-2 list-disc space-y-1 pl-4 text-sm leading-6 text-ink-2 marker:text-ink-3">{items.map(i => <li key={i}>{i}</li>)}</ul></div>;
}
function Item({ title, children }: { title: string; children: React.ReactNode }) {
  return <div><h4 className="eyebrow">{title}</h4><div className="mt-1.5 text-sm leading-6 text-ink">{children}</div></div>;
}

function Card({ e }: { e: Experiment }) {
  const [open, setOpen] = useState(false);
  const s = e.suggestion;
  const panelId = `${e.opportunity_id}-plan`;
  return <article id={`exp-${e.opportunity_id}`} className="scroll-mt-6 overflow-hidden rounded-lg border border-line bg-surface" aria-labelledby={`${e.opportunity_id}-title`}>
    <div className="px-5 pt-5 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Meta items={[e.priority_rank ? `#${e.priority_rank} in Priorities` : null, e.area]}/>
        <Status tone={STATUS[e.status].tone}>{STATUS[e.status].label}</Status>
      </div>
      <h3 id={`${e.opportunity_id}-title`} className="mt-2 text-base font-semibold leading-6">{e.name}</h3>
      <p className="mt-1 text-sm leading-6 text-ink-2">{e.facts.problem_statement}</p>
    </div>

    {s ? <section className="px-5 pb-5 pt-4 sm:px-6" aria-label="AI-drafted test idea">
      <div className="border-l-2 border-dashed border-accent/50 pl-4">
        <p className="mb-3"><span className="rounded-[3px] border border-dashed border-accent/60 px-1.5 py-0.5 text-2xs font-medium text-accent">AI draft · not validated</span></p>
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2"><Item title="What to try">{s.intervention}</Item></div>
          <Item title="It worked if this improves"><span className="font-medium">{s.primary_metric.name}</span></Item>
          <Item title="Must not get worse"><ul className="space-y-0.5">{s.guardrail_metrics.map(g => <li key={g.name}>{g.name}</li>)}</ul></Item>
          <div className="sm:col-span-2"><Item title="How to test it">{design(s.experiment_design.type)}</Item></div>
        </div>
      </div>
      <button type="button" onClick={() => setOpen(o => !o)} aria-expanded={open} aria-controls={panelId} className="mt-4 flex h-9 items-center gap-1.5 text-xs font-medium text-accent">
        <ChevronDown size={14} className={cx("transition-transform duration-fast", open && "rotate-180")} aria-hidden="true"/>{open ? "Hide the full test plan" : "Full test plan"}
      </button>
      {open && <div id={panelId} className="mt-3 grid gap-6 border-t border-line pt-5 animate-fade-in md:grid-cols-2">
        <div className="md:col-span-2"><Item title="What we expect to happen">{s.hypothesis}</Item></div>
        <Item title="Who would see it">{s.target_audience}</Item>
        <Item title="How the main number is measured">{s.primary_metric.definition}</Item>
        <div className="md:col-span-2"><Item title="Numbers that must not get worse, and why"><ul className="space-y-1">{s.guardrail_metrics.map(g => <li key={g.name}><span className="font-medium">{g.name}</span> <span className="text-ink-2">— {g.why}</span></li>)}</ul></Item></div>
        <div className="md:col-span-2"><Item title={`How to test it · ${s.experiment_design.type}`}>{s.experiment_design.description}
          <p className="mt-1 text-xs text-ink-3">Today’s number, how many people, how long and the expected change aren’t suggested. Set them from product analytics.</p></Item></div>
        <List title="Risks" items={s.risks}/>
        <List title="Assumptions to check first" items={s.assumptions_to_validate}/>
        <div className="md:col-span-2 rounded-md bg-sunken/70 px-4 py-3 text-xs leading-5 text-ink-2">
          <p className="font-medium text-ink">Facts from the records</p>
          <p className="mt-1">Customer groups: {e.facts.affected_segments_text}.</p>
          <p className="num">Last 90 days: {e.facts.baseline.records_last_90_days} records ({e.facts.baseline.records_prior_90_days} in the 90 days before) · {e.facts.baseline.linked_tickets} support tickets.</p>
          {e.facts.documents.length > 0 && <p>Related documents: {e.facts.documents.map(d => `${d.title} (${d.id})`).join(", ")}.</p>}
          <p className="mt-1 text-ink-3">{e.facts.baseline.note}</p>
          <p className="mt-1 text-ink-3"><Id>{e.opportunity_id}</Id> · {s.label}{e.generation && ` Model ${e.generation.model}, prompt ${e.generation.prompt_version}.`}</p>
        </div>
      </div>}
    </section> : <div className="px-5 pb-5 pt-4 sm:px-6"><p className="flex items-start gap-2 text-sm text-ink-2">
      <TriangleAlert size={15} className="mt-0.5 shrink-0 text-caution" aria-hidden="true"/>
      <span>{e.status === "failed_checks" ? <>Gist held back the AI’s draft because it failed an automatic check: {e.problems.join("; ")}.</>
        : e.status === "stale" ? "The evidence changed after this draft was made, so it is hidden until it is redrafted."
        : "No test idea has been drafted for this problem yet."}</span></p></div>}

    <div className="border-t border-line px-5 py-3 sm:px-6">
      <Link href={`/opportunities?open=${encodeURIComponent(e.opportunity_id)}`} className="link inline-flex items-center gap-1 text-xs">Read the feedback behind it<ArrowRight size={12}/></Link>
    </div>
  </article>;
}

export default function Experiments() {
  const [data, setData] = useState<ExperimentList | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [area, setArea] = useState("");
  const [status, setStatus] = useState("");
  const [designFilter, setDesign] = useState("");
  const [filter, setFilter] = useState("");
  const reload = useCallback(() => setAttempt(n => n + 1), []);

  useEffect(() => {
    const controller = new AbortController();
    apiGet<ExperimentList>("/api/experiments", controller.signal).then(r => { setData(r); setError(""); })
      .catch(e => { if (e.name !== "AbortError") setError(e.message); });
    return () => controller.abort();
  }, [attempt]);

  const visible = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    return (data?.experiments ?? []).filter(e => (!area || e.area === area) && (!status || e.status === status)
      && (!designFilter || e.suggestion?.experiment_design.type === designFilter)
      && (!needle || JSON.stringify([e.name, e.facts.problem_statement, e.suggestion]).toLowerCase().includes(needle)))
      .sort((a, b) => (a.priority_rank ?? 1e6) - (b.priority_rank ?? 1e6) || a.opportunity_id.localeCompare(b.opportunity_id));
  }, [data, area, status, designFilter, filter]);
  const clear = () => { setArea(""); setStatus(""); setDesign(""); setFilter(""); };

  return <>
    <PageHeader title="Experiments"/>

    {error ? <ErrorState message={error} retry={() => { setError(""); reload(); }}/> : !data ? <Loading label="Loading experiments…" rows={8}/> : <>
      <PageAnswer answer={data.summary.answer} note={data.summary.note}
        items={data.summary.items.map(it => ({ key: it.id, title: it.name, text: it.text, href: `#exp-${it.id}` }))}
        action={data.summary.items[0] && <a href={`#exp-${data.summary.items[0].id}`} className={buttonClass("primary", "md")}>Review the idea for #1<ArrowRight size={15}/></a>}/>

      <div className="mb-5 grid gap-3 sm:grid-cols-3 lg:grid-cols-[minmax(0,1fr)_10rem_12rem_12rem]">
        <SearchField value={filter} onChange={setFilter} label="Filter experiments" placeholder="Filter by words" className="sm:col-span-3 lg:col-span-1"/>
        <Select aria-label="Product area" value={area} onChange={e => setArea(e.target.value)}><option value="">All areas</option>{areas.map(a => <option key={a}>{a}</option>)}</Select>
        <Select aria-label="How to test it" value={designFilter} onChange={e => setDesign(e.target.value)}><option value="">All ways to test</option>{data.design_types.map(d => <option key={d} value={d}>{design(d)}</option>)}</Select>
        <Select aria-label="Status" value={status} onChange={e => setStatus(e.target.value)}><option value="">All statuses</option>{(Object.keys(STATUS) as ExperimentStatus[]).map(k => <option key={k} value={k}>{STATUS[k].label}</option>)}</Select>
      </div>

      {visible.length === 0 ? <div className="rounded-lg border border-line bg-surface"><EmptyState title="No experiments match" action={<button type="button" onClick={clear} className="link text-sm">Clear filters</button>}>Remove a filter to see more.</EmptyState></div> :
        <div className="grid gap-5 xl:grid-cols-2">{visible.map(e => <Card key={e.opportunity_id} e={e}/>)}</div>}

      <Working>
        <p>{data.interpretation}</p>
        <p>{data.counts.draft} ideas to review, {data.counts.failed_checks} held back by checks{data.counts.stale ? `, ${data.counts.stale} out of date` : ""}{data.counts.not_generated ? `, ${data.counts.not_generated} not drafted` : ""}. Listed in the same order as Priorities. Prompt version {data.prompt_version}.</p>
        <p>Gist doesn’t run experiments or store their results.</p>
      </Working>
    </>}
  </>;
}
