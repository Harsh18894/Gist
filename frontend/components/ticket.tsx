import { cx } from "./ui";

/** Ticket subjects in Pulse are "Customer request 043: " plus the first 55 characters of the customer's first sentence.
 *  Drop the generic prefix and mark a subject the source cut off, so the title doesn't read as a finished sentence. */
export function ticketTitle(subject: string): string {
  const m = subject.match(/^Customer request \d+:\s*(.*)$/);
  const raw = m ? m[1] : subject, rest = raw.trim();
  return raw.length >= 55 && !/[.?!]$/.test(rest) ? `${rest}…` : rest;
}

type Turn = { who: "Customer" | "Support"; text: string };

/** Split a ticket's text at its own "Customer:" / "Support:" markers. The words are not changed. */
export function ticketTurns(text: string): Turn[] {
  return text.split(/\n\s*\n/).map(block => {
    const m = block.match(/^(Customer|Support)(?: follow-up)?:\s*([\s\S]*)$/);
    return m ? { who: m[1] as Turn["who"], text: m[2].trim() } : null;
  }).filter((t): t is Turn => Boolean(t && t.text));
}

/** A ticket laid out as a conversation, with a one-line quick read built from its own sentences, and the original text. */
export function TicketText({ text, status, className }: { text: string; status?: string; className?: string }) {
  const turns = ticketTurns(text);
  if (turns.length < 2) return <p className={cx("voice max-w-prose whitespace-pre-wrap text-[0.975rem] leading-7", className)}>{text}</p>;
  const first = turns.find(t => t.who === "Customer");
  const last = [...turns].reverse().find(t => t.who === "Support");
  const sentence = (s: string) => s.split(/(?<=[.?!])\s/)[0];
  return <div className={cx("max-w-prose", className)}>
    <p className="rounded bg-sunken px-3 py-2 text-xs leading-5 text-ink-2"><span className="font-semibold text-ink">Quick read · </span>
      {turns.length} messages{status ? `, status ${status.toLowerCase()}` : ""}. The customer opened with “{first ? sentence(first.text) : ""}”{last && <> Support’s latest reply: “{sentence(last.text)}”</>}
      <span className="block text-2xs text-ink-3">Gist’s layout of the ticket’s own sentences; nothing is reworded.</span></p>
    <ol className="mt-3 space-y-3">{turns.map((t, i) => <li key={i} className="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-x-3">
      <span className={cx("text-2xs font-semibold uppercase tracking-wide", t.who === "Customer" ? "text-accent" : "text-ink-3")}>{t.who}</span>
      <p className={cx("text-[0.975rem] leading-7", t.who === "Customer" ? "voice" : "text-ink-2")}>{t.text}</p></li>)}</ol>
    <details className="mt-3"><summary className="cursor-pointer text-2xs font-medium text-ink-3">Original text, word for word</summary>
      <p className="voice mt-2 whitespace-pre-wrap text-sm leading-6 text-ink-2">{text}</p></details>
  </div>;
}
