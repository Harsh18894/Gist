"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ArrowRight, Check, ChevronRight, Minus } from "lucide-react";
import { apiGet, areas, OpportunityDetail, OpportunityList, OpportunitySummary } from "@/lib/api";
import { MonthBars } from "@/components/charts";
import { Dialog } from "@/components/dialog";
import { ErrorState, Loading } from "@/components/states";
import { buttonClass, Id, Meta, Notice, PageAnswer, PageHeader, SearchField, Select, sentimentTone, severityTone, Status, TrendMark, Working } from "@/components/ui";

const SORTS = {
  evidence: { label: "Most evidence", key: (o: OpportunitySummary) => o.frequency.records },
  tickets: { label: "Most support tickets", key: (o: OpportunitySummary) => o.evidence.linked_tickets },
  negative: { label: "Most negative", key: (o: OpportunitySummary) => o.severity_proxy.negative_share },
  recent: { label: "Most recent activity", key: (o: OpportunitySummary) => o.trend.recent_90_days },
} as const;
const CHECK_LABELS: Record<string, string> = { focus: "Mostly one product area", cohesion: "Records say much the same thing", corroboration: "A support ticket backs it up", evidence: "5 or more records" };
const pct = (value: number) => `${Math.round(value * 100)}%`;
/** Negative records out of all records about this problem, counted rather than shown as a share. */
const negative = (o: { sentiment: Record<string, number> }) => ({ n: o.sentiment.Negative ?? 0, of: Object.values(o.sentiment).reduce((a, b) => a + b, 0) });

function Checklist({ checks }: { checks: Record<string, boolean> }) {
  return <ul className="space-y-2.5 text-sm">{Object.entries(checks).map(([key, ok]) => <li key={key} className="flex items-start gap-2.5">
    <span className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-[3px] ${ok ? "bg-accent text-accent-ink" : "border border-line-strong text-ink-3"}`} aria-hidden="true">{ok ? <Check size={11} strokeWidth={3}/> : <Minus size={11}/>}</span>
    <span><span className={ok ? "text-ink" : "text-ink-2"}>{CHECK_LABELS[key] ?? key}</span> <span className="sr-only">{ok ? "met" : "not met"}</span>
      </span></li>)}</ul>;
}

function Dots({ points }: { points: number }) {
  return <span className="inline-flex items-center gap-1.5" title="Evidence checklist: mostly one product area, records say much the same thing, a support ticket backs it up, 5 or more records. Open it to see which are met.">
    <span className="inline-flex gap-0.5" aria-hidden="true">{[0, 1, 2, 3].map(i => <span key={i} className={`h-1.5 w-3 rounded-[1px] ${i < points ? "bg-accent" : "bg-line-strong"}`}/>)}</span>
    <span className="num">checklist {points} of 4</span></span>;
}

function Row({ o, onOpen }: { o: OpportunitySummary; onOpen: () => void }) {
  return <li>
    <button type="button" onClick={onOpen} className="group grid w-full gap-x-6 gap-y-3 px-4 py-4 text-left transition-colors duration-fast hover:bg-sunken/60 sm:px-5 md:grid-cols-[minmax(0,1fr)_auto]">
      <span className="min-w-0">
        <span className="block text-base font-medium leading-6 text-ink group-hover:text-accent">{o.name}</span>
        <q className="voice mt-0.5 line-clamp-2 block text-[0.975rem] leading-6 text-ink-2">{o.problem}</q>
        <Meta className="mt-1.5" items={[Object.keys(o.areas)[0], <TrendMark key="t" trend={o.trend.label} recent={o.trend.recent_90_days} prior={o.trend.prior_90_days}/>,
          <Dots key="d" points={o.confidence.points}/>, o.agreement && <span key="ag" className="text-caution">customers disagree</span>]}/>
      </span>
      <span className="flex items-center gap-5 md:justify-end">
        <dl className="num grid grid-cols-3 gap-5 text-right">
          <div><dt className="text-2xs text-ink-3">Records</dt><dd className="text-base font-medium leading-6 text-ink">{o.frequency.records}{o.frequency.also_mentioned_in ? <span className="text-xs font-normal text-ink-3"> +{o.frequency.also_mentioned_in}</span> : null}</dd></div>
          <div><dt className="text-2xs text-ink-3">Support tickets</dt><dd className="text-base font-medium leading-6 text-ink">{o.evidence.linked_tickets}</dd></div>
          <div><dt className="text-2xs text-ink-3">Negative</dt><dd className="text-base font-medium leading-6 text-ink">{negative(o).n}<span className="text-xs font-normal text-ink-3"> of {negative(o).of}</span></dd></div>
        </dl>
        <ChevronRight size={16} className="hidden text-ink-3 transition-transform duration-fast group-hover:translate-x-0.5 md:block" aria-hidden="true"/>
      </span>
    </button>
  </li>;
}

function Block({ title, children, className }: { title: string; children: React.ReactNode; className?: string }) {
  return <section className={className}><h3 className="eyebrow mb-2">{title}</h3>{children}</section>;
}

export default function Opportunities() {
  const [data, setData] = useState<OpportunityList | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [sort, setSort] = useState<keyof typeof SORTS>("evidence");
  const [area, setArea] = useState("");
  const [filter, setFilter] = useState("");
  const [detail, setDetail] = useState<OpportunityDetail | null>(null);
  const [opening, setOpening] = useState<OpportunitySummary | null>(null);
  const reload = useCallback(() => setAttempt(n => n + 1), []);
  const close = useCallback(() => { setDetail(null); setOpening(null); }, []);

  useEffect(() => {
    const controller = new AbortController();
    apiGet<OpportunityList>("/api/opportunities", controller.signal).then(r => { setData(r); setError(""); })
      .catch(e => { if (e.name !== "AbortError") setError(e.message); });
    return () => controller.abort();
  }, [attempt]);

  useEffect(() => {  // deep link from Priorities and Experiments: /opportunities?open=OPP-C01
    const id = new URLSearchParams(window.location.search).get("open");
    if (data && id) open(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data]);

  const visible = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    return (data?.opportunities ?? [])
      .filter(o => !area || Object.keys(o.areas)[0] === area)
      .filter(o => !needle || `${o.name} ${o.title} ${o.problem}`.toLowerCase().includes(needle))
      .sort((a, b) => SORTS[sort].key(b) - SORTS[sort].key(a) || a.id.localeCompare(b.id));
  }, [data, area, filter, sort]);

  const open = async (id: string) => {
    setOpening(data?.opportunities.find(o => o.id === id) ?? null);
    try { setDetail(await apiGet<OpportunityDetail>(`/api/opportunities/${encodeURIComponent(id)}`)); }
    catch (e) { setOpening(null); setError(e instanceof Error ? e.message : "Could not load the opportunity."); }
  };
  const linked = data ? data.total_tickets - data.unlinked_tickets : 0;

  return <>
    <PageHeader title="Opportunities"/>

    {error ? <ErrorState message={error} retry={() => { setError(""); reload(); }}/> : !data ? <Loading label="Building opportunities…" rows={8}/> : <>
      <PageAnswer answer={data.summary.answer} note={data.summary.note}
        items={data.summary.items.map(it => ({ key: it.id, title: it.name, text: it.text, onOpen: () => open(it.id) }))}
        action={<Link href="/priorities" className={buttonClass("primary", "md")}>Rank them in Priorities<ArrowRight size={15}/></Link>}/>

      <div className="mb-4 grid gap-3 sm:grid-cols-[minmax(0,1fr)_11rem_13rem]">
        <SearchField value={filter} onChange={setFilter} label="Filter opportunities" placeholder="Filter by words"/>
        <Select aria-label="Product area" value={area} onChange={e => setArea(e.target.value)}><option value="">All areas</option>{areas.map(a => <option key={a}>{a}</option>)}</Select>
        <Select aria-label="Sort by" value={sort} onChange={e => setSort(e.target.value as keyof typeof SORTS)}>{Object.entries(SORTS).map(([k, v]) => <option key={k} value={k}>Sort: {v.label}</option>)}</Select>
      </div>

      <div className="overflow-hidden rounded-lg border border-line bg-surface">
        {visible.length === 0 ? <p className="px-5 py-14 text-center text-sm text-ink-2">No opportunities match these filters.</p> :
          <ul className="divide-y divide-line">{visible.map(o => <Row key={o.id} o={o} onOpen={() => open(o.id)}/>)}</ul>}
      </div>

      <Working title="How Gist built these">
        <p>{data.interpretation}</p>
        <p>{data.opportunities.length} problems. {linked} of {data.total_tickets} support tickets are linked to one. {data.excluded_needs_triage.length} groups of vague reports are left out; see <Link href="/issues" className="link">Issues</Link>.</p>
        <p>Sorting arranges the evidence. It isn’t a priority order.</p>
        <p>Evidence checklist rules:</p>
        <ul className="list-disc pl-4">{data.confidence_rubric.map(r => <li key={r.check}><span className="text-ink">{CHECK_LABELS[r.check] ?? r.check}</span>: {r.rule}</li>)}</ul>
      </Working>
    </>}

    <Dialog open={Boolean(detail || opening)} onClose={close} size="lg"
      kicker={(detail ?? opening) && Object.keys((detail ?? opening)!.areas).join(", ")}
      title={(detail ?? opening)?.name}
      footer={detail && <div className="flex flex-wrap gap-2">
        <Link href="/priorities" className={buttonClass("primary", "sm")}>Rank in Priorities<ArrowRight size={14}/></Link>
        <Link href="/experiments" className={buttonClass("secondary", "sm")}>Ways to test a fix</Link></div>}>
      {!detail ? <Loading label="Loading evidence…" rows={6}/> : <div className="space-y-8">
        <q className="voice -mt-2 block text-[1.0625rem] leading-7">{detail.problem}</q>
        {detail.agreement && <Notice tone="caution" title="Customers disagree">{detail.agreement}</Notice>}
        <div className="grid gap-6 border-y border-line py-5 sm:grid-cols-3 sm:divide-x sm:divide-line [&>*]:sm:pl-6 [&>*:first-child]:sm:pl-0">
          <Block title="How often"><p className="num font-serif text-[1.75rem] leading-8">{detail.frequency.records}</p>
            <p className="mt-1 text-xs text-ink-2">records mainly about this{detail.evidence.also_mentioned_in ? `, plus ${detail.evidence.also_mentioned_in} that mention it in passing` : ""}</p></Block>
          <Block title="How negative"><p className="num font-serif text-[1.75rem] leading-8">{negative(detail).n} <span className="font-sans text-xs text-ink-3">of {negative(detail).of} records negative</span></p>
            <p className="mt-1 text-xs text-ink-2">Support tickets: {Object.entries(detail.severity_proxy.tickets_by_severity).map(([k, v]) => `${v} ${k.toLowerCase()} severity`).join(", ") || "none linked"}</p></Block>
          <Block title="Over time"><div className="mb-2"><TrendMark trend={detail.trend.label} recent={detail.trend.recent_90_days} prior={detail.trend.prior_90_days}/></div>
            <MonthBars months={detail.trend.months} counts={detail.trend.monthly_counts}/></Block>
        </div>

        <div className="grid gap-8 sm:grid-cols-2">
          <Block title="Who is affected"><ul className="divide-y divide-line text-sm">{Object.entries(detail.segments).map(([k, v]) => <li key={k} className="flex justify-between py-1.5"><span className="text-ink-2">{k}</span><span className="num font-medium">{v}</span></li>)}</ul></Block>
          <Block title={`Evidence checklist: ${detail.confidence.points} of 4`}><Checklist checks={detail.confidence.checks}/></Block>
        </div>

        <Block title="Customers in their own words">
          <ul className="space-y-3">{detail.quotes.map(q => <li key={q.id}><blockquote className="voice border-l-2 border-line-strong pl-4 text-[0.975rem] leading-6">{q.text}</blockquote><Id className="ml-4">{q.id}</Id></li>)}</ul>
        </Block>

        <Block title="Related product documents">
          {detail.product_context.length === 0 ? <p className="text-sm text-ink-2">None closely match this problem.</p> :
            <ul className="divide-y divide-line text-sm">{detail.product_context.map(d => <li key={d.id} className="py-2.5">
              <p className="text-ink">{d.title}</p><Meta className="mt-0.5" items={[d.kind.replace("_", " "), d.published, <Id key="id">{d.id}</Id>]}/>
              {d.kind === "release_note" && <p className="mt-1 text-xs text-ink-2">{d.records_before} records before this release, {d.records_after} on or after it. Timing only, not cause.</p>}</li>)}</ul>}
        </Block>

        <div className="grid gap-8 sm:grid-cols-2">
          <Block title="What Gist assumed"><ul className="list-disc space-y-1.5 pl-4 text-sm text-ink-2 marker:text-ink-3">{detail.assumptions.map(a => <li key={a}>{a}</li>)}</ul></Block>
          <Block title="What we don’t know yet"><ul className="list-disc space-y-1.5 pl-4 text-sm text-ink-2 marker:text-ink-3">{detail.unknowns.map(u => <li key={u}>{u}</li>)}</ul></Block>
        </div>

        <details className="group border-t border-line pt-4" open>
          <summary className="flex min-h-10 cursor-pointer list-none items-center gap-2 text-sm font-medium [&::-webkit-details-marker]:hidden"><ChevronRight size={14} className="text-ink-3 transition-transform group-open:rotate-90"/>Linked support tickets <span className="num text-ink-3">({detail.evidence.linked_tickets.length})</span></summary>
          {detail.evidence.linked_tickets.length === 0 ? <p className="mt-2 text-sm text-ink-2">None linked.</p> :
            <ul className="mt-1 divide-y divide-line text-sm">{detail.evidence.linked_tickets.map(t => <li key={t.id} className="py-2.5">
              <p className="text-ink">{t.subject}</p>
              <Meta className="mt-0.5" items={[<Id key="id">{t.id}</Id>, <Status key="s" tone={severityTone(t.severity)}>{t.severity}</Status>, t.status]}/></li>)}</ul>}
          <Link href="/tickets" className="link mt-2 inline-block text-xs">Open all support tickets</Link>
        </details>
        <details className="group border-t border-line pt-4">
          <summary className="flex min-h-10 cursor-pointer list-none items-center gap-2 text-sm font-medium [&::-webkit-details-marker]:hidden"><ChevronRight size={14} className="text-ink-3 transition-transform group-open:rotate-90"/>All supporting feedback <span className="num text-ink-3">({detail.evidence.feedback.length})</span></summary>
          <ul className="mt-1 divide-y divide-line">{detail.evidence.feedback.map(f => <li key={f.id} className="py-2.5"><p className="voice text-[0.975rem] leading-6">{f.text}</p>
            <Meta className="mt-0.5" items={[<Link key="id" href={`/evidence?q=${encodeURIComponent(f.id)}`} className="hover:underline" aria-label={`${f.id}: see where this record is used`}><Id>{f.id}</Id></Link>,
              f.sentiment && <Status key="s" tone={sentimentTone(f.sentiment)}>{f.sentiment}</Status>]}/></li>)}</ul>
        </details>
        <Working title="How Gist built this" className="mt-0">
          <p><Id>{detail.id}</Id>, from group <Id>{detail.sub_theme_id}</Id>. Named after the issue category recorded on most of its records.{detail.name.includes(" · group ") ? " Other groups share this topic; they are numbered largest first." : ""}</p>
          <p>Words the group shares: {detail.title}. {detail.evidence.distinct_wordings} different wordings. {pct(detail.frequency.share_of_feedback)} of all feedback.</p>
          <p>{detail.severity_proxy.note}</p>
          <ul className="list-disc pl-4">{detail.confidence_rubric.map(r => <li key={r.check}><span className="text-ink">{CHECK_LABELS[r.check] ?? r.check}</span>: {r.rule}</li>)}</ul>
          {detail.evidence.linked_tickets.length > 0 && <p>Ticket closeness to this problem (0 to 1): {detail.evidence.linked_tickets.map(t => `${t.id} ${t.similarity.toFixed(2)}`).join(", ")}.</p>}
        </Working>
      </div>}
    </Dialog>
  </>;
}
