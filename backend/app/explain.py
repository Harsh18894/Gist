"""Plain-English readings of Gist's results, written by fixed templates from saved numbers (no model call).

Investigation runs live in an append-only, hash-chained audit log, so their saved findings are never rewritten.
The API adds `explanation` when a run is read: the same numbers, worded for a first-time reader, in the order
a reader needs them (question → what changed → most likely explanation → supporting numbers → what is unknown).
Every sentence names the step whose result it comes from, and the saved wording stays available beside it.

Wording rules (shared with the rest of Gist):
- Name what is counted ("of new sign-ups"); a falling share is not necessarily fewer people.
- "The records show…" for measured facts; "One possible explanation is…" for anything not measured.
- Explain uncertainty in context (how many records, which groups were small), not with a bare badge.
"""
from __future__ import annotations

from datetime import date, timedelta

SMALL = 30            # the executor's small-sample threshold (records per group and period)

# Plain names for the metric catalogue in investigate/tools.py. `define` restates tools.METRICS faithfully;
# the exact stored definition is shown next to it.
METRICS: dict[str, dict] = {
    "signups": {"name": "sign-ups", "short": "sign-ups", "plural": True, "additive": True, "define": "Users who completed sign-up, counted by the day they signed up."},
    "activation_rate": {"name": "activation rate", "short": "activation", "of": "new sign-ups", "hit": "activated", "count": "people who activated",
                        "who": "who signed up",
                        "define": "A new user counts as activated if they create their first task within 7 days of signing up. "
                                  "The activation rate is the number of activated users divided by everyone who signed up in the same period."},
    "invite_acceptance_rate": {"name": "invite acceptance rate", "short": "invite acceptance", "of": "invitations", "hit": "were accepted",
                               "count": "invitations accepted",
                               "who": "who was invited",
                               "define": "The share of invitations that were accepted within 14 days of being sent."},
    "weekly_active_users": {"name": "active users", "short": "active users", "plural": True,
                            "define": "Distinct users who started at least one session in the period."},
    "crm_sync_failure_rate": {"name": "CRM sync failure rate", "short": "CRM sync failures", "of": "CRM sync runs", "hit": "failed", "count": "failed sync runs",
                              "who": "which accounts ran syncs",
                              "define": "The share of CRM sync runs that ended with the status 'failed'."},
    "alert_delay_p50_minutes": {"name": "typical critical-alert delay", "short": "alert delay",
                                "define": "The median time from a critical alert being raised to it being delivered: half of alerts arrived faster than this."},
    "alert_delayed_share": {"name": "share of late critical alerts", "short": "late alerts", "of": "critical alerts",
                            "hit": "arrived more than 15 minutes late", "count": "late alerts", "who": "whose alerts were counted",
                            "define": "The share of critical alerts delivered more than 15 minutes after they were raised."},
    "dashboard_load_p50_ms": {"name": "typical dashboard load time", "short": "dashboard load time",
                              "define": "The median time for the portfolio dashboard to load: half of views were faster than this."},
    "digest_emails_per_user_week": {"name": "digest emails per user per week", "short": "digest emails", "plural": True,
                                    "define": "The average number of digest emails each active team user received per week."},
    "template_uses": {"name": "template uses", "short": "template uses", "plural": True, "additive": True, "define": "Times a shared template was used."},
    "template_duplicate_denials": {"name": "blocked template copies", "short": "blocked template copies", "plural": True, "additive": True,
                                   "define": "Times someone tried to duplicate a template and was blocked by permissions."},
    "event_volume": {"name": "recorded events", "short": "recorded events", "plural": True, "additive": True,
                     "define": "Every event Gist recorded. A sudden drop usually means tracking data is missing, not that people stopped using the product."},
}
DIMENSIONS = {"segment": ("customer group", "customer groups"), "channel": ("sign-up channel", "sign-up channels"),
              "role": ("user role", "user roles"), "workspace_size": ("workspace size", "workspace sizes")}
CHECKS = {"mostly_mix": "Mostly a change in the mix of groups", "small_sample": "Some groups are small",
          "tracking_gap": "Possible missing data", "incomplete_cohort": "Latest sign-ups still counting",
          "plan_rejected": "Plan rejected before running", "unaligned_feedback": "Feedback from a different dataset"}
EXPLANATION_TYPES = {"product_change": "A product change", "segment_mix": "A change in the mix of customers (who signed up or was measured), not in behaviour",
                     "data_quality": "Missing or incomplete data", "volume_or_seasonality": "Fewer events, same rates (volume or season)",
                     "unclear": "Unclear"}
# Terms that saved AI reports use verbatim; shown as a glossary beside them, never edited into the saved text.
GLOSSARY = {
    **{key: f"{m['name'].capitalize()}. {m['define']}" for key, m in METRICS.items()},
    "segment mix": "Which customer groups the people counted came from. A mix shift changes the overall rate even if no group's own rate changes.",
    "channel mix": "Which sign-up channels new users came through.",
    "mix effect": "How much of the change comes from the groups' sizes changing, holding each group's own rate fixed.",
    "rate effect": "How much of the change comes from rates changing inside each group, holding the group sizes fixed.",
    "mostly_mix": CHECKS["mostly_mix"] + ": the mix effect is larger than the change within groups.",
    "paid_campaign": "The paid campaign sign-up channel.",
    "decomposition": "Gist's split of a change into a mix part and a within-group part (the two add up to the total).",
    "points": "Percentage points: the plain difference between two percentages (58.2% → 51.2% is 7.1 points, rounded).",
}


# ---------------------------------------------------------------- formatting helpers

def group_name(dim: str, group: str) -> str:
    g = str(group).replace("_", " ")
    if dim == "segment":
        return f"{g} accounts"
    if dim == "channel":
        return {"invite": "invited users", "organic": "organic sign-ups", "paid campaign": "the paid campaign",
                "partner": "partner referrals", "sales": "sales-led sign-ups"}.get(g, g)
    if dim == "role":
        return f"{g}s"
    if dim == "workspace_size":
        return f"{g} workspaces"
    return g


def table_name(dim: str, group: str) -> str:
    """A group's name as a table cell."""
    if dim == "channel":
        return {"invite": "Invited by a teammate", "organic": "Organic", "paid_campaign": "Paid campaign",
                "partner": "Partner referral", "sales": "Sales-led"}.get(group, str(group).replace("_", " ").capitalize())
    return str(group).replace("_", " ").capitalize() if dim != "segment" else str(group)


def _share(value: float | None, digits: int = 1) -> str:
    return "no data" if value is None else f"{value * 100:.{digits}f}%"


def _pct0(value: float | None) -> str:
    return "no data" if value is None else f"{value * 100:.0f}%"


def _value(metric: str, value) -> str:
    if value is None:
        return "no data"
    if metric in METRICS and "of" in METRICS[metric]:
        return _share(value)
    if metric == "dashboard_load_p50_ms":
        return f"{value:,.0f} ms"
    if metric == "alert_delay_p50_minutes":
        return f"{value:,.1f} minutes"
    if isinstance(value, float):
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    return f"{value:,}"


def _points(delta: float) -> str:
    """Rounded to the nearest point: shown rates are rounded to 0.1, so a precise gap (7.05) would read as a sum error."""
    p = abs(delta) * 100
    return f"about {p:.0f} percentage point{'s' if round(p) != 1 else ''}" if p >= 1 else f"{p:.1f} percentage points"


def period(lo: str, hi: str) -> str:
    """'October 2025', 'July–September 2025', or 'Jul 3 – Sep 30, 2025'."""
    a, b = date.fromisoformat(lo), date.fromisoformat(hi)
    whole = a.day == 1 and (b + timedelta(days=1)).day == 1
    if whole and a.year == b.year:
        if (a.year, a.month) == (b.year, b.month):
            return a.strftime("%B %Y")
        return f"{a.strftime('%B')}–{b.strftime('%B %Y')}"
    if a.year == b.year:
        return f"{a.strftime('%b')} {a.day} – {b.strftime('%b')} {b.day}, {b.year}"
    return f"{a.isoformat()} to {b.isoformat()}"


def _months(lo: str, hi: str) -> float:
    a, b = date.fromisoformat(lo), date.fromisoformat(hi)
    if a.day == 1 and (b + timedelta(days=1)).day == 1:
        return (b.year - a.year) * 12 + b.month - a.month + 1
    return ((b - a).days + 1) / (365.25 / 12)


def _direction(delta: float, up: str = "rose", down: str = "fell", flat: str = "stayed about the same") -> str:
    return up if delta > 0.0005 else down if delta < -0.0005 else flat


def _list(items: list[str], last: str = "and") -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + f" {last} " + items[-1] if items else ""


def step_label(tool: str, args: dict) -> str:
    """What a reader opens when they follow an evidence link."""
    metric = METRICS.get(args.get("metric", ""), {}).get("short", str(args.get("metric", "")).replace("_", " "))
    if tool == "compare_periods":
        return f"See {metric} by {DIMENSIONS.get(args.get('by', 'segment'), (args.get('by'),))[0]}"
    if tool == "metric_series":
        grain = "week by week" if args.get("grain") == "week" else "month by month"
        by = f" by {DIMENSIONS[args['by']][0]}" if args.get("by") in DIMENSIONS else ""
        return f"See {metric} {grain}{by}"
    return {"data_quality": "See the missing-data check", "releases": "See releases in this period",
            "search_feedback": "See matching customer feedback", "product_docs": "See related product documents"}.get(tool, f"See {tool.replace('_', ' ')}")


# ---------------------------------------------------------------- per-step plain readings and tables

def _compare_lines(r: dict) -> tuple[list[str], dict]:
    metric, dim = r["metric"], r["by"]
    m = METRICS.get(metric, {"name": metric, "short": metric})
    single, plural = DIMENSIONS.get(dim, (dim, dim))
    pa, pb = period(*r["period_a"]), period(*r["period_b"])
    a, b = r["overall"]["a"], r["overall"]["b"]
    lines = []
    if a["value"] is not None and b["value"] is not None:
        if "of" in m:
            lines.append(f"The records show the {m['name']} {_direction(b['value'] - a['value'])} from {_share(a['value'])} of "
                         f"{m['of']} in {pa} to {_share(b['value'])} in {pb} ({a['numerator']} of {a['denominator']}, then "
                         f"{b['numerator']} of {b['denominator']}).")
    if "of" not in m:
        text = _count_change(m, metric, r, a["value"], b["value"])[0]
        lines.append("The records show: " + text[:1].lower() + text[1:])
        if m.get("additive"):
            lines.append("The table shows totals for each period; the sentence above compares them per "
                         + _per(*r["period_a"], *r["period_b"])[0].split()[-1] + " because the periods differ in length.")
    d = r.get("decomposition")
    if d:
        lines.append(f"Gist split the change into two parts that add up to it: {d['mix_effect'] * 100:+.1f} points from the mix of "
                     f"{plural} changing, and {d['rate_effect'] * 100:+.1f} points from rates changing inside each {single}.")
    rows = []
    for g in r["groups"]:
        cells = [table_name(dim, g["group"])]
        for side, share in (("a", "share_a"), ("b", "share_b")):
            s = g[side]
            if "of" in m:
                cells += [_pct0(g[share]) + (f" ({s['n']})" if s["n"] else " (0)"),
                          f"{_share(s['value'])}" + (f" ({s['numerator']} of {s['denominator']})" if s.get("denominator") else "")]
            else:
                cells += [str(s["n"]), _value(metric, s["value"])]
        if min(g["a"]["n"], g["b"]["n"]) == 0:
            cells.append("none in one period")
        elif min(g["a"]["n"], g["b"]["n"]) < SMALL:
            cells.append(f"small (under {SMALL})")
        else:
            cells.append("")
        rows.append(cells)
    if "of" in m:
        columns = [single.capitalize(), f"Share of {m['of']}, {pa}", f"{m['name'].capitalize()}, {pa}",
                   f"Share of {m['of']}, {pb}", f"{m['name'].capitalize()}, {pb}", "Note"]
    else:
        columns = [single.capitalize(), f"Records, {pa}", f"{m['name'].capitalize()}, {pa}", f"Records, {pb}", f"{m['name'].capitalize()}, {pb}", "Note"]
    return lines, {"columns": columns, "rows": rows}


def _series_lines(r: dict) -> tuple[list[str], dict]:
    metric = r["metric"]
    m = METRICS.get(metric, {"name": metric})
    rows = [x for x in r["series"] if x["group"] == "all"] or r["series"]
    def bucket(x: str) -> str:
        return date.fromisoformat(x + "-01").strftime("%b %Y") if len(x) == 7 else f"week of {date.fromisoformat(x).strftime('%b %d')}"
    table = {"columns": ["Period", m["name"].capitalize(), "Records counted"],
             "rows": [[bucket(x["bucket"]), _value(metric, x["value"]), str(x.get("n", ""))] for x in rows]}
    line = f"The records show the {m['name']} for each {'month' if r.get('grain') == 'month' else 'week'} from " \
           f"{period(r['from_date'], r['to_date'])}."
    lines = [line]
    if r.get("note"):
        lines.append("Sign-ups or invitations from the last days of the data haven't had their full window yet, so the latest value may be too low.")
    return lines, table


def _quality_lines(r: dict) -> tuple[list[str], dict]:
    days = r["low_volume_days"]
    when = period(r["from_date"], r["to_date"])
    if not days:
        return [f"No day in {when} had unusually few recorded events, so missing tracking data is unlikely to explain this."], {}
    listed = _list([f"{date.fromisoformat(d['date']).strftime('%b %-d')} ({d['ratio'] * 100:.0f}% of the usual number)" for d in days])
    return [f"On {listed}, Gist recorded far fewer events than on the same weekday in the four weeks before. "
            "That usually means tracking data is missing, so metrics built from those days may be too low."], {
        "columns": ["Day", "Events recorded", "Usual for that weekday", "Share of usual"],
        "rows": [[d["date"], f"{d['events']:,}", f"about {d['expected_about']:,}", f"{d['ratio'] * 100:.0f}%"] for d in days]}


def _release_lines(r: dict) -> tuple[list[str], dict]:
    if not r["releases"]:
        return [f"No releases shipped in {period(r['from_date'], r['to_date'])}."], {}
    listed = "; ".join(f"“{x['title']}” ({x['id']}, {date.fromisoformat(x['released_on']).strftime('%b %-d, %Y')})" for x in r["releases"])
    return [f"Releases in this period: {listed}. A release close to a change is timing only; it isn't evidence that the release caused it."], {
        "columns": ["Release", "Title", "Shipped"], "rows": [[x["id"], x["title"], x["released_on"]] for x in r["releases"]]}


def _feedback_lines(r: dict) -> tuple[list[str], dict]:
    words = _list([f"“{t}”" for t in r["terms"]], "or")
    where = f" in {r['product_area']}" if r.get("product_area") else ""
    when = period(r["from_date"], r["to_date"])
    if not r["matches"]:
        return [f"No customer feedback{where} mentioned {words} in {when}, so customers' own words don't help explain this."], {}
    lines = [f"{r['matches']} feedback record{'s' if r['matches'] != 1 else ''}{where} {'mention' if r['matches'] != 1 else 'mentions'} {words} in {when}"
             + (f" ({_pct0(r['negative_share'])} negative)." if r.get("negative_share") is not None else ".")
             + " They show what customers experienced, not why the number moved."]
    return lines, {"columns": ["Record", "Date", "Customer group", "What the customer wrote (verbatim)"],
                   "rows": [[q["id"], q["date"], q.get("segment", ""), q["text"]] for q in r.get("quotes", [])]}


def _docs_lines(r: dict) -> tuple[list[str], dict]:
    if not r["documents"]:
        return ["No product documents were found for this period."], {}
    return [f"{len(r['documents'])} product document{'s' if len(r['documents']) != 1 else ''} describe what the team planned or shipped. "
            "They show intent, not what happened to the metric."], {
        "columns": ["Document", "Title", "Published"], "rows": [[d["id"], d["title"], d["published"]] for d in r["documents"]]}


READERS = {"compare_periods": _compare_lines, "metric_series": _series_lines, "data_quality": _quality_lines,
           "releases": _release_lines, "search_feedback": _feedback_lines, "product_docs": _docs_lines}


# ---------------------------------------------------------------- the five-part answer

def _main_metric(run: dict) -> str | None:
    results = run.get("results") or {}
    for tool in ("compare_periods", "metric_series"):
        for t in run.get("trace", []):
            if t["tool"] == tool and t["step"] in results:
                return results[t["step"]]["metric"]
    return None


def _rest_rate(r: dict, g: dict) -> float | None:
    b = r["overall"]["b"]
    den = b.get("denominator", 0) - (g["b"].get("denominator") or 0)
    return (b.get("numerator", 0) - (g["b"].get("numerator") or 0)) / den if den > 0 else None


def _the(m: dict) -> str:
    return "" if m.get("plural") else "the "


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def _signed(x: float) -> str:
    """'+2.1' / '−9.2' points; never '−0.0'."""
    v = round(x * 100, 1)
    return "0.0" if v == 0 else f"{v:+.1f}"


def _per(lo: str, hi: str, other_lo: str, other_hi: str) -> tuple[str, float, float]:
    """Unit and divisors that make totals over periods of different length comparable."""
    days = lambda a, b: (date.fromisoformat(b) - date.fromisoformat(a)).days + 1
    shortest = min(days(lo, hi), days(other_lo, other_hi))
    if shortest >= 28:
        return "a month", _months(lo, hi), _months(other_lo, other_hi)
    if shortest >= 7:
        return "a week", days(lo, hi) / 7, days(other_lo, other_hi) / 7
    return "a day", float(days(lo, hi)), float(days(other_lo, other_hi))


def _count_change(m: dict, metric: str, r: dict, a_val, b_val) -> tuple[str, float | None]:
    """Text for a non-rate measure. Totals (sign-ups, uses) are compared per month/week so unequal periods compare fairly."""
    pa, pb = period(*r["period_a"]), period(*r["period_b"])
    a_val, b_val = a_val or 0, b_val or 0
    if m.get("additive"):
        unit, da, db = _per(*r["period_a"], *r["period_b"])
        if da == db:
            a_txt, b_txt, a_n, b_n = f"{a_val:,}", f"{b_val:,}", a_val, b_val
        else:
            a_n, b_n = a_val / da, b_val / db
            a_txt = f"{a_n:,.0f}" if da == 1 else f"about {a_n:,.0f} {unit}"
            b_txt = f"{b_n:,.0f}" if db == 1 else f"about {b_n:,.0f} {unit}"
    else:
        a_n, b_n = a_val, b_val
        a_txt, b_txt = _value(metric, a_val), _value(metric, b_val)
    if not a_n:
        return f"There were no {m['name']} in {pa}; in {pb} there were {b_txt}.", None
    rel = (b_n - a_n) / a_n
    if abs(rel) < 0.03:
        return f"{_cap(_the(m) + m['name'])} barely changed: {a_txt} in {pa}, {b_txt} in {pb}.", rel
    return f"{_cap(_the(m) + m['name'])} {_direction(rel)} from {a_txt} in {pa} to {b_txt} in {pb} ({rel * 100:+.0f}%).", rel


def _check_text(check: dict, results: dict) -> str:
    """A saved check message, reworded from the step's own result (the saved message stays in the audit log)."""
    r = results.get(check.get("step") or "", {})
    by = DIMENSIONS.get(r.get("by", ""), ("group", "groups"))
    if check["kind"] == "mostly_mix" and r.get("decomposition"):
        return (f"Most of this change comes from the mix of {by[1]} changing ({_signed(r['decomposition']['mix_effect'])} points), "
                f"not from rates within them ({_signed(r['decomposition']['rate_effect'])} points).")
    if check["kind"] == "small_sample" and r.get("groups"):
        m = METRICS.get(r.get("metric", ""), {})
        small = [table_name(r["by"], g["group"]) for g in r["groups"] if 0 < min(g["a"]["n"], g["b"]["n"]) < SMALL]
        empty = [table_name(r["by"], g["group"]) for g in r["groups"] if min(g["a"]["n"], g["b"]["n"]) == 0]
        parts = []
        if small:
            parts.append(f"{_list(small)}: fewer than {SMALL} {m.get('of', 'records')} in one period, so their rates can swing by chance")
        if empty:
            parts.append(f"{_list(empty)}: none in one period, so there is nothing to compare")
        return "; ".join(parts) + "."
    if check["kind"] == "tracking_gap":
        return "Some days in this window recorded far fewer events than usual. Numbers built from those days may be too low."
    if check["kind"] == "incomplete_cohort":
        return "The most recent sign-ups or invitations haven't had their full window yet, so the latest value may be too low."
    return check.get("message", "")


def _in_date_order(results: dict) -> tuple[dict, list[str]]:
    """Some early AI-planned runs compared the later period first ("a" = October, "b" = July–September). Read every
    comparison earlier → later so "rose" and "fell" mean what they say. Swapping the sides negates the split exactly
    (the mix/rate split is symmetric). Returns copies; the saved run is untouched."""
    out, swapped = {}, []
    for sid, r in results.items():
        pa, pb = r.get("period_a"), r.get("period_b")
        if r.get("tool") == "compare_periods" and pa and pb and pa[0] > pb[0]:
            flip = lambda side: {**side, "a": side["b"], "b": side["a"]}
            d = r.get("decomposition") or {}
            r = {**r, "period_a": pb, "period_b": pa, "overall": flip(r["overall"]),
                 "groups": [{**flip(g), "share_a": g.get("share_b"), "share_b": g.get("share_a")} for g in r.get("groups", [])],
                 "decomposition": {**d, **{k: -d[k] for k in ("total_change", "mix_effect", "rate_effect") if d.get(k) is not None}}}
            swapped.append(sid)
        out[sid] = r
    return out, swapped


def investigation(run: dict) -> dict:
    """The plain answer for one saved or fresh investigation run. Pure: reads the run, writes nothing."""
    plan = run.get("plan") or {}
    results, reversed_steps = _in_date_order(run.get("results") or {})
    trace = [t for t in run.get("trace", []) if t.get("status") == "ok" and t["step"] in results]
    window = plan.get("window") or {}
    steps = {}
    for t in run.get("trace", []):
        entry = {"label": step_label(t["tool"], t.get("args", {})), "tool": t["tool"], "status": t["status"]}
        if t["step"] in results:
            lines, table = READERS.get(t["tool"], lambda r: ([], {}))(results[t["step"]])
            entry.update({"lines": lines, "table": table or None, "definition": results[t["step"]].get("definition")})
        steps[t["step"]] = entry
    out = {"question": run.get("question"), "compared": None, "metric": None, "changed": None, "likely": None,
           "support": [], "ruled_out": [], "unknowns": [], "next_checks": [], "steps": steps,
           "checks": [{**c, "label": CHECKS.get(c["kind"], c["kind"].replace("_", " ")), "plain": _check_text(c, results)}
                      for c in run.get("checks", [])],
           "explanation_types": EXPLANATION_TYPES, "glossary": GLOSSARY}
    if window.get("from_date") and window.get("to_date"):
        target = period(window["from_date"], window["to_date"])
        base = window.get("baseline")
        out["compared"] = f"Compared {target} with {period(*base)}." if base else f"Looked at {target}."
        if reversed_steps:
            out["compared"] += (" This saved run listed the later period first; Gist reads it in date order, earlier to later."
                                " The raw output under each step keeps the original order.")
    if run.get("status") == "rejected":
        out["changed"] = {"text": "Gist didn't run this investigation: its plan failed the safety checks before any data was read.", "steps": []}
        out["unknowns"] = ["Everything: no data was read. The reasons are listed below."]
        return out
    metric = _main_metric(run)
    question = (run.get("question") or "").lower()
    if metric is None or (metric == "event_volume" and not any(w in question for w in ("event", "tracking", "volume", "activity"))):
        out["changed"] = {"text": "Gist doesn't track the measure this question asks about, so it can't answer it. It ran a general "
                                  "health check of the data instead (recorded events, missing data and releases).", "steps": []}
        if window.get("from_date") and window.get("to_date"):
            out["compared"] = f"Checked the data for {period(window['from_date'], window['to_date'])}."
        out["unknowns"] = ["The answer to the question as asked: the product-events data has no measure for it."]
        out["next_checks"] = ["Ask about a measure Gist tracks: activation, invite acceptance, CRM sync failures, alert delays, "
                              "dashboard load time, digest emails, template use, sign-ups or active users."]
        return out
    m = METRICS.get(metric, {"name": metric.replace("_", " "), "short": metric.replace("_", " "), "define": ""})
    out["metric"] = {"key": metric, "name": m["name"], "define": m["define"],
                     "exact": next((results[t["step"]].get("definition") for t in trace if results[t["step"]].get("metric") == metric), None)}

    compares = [(t["step"], results[t["step"]]) for t in trace if t["tool"] == "compare_periods" and results[t["step"]]["metric"] == metric]
    others = [(t["step"], results[t["step"]]) for t in trace if t["tool"] == "compare_periods" and results[t["step"]]["metric"] != metric]
    quality = [(t["step"], results[t["step"]]) for t in trace if t["tool"] == "data_quality"]
    releases = [(t["step"], results[t["step"]]) for t in trace if t["tool"] == "releases"]
    feedback = [(t["step"], results[t["step"]]) for t in trace if t["tool"] == "search_feedback"]
    series = [(t["step"], results[t["step"]]) for t in trace if t["tool"] == "metric_series" and results[t["step"]]["metric"] == metric]
    gaps = [(s, d) for s, d in quality if d["low_volume_days"]]
    is_rate = "of" in m
    of = m.get("of", "records")
    support, unknowns, nexts = out["support"], out["unknowns"], out["next_checks"]

    # 1. What changed
    total = None
    if compares:
        sid, r = compares[0]
        a, b = r["overall"]["a"], r["overall"]["b"]
        pa, pb = period(*r["period_a"]), period(*r["period_b"])
        if is_rate and a["value"] is not None and b["value"] is not None:
            total = b["value"] - a["value"]
            lead = {"fell": "A smaller share of", "rose": "A larger share of"}.get(_direction(total), "About the same share of")
            text = (f"{lead} {of} {m['hit']} in {pb} than in {pa}: {_share(b['value'])} compared with {_share(a['value'])}"
                    f" ({'down' if total < 0 else 'up'} {_points(total)}).")
            hits_a, hits_b = a["numerator"] / _months(*r["period_a"]), b["numerator"] / _months(*r["period_b"])
            dens_a = a["denominator"] / _months(*r["period_a"])
            count_dir = (hits_b > hits_a * 1.05) - (hits_b < hits_a * 0.95)
            if count_dir and (count_dir > 0) != (total > 0) and abs(total) > 0.005 and min(_months(*r["period_a"]), _months(*r["period_b"])) >= 0.9:
                text += (f" The number of {m['count']} did not {'fall' if total < 0 else 'rise'}: {b['numerator']} in {pb}, compared with about "
                         f"{hits_a:,.0f} a month in {pa}. The share {_direction(total)} because {of} "
                         f"{'grew faster' if total < 0 else 'shrank faster'} ({b['denominator']} in {pb}, about {dens_a:,.0f} a month before).")
            out["changed"] = {"text": text, "steps": [sid]}
            support.append({"text": f"{_cap(m['name'])}: {a['numerator']:,} of {a['denominator']:,} {of} in {pa} ({_share(a['value'])}); "
                                    f"{b['numerator']:,} of {b['denominator']:,} in {pb} ({_share(b['value'])}).", "steps": [sid]})
        elif not is_rate:
            text, total = _count_change(m, metric, r, a["value"], b["value"])
            out["changed"] = {"text": text, "steps": [sid]}
    elif series:
        sid, r = series[0]
        totals: dict[str, float] = {}
        for x in r["series"]:
            if x["value"] is not None and (x["group"] == "all" or (m.get("additive") and r.get("by"))):
                totals[x["bucket"]] = totals.get(x["bucket"], 0) + x["value"]
        if len(totals) >= 3:
            buckets = sorted(totals)
            last, before = totals[buckets[-1]], [totals[b] for b in buckets[:-1]]
            avg = sum(before) / len(before)
            unit = "week" if r.get("grain") == "week" else "month"
            name = (f"the week of {date.fromisoformat(buckets[-1]).strftime('%b %-d')}" if unit == "week"
                    else date.fromisoformat(buckets[-1] + "-01").strftime("%B %Y"))
            rel = (last - avg) / avg if avg else 0
            how = "barely changed" if abs(rel) < 0.03 else f"{'rose' if rel > 0 else 'fell'} ({rel * 100:+.0f}%)"
            out["changed"] = {"text": f"{_cap(_the(m) + m['name'])} {how} in {name}: {_value(metric, round(last, 2))}, against an average of "
                                      f"{_value(metric, round(avg, 2))} a {unit} over the {len(before)} {unit}s before.", "steps": [sid]}
    if out["changed"] is None:
        out["changed"] = {"text": f"Gist couldn't measure {_the(m)}{m['name']} for this window.", "steps": []}

    # 2. Most likely explanation, with 3. its supporting numbers and 4/5. what is unknown and what to check next
    def clean(r: dict) -> bool:
        return all(min(g["a"]["n"], g["b"]["n"]) >= SMALL for g in r["groups"])

    decomposed = [(s, r) for s, r in compares if r.get("decomposition")]
    mix = [(s, r) for s, r in decomposed if abs(r["decomposition"]["mix_effect"]) > abs(r["decomposition"]["rate_effect"])
           and abs(r["decomposition"]["mix_effect"]) >= 0.02]
    if gaps and metric in ("weekly_active_users", "event_volume", "signups", "template_uses", "digest_emails_per_user_week"):
        s, d = gaps[0]
        days = _list([date.fromisoformat(x["date"]).strftime("%b %-d") for x in d["low_volume_days"]])
        out["likely"] = {"kind": "data_quality", "steps": [s] + [c[0] for c in compares[:1]],
                         "text": f"Part or all of this change may be missing data rather than a real change. On {days}, Gist recorded far "
                                 "fewer events than usual for those weekdays, which usually means tracking failed."}
        nexts.append(f"Re-check {_the(m)}{m['name']} with {days} left out.")
    elif decomposed and abs(total or 0) < 0.025:
        sid, r = decomposed[0]
        d = r["decomposition"]
        out["likely"] = {"kind": "small", "steps": [sid],
                         "text": f"This is a small change ({_points(total)}), and neither a change in {m.get('who', 'who was counted')} "
                                 f"({_signed(d['mix_effect'])} points) nor a change within {DIMENSIONS.get(r['by'], (r['by'], r['by']))[1]} "
                                 f"({_signed(d['rate_effect'])} points) stands out. It may be ordinary month-to-month variation."}
        unknowns.append("Whether this is more than normal variation: Gist doesn't test for statistical significance.")
    elif mix:
        sid, r = sorted(mix, key=lambda x: (not clean(x[1]), -abs(x[1]["decomposition"]["mix_effect"])))[0]
        dim = r["by"]
        single, plural = DIMENSIONS.get(dim, (dim, dim))
        d = r["decomposition"]
        movers = [g for g in r["groups"] if g["share_a"] is not None and g["share_b"] is not None]
        grew = max(movers, key=lambda g: g["share_b"] - g["share_a"])
        shrank = min(movers, key=lambda g: g["share_b"] - g["share_a"])
        g = grew
        rest = _rest_rate(r, grew)
        pushes = rest is not None and grew["b"]["value"] is not None and ((grew["b"]["value"] < rest) == (total < 0))
        within = d["rate_effect"]
        text = (f"Most of the {'drop' if total < 0 else 'rise'} comes from a change in {m.get('who', 'who was counted')}. "
                f"Within each {single}, {m['short']} on balance "
                f"{'rose' if within > 0.0005 else 'fell' if within < -0.0005 else 'held steady'}"
                f"{' slightly' if 0.0005 < abs(within) < 0.03 else ''}.")
        if pushes:
            text += (f" A much larger share of {of} came from {group_name(dim, g['group'])}, a group with a "
                     f"{'lower' if total < 0 else 'higher'} {m['short']} rate than the other {plural}. "
                     f"{_cap(group_name(dim, g['group']))} went from {_pct0(g['share_a'])} to {_pct0(g['share_b'])} of {of}.")
            if g["a"]["value"] is not None and g["b"]["value"] is not None:
                own = g["b"]["value"] - g["a"]["value"]
                actually = " actually" if (own > 0) != (total > 0) and abs(own) > 0.005 else ""
                text += f" Their own {m['short']} rate{actually} {_direction(own)}, from {_share(g['a']['value'])} to {_share(g['b']['value'])}."
        else:
            g = shrank
            text += (f" {_cap(group_name(dim, grew['group']))} went from {_pct0(grew['share_a'])} to {_pct0(grew['share_b'])} "
                     f"of {of}, and {group_name(dim, shrank['group'])} from {_pct0(shrank['share_a'])} to {_pct0(shrank['share_b'])}.")
        out["likely"] = {"kind": "segment_mix", "steps": [sid], "text": text}
        support.append({"text": f"Gist splits the change into two parts that add up to it: {_signed(d['mix_effect'])} points from the "
                                f"changing mix of {plural}, and {_signed(d['rate_effect'])} points from rates changing inside each {single}.",
                        "steps": [sid]})
        if g["a"]["value"] is not None and g["b"]["value"] is not None:
            support.append({"text": f"{_cap(group_name(dim, g['group']))}: {_pct0(g['share_a'])} → {_pct0(g['share_b'])} of {of} "
                                    f"({g['a']['n']} → {g['b']['n']}); their {m['short']} rate {_share(g['a']['value'])} → {_share(g['b']['value'])}.",
                            "steps": [sid]})
        against = [x for x in r["groups"] if x is not g and x["a"]["value"] is not None and x["b"]["value"] is not None
                   and min(x["a"]["n"], x["b"]["n"]) >= SMALL and (x["b"]["value"] - x["a"]["value"]) * total > 0
                   and abs(x["b"]["value"] - x["a"]["value"]) >= 0.03]
        for x in against[:2]:
            support.append({"text": f"Not every group moved the same way: {group_name(dim, x['group'])} went from "
                                    f"{_share(x['a']['value'])} to {_share(x['b']['value'])} ({x['a']['n']} → {x['b']['n']} {of}).",
                            "steps": [sid], "against": True})
        unknowns.append(f"Why more {of} came from {group_name(dim, g['group'])}." if pushes else f"Why the mix of {plural} changed.")
        # A second breakdown can hint at why the mix changed. It is a possibility, never a finding.
        for s2, r2 in mix + decomposed:
            if s2 == sid or r2["by"] == dim:
                continue
            jump = max((x for x in r2["groups"] if x["share_a"] is not None and x["share_b"] is not None),
                       key=lambda x: x["share_b"] - x["share_a"], default=None)
            if jump and jump["share_b"] - jump["share_a"] >= 0.15:
                name = group_name(r2["by"], jump["group"])
                support.append({"text": f"By {DIMENSIONS.get(r2['by'], (r2['by'],))[0]}: {name} went from {_pct0(jump['share_a'])} to "
                                        f"{_pct0(jump['share_b'])} of {of}{' (none at all in the earlier period)' if jump['a']['n'] == 0 else ''}.",
                                "steps": [s2]})
                if pushes:
                    unknowns.append(f"One possible explanation is that {name} brought in many of the new {group_name(dim, g['group'])}. "
                                    "Gist hasn't checked how the two overlap.")
                    nexts.append(f"Compare {m['short']} by {single} and {DIMENSIONS.get(r2['by'], (r2['by'],))[0]} together, to see whether "
                                 f"the extra {group_name(dim, g['group'])} came through {name}.")
                break
        if not nexts:
            nexts.append(f"Track the share of {group_name(dim, g['group'])} month by month to see whether the shift continues.")
    elif decomposed:
        sid, r = decomposed[0]
        dim = r["by"]
        single, plural = DIMENSIONS.get(dim, (dim, dim))
        d = r["decomposition"]
        measured = [x for x in r["groups"] if x["a"]["value"] is not None and x["b"]["value"] is not None and min(x["a"]["n"], x["b"]["n"]) >= SMALL]
        text = (f"The change happened inside {plural}, not because of a change in {m.get('who', 'who was counted')}: "
                f"{_signed(d['rate_effect'])} points come from rates changing within each {single}, and {_signed(d['mix_effect'])} from the mix.")
        if measured:
            same = [x for x in measured if (x["b"]["value"] - x["a"]["value"]) * total > 0]
            x = max(measured, key=lambda x: abs(x["b"]["value"] - x["a"]["value"]))
            if len(measured) > 1:
                text += (f" {len(same)} of {len(measured)} {plural} large enough to compare moved the same way; the biggest change was among "
                         f"{group_name(dim, x['group'])}: {_share(x['a']['value'])} → {_share(x['b']['value'])}.")
            else:
                text += (f" Only {group_name(dim, x['group'])} had {SMALL} or more {of} in both periods: "
                         f"{_share(x['a']['value'])} → {_share(x['b']['value'])}.")
            nexts.append(f"Look at what changed for {group_name(dim, x['group'])} in this period: support tickets, feedback and releases in that area.")
        out["likely"] = {"kind": "within_groups", "steps": [sid], "text": text + " The measured numbers don't show why."}
        unknowns.append(f"Why {_the(m)}{m['name']} changed within {plural}. Gist measures patterns; it doesn't test causes.")
    elif compares:
        sid, r = compares[0]
        dim = r["by"]
        unit, da, db = _per(*r["period_a"], *r["period_b"]) if m.get("additive") else ("", 1, 1)
        def norm(g, side):
            v = g[side]["value"] or 0
            return v / (da if side == "a" else db)
        measured = [x for x in r["groups"] if min(x["a"]["n"], x["b"]["n"]) >= (SMALL if not m.get("additive") else 1)]
        text = "Gist can't split this kind of measure into causes."
        if measured:
            x = max(measured, key=lambda x: abs(norm(x, "b") - norm(x, "a")) / (abs(norm(x, "a")) or 1))
            text += " It can only show where the change was largest."
            if m.get("additive") and da != db:
                fa = f"{norm(x, 'a'):,.0f}" if da == 1 else f"about {norm(x, 'a'):,.0f} {unit}"
                fb = f"{norm(x, 'b'):,.0f}" if db == 1 else f"about {norm(x, 'b'):,.0f} {unit}"
                text += f" The biggest change was among {group_name(dim, x['group'])}: {fa} → {fb}."
            else:
                text += f" The biggest change was among {group_name(dim, x['group'])}: {_value(metric, x['a']['value'] or 0)} → {_value(metric, x['b']['value'] or 0)}."
        out["likely"] = {"kind": "unclear", "steps": [sid], "text": text}
        unknowns.append(f"Why {_the(m)}{m['name']} changed. Gist measures patterns; it doesn't test causes.")

    if out["likely"] is None and out["changed"]["steps"]:
        out["likely"] = {"kind": "none", "steps": [],
                         "text": "Gist's measurements don't point to a likely explanation for this. The checks below show what was ruled out."}

    # Related measures and data checks: what they rule out, or support.
    main = compares[0][1]["overall"] if compares else None
    for s, r in others:
        o = METRICS.get(r["metric"], {"name": r["metric"], "short": r["metric"]})
        a, b = r["overall"]["a"]["value"], r["overall"]["b"]["value"]
        if a is None or b is None or not main or main["a"]["value"] is None or main["b"]["value"] is None:
            continue
        same_way = (b - a) * (main["b"]["value"] - main["a"]["value"]) > 0
        if not same_way or abs(b - a) < 0.01:
            out["ruled_out"].append({"text": f"{_cap(_the(o) + o['name'])} {_direction(b - a)} ({_value(r['metric'], a)} → {_value(r['metric'], b)}"
                                             f"{' of ' + o['of'] if 'of' in o else ''}) instead of moving with it, so it is unlikely to explain this.",
                                     "steps": [s]})
        else:
            support.append({"text": f"The related {o['name']} also {_direction(b - a)}: {_value(r['metric'], a)} → {_value(r['metric'], b)}.", "steps": [s]})
    for s, d in quality:
        if not d["low_volume_days"]:
            out["ruled_out"].append({"text": f"Missing tracking data: no day in {period(d['from_date'], d['to_date'])} had unusually few events.", "steps": [s]})
        elif (out["likely"] or {}).get("kind") != "data_quality":
            unknowns.append("Whether missing tracking data on some days lowered these numbers (see the missing-data check).")
    for s, d in releases:
        if d["releases"]:
            titles = _list(["“" + x["title"] + "”" for x in d["releases"]])
            unknowns.append(f"Whether a release played a part. {titles} shipped in this period; the timing alone isn't evidence.")
            break
    for s, d in feedback:
        line = _feedback_lines(d)[0][0]
        if d["matches"]:
            support.append({"text": line, "steps": [s]})
        else:
            unknowns.append(line)
    for s, r in compares:
        empty = [group_name(r["by"], g["group"]) for g in r["groups"] if min(g["a"]["n"], g["b"]["n"]) == 0]
        small = [group_name(r["by"], g["group"]) for g in r["groups"] if 0 < min(g["a"]["n"], g["b"]["n"]) < SMALL]
        parts = []
        if small and (is_rate or not m.get("additive")):
            parts.append(f"{_list(small)} had fewer than {SMALL} {of} in one of the periods, so their figures can swing by chance")
        if empty:
            parts.append(f"{_list(empty)} had none at all in one period, so there is nothing to compare")
        if parts:
            unknowns.append(f"By {DIMENSIONS.get(r['by'], (r['by'],))[0]}: " + "; ".join(parts) + ".")
    for c in run.get("checks", []):
        if c["kind"] == "incomplete_cohort":
            unknowns.append("The most recent sign-ups or invitations haven't had their full window yet, so the latest numbers may be too low.")
    return out


def withheld_reason(report_block: dict | None) -> list[dict]:
    """For an AI report withheld by Gist's checks: the saved sentences that tripped the certainty check, quoted,
    and whether today's check (which ignores negated uses such as "does not prove") would still flag them."""
    if not report_block or report_block.get("report") or not report_block.get("raw"):
        return []
    import re
    from .investigate.model import CERTAINTY, _asserts_certainty
    raw = report_block["raw"]
    out: list[dict] = []
    for match in CERTAINTY.finditer(raw):
        start = max(raw.rfind(".", 0, match.start()), raw.rfind('"', 0, match.start())) + 1
        end = min([i for i in (raw.find(".", match.end()), raw.find('"', match.end())) if i != -1] or [len(raw)])
        sentence = re.sub(r"\s+", " ", raw[start:end]).strip()
        if sentence and sentence not in [o["text"] for o in out]:
            out.append({"text": sentence, "negated": not _asserts_certainty(sentence)})
    return out[:3]


# ---------------------------------------------------------------- feedback groups (Issues, Opportunities, Priorities, Experiments)

UNNAMED = {"Multiple issues", "Unclear"}


def group_title(members: list[dict]) -> str:
    """A plain name for a group of feedback, from the issue category and feature recorded on its main records.

    The clustering's own label is a list of distinctive words ("update / fine / routine"); this uses the labels the
    records already carry, so it names the problem the way the data does. It is a description, not a finding.
    """
    from collections import Counter
    primary = [m for m in members if m.get("membership", "primary") == "primary"] or members
    pairs = Counter((m.get("category"), m.get("feature")) for m in primary if m.get("category") not in UNNAMED)
    if pairs:
        (category, feature), n = pairs.most_common(1)[0]
        if n * 2 >= len(primary):
            return f"{category}: {feature}" if feature and feature != "unspecified" else str(category)
    features = Counter(m.get("feature") for m in primary if m.get("feature") and m.get("feature") != "unspecified")
    if features and features.most_common(1)[0][1] * 2 >= len(primary):
        return f"Mixed reports about {features.most_common(1)[0][0]}"
    return "Mixed or unclear reports"


def agreement(sentiment: dict[str, int]) -> str | None:
    """Say plainly when a group holds both positive and negative records, so a summary never hides disagreement."""
    neg, pos, mixed = sentiment.get("Negative", 0), sentiment.get("Positive", 0), sentiment.get("Mixed", 0)
    if not (neg and pos):
        return None
    parts = [f"{n} {label}" for n, label in ((neg, "negative"), (pos, "positive"), (mixed, "mixed")) if n]
    return f"Not everyone agrees: of these records, {_list(parts)}."


def trend_text(label: str, recent: int, prior: int) -> str:
    return f"{recent} in the last 90 days of data, {prior} in the 90 days before"


def _part_value(part: dict, card: dict) -> str:
    raw, key = part["raw"], part["part"]
    if key == "negative":
        return f"{raw * 100:.0f}% negative"
    if key == "evidence":
        return f"{round(raw * 4)} of 4 checks"
    if key == "support":
        return f"{sum(card['severity_proxy']['tickets_by_severity'].values())} tickets"
    return f"{raw} records"


def _describe_part(part: dict, card: dict) -> str:
    raw, key = part["raw"], part["part"]
    if key == "reach":
        return f"{raw} feedback records mainly about it"
    if key == "recent":
        return f"{raw} record{'s' if raw != 1 else ''} in the last 90 days of data"
    if key == "negative":
        return f"{raw * 100:.0f}% of its records negative"
    if key == "support":
        tickets = card["severity_proxy"]["tickets_by_severity"]
        n = sum(tickets.values())
        high = tickets.get("High", 0)
        return f"{n} linked support ticket{'s' if n != 1 else ''}" + (f", {high} of them high severity" if high else "") if n else "no linked support tickets"
    return f"{round(raw * 4)} of 4 evidence checks met"


def _compare_part(part: dict) -> str:
    if part["scaling"] != "rank":
        return ""
    what = "support pressure" if part["part"] == "support" else ""
    if part["score"] >= 99.5:
        return f" (the most {what + ' ' if what else ''}of any opportunity)"
    s = part["score"]  # mid-rank percentile among all opportunities; bands keep the wording honest about ties
    if what:
        return f" (more {what} than most)" if s >= 75 else " (around the middle)" if s >= 40 else " (less than most)"
    return " (more than most opportunities)" if s >= 75 else " (around the middle)" if s >= 40 else " (fewer than most opportunities)"


def _strongest(row: dict) -> list[dict]:
    return sorted([p for p in row["measured"] if p["weight"]], key=lambda p: -p["contribution"])[:2]


def priority_short(row: dict, card: dict) -> str:
    """The two things that lift an opportunity most, in plain counts (no score, no weights)."""
    return _cap("; ".join(_describe_part(p, card) + _compare_part(p) for p in _strongest(row))) + "."


def priority_reason(row: dict, card: dict, total: int, above: dict | None = None, above_card: dict | None = None) -> str:
    """Why an opportunity ranks where it does, from the score's own parts. Says which parts came from records and
    which depend on someone's estimate."""
    weighted = [p for p in row["measured"] if p["weight"]]
    strong = _strongest(row)
    weak = min(weighted, key=lambda p: p["score"]) if weighted else None
    text = f"Ranks {row['rank']} of {total}, with a score of {row['priority']:.1f} out of 100. "
    text += "Biggest contributors: " + "; ".join(_describe_part(p, card) + _compare_part(p) for p in strong) + "."
    if weak and weak not in strong and weak["score"] < 70:
        text += f" Held back by: {_describe_part(weak, card)}."
    if above and above_card:
        gaps = {p["part"]: a["contribution"] - p["contribution"] for p, a in zip(row["measured"], above["measured"])}
        key = max(gaps, key=gaps.get)
        if gaps[key] > 0.05:
            mine = next(p for p in row["measured"] if p["part"] == key)
            theirs = next(p for p in above["measured"] if p["part"] == key)
            text += (f" It sits below number {above['rank']} mainly on {mine['label'].lower()}: "
                     f"{_part_value(mine, card)} against {_part_value(theirs, above_card)}.")
    est = row["estimates"]
    if not est["strategic"] and not est["effort"]:
        text += " Nobody has entered strategic relevance or effort yet, so the whole score comes from the records."
    else:
        bits = []
        if est["strategic"]:
            bits.append(f"strategic relevance rated {est['strategic']} (×{est['strategic_multiplier']})")
        if est["effort"]:
            bits.append(f"effort estimated as {est['effort']}")
        text += f" Includes someone's estimate: {_list(bits)}."
    return text


# ---------------------------------------------------------------- page answers (Priorities, Issues, Opportunities, Experiments, Evaluation)
# Each page opens with {answer, items (at most 3), note}: one sentence, the top items with their counts, and the one
# caveat that changes what a reader should believe. Built from numbers the page already has; computed on read.

def priorities_summary(rows: list[dict]) -> dict:
    n = len(rows)
    if not n:
        return {"answer": "There are no problems to rank yet.", "items": [], "note": None}
    rated = sum(1 for r in rows if r["estimates"]["strategic"] or r["estimates"]["effort"])
    top = rows[0]
    why = "it has the strongest evidence" if not rated else "it ranks first"
    answer = f"Start with “{top['name']}”: {why} of the {n} problems customers raised."
    items = [{"id": r["opportunity_id"], "rank": r["rank"], "name": r["name"], "text": r["short"]} for r in rows[:3]]
    note = ("Nobody has rated importance or effort yet, so this order comes only from customer feedback." if not rated
            else f"{rated} of {n} problems include someone’s estimate of importance or effort. The rest are ranked on feedback alone.")
    return {"answer": answer, "items": items, "note": note}


TREND_WORDS = {"rising": "Getting worse", "falling": "Easing", "steady": "Steady", "new": "New"}


def _trend_line(sub: dict) -> str:
    return f"{TREND_WORDS.get(sub['trend'], 'Steady')}: {trend_text(sub['trend'], sub['recent_90_days'], sub['prior_90_days'])}."


def issues_summary(sub_themes: list[dict]) -> dict:
    """What customers complain about most, and whether it is getting worse, from group sizes and 90-day counts."""
    named = sorted((s for s in sub_themes if not s.get("needs_triage")), key=lambda s: (-s["size"], s["id"]))
    if not named:
        return {"answer": "No recurring problems were found in the feedback.", "items": [], "note": None}
    top, rising = named[0], [s for s in named if s["trend"] == "rising"]
    answer = (f"Customers complain most about “{top['name']}” ({top['size']} records). "
              f"{len(rising)} of {len(named)} problems are getting worse.")
    items = [{"id": s["id"], "name": s["name"], "text": f"{s['size']} records. {_trend_line(s)}"} for s in named[:3]]
    note = None
    fastest = max(rising, key=lambda s: (s["recent_90_days"] - s["prior_90_days"], s["size"]), default=None)
    if fastest and fastest not in named[:3]:
        note = f"Rising fastest: “{fastest['name']}”, {trend_text('rising', fastest['recent_90_days'], fastest['prior_90_days'])}."
    return {"answer": answer, "items": items, "note": note, "fastest_rising": fastest["id"] if note else None}


def opportunity_evidence(card: dict) -> str:
    """One line of counted evidence for an opportunity: records, negative records, support tickets, checklist."""
    rec, also = card["frequency"]["records"], card["frequency"].get("also_mentioned_in", 0)
    neg, total = card["sentiment"].get("Negative", 0), sum(card["sentiment"].values())
    tickets = card["severity_proxy"]["linked_tickets"]
    text = f"{rec} records" + (f" (+{also} in passing)" if also else "")
    text += f", {neg} of {total} negative, {tickets} support ticket{'s' if tickets != 1 else ''}."
    return text + f" Evidence checklist: {card['confidence']['points']} of 4."


def opportunities_summary(cards: list[dict]) -> dict:
    """Which problems have the most evidence, and what backs each. Says plainly that this is not a recommendation."""
    if not cards:
        return {"answer": "No recurring problems have enough evidence yet.", "items": [], "note": None}
    ordered = sorted(cards, key=lambda c: (-c["frequency"]["records"], c["id"]))
    solid = sum(1 for c in cards if c["confidence"]["points"] == 4)
    answer = (f"{solid} of {len(cards)} problems pass all 4 evidence checks. "
              f"The most reported is “{ordered[0]['name']}”.")
    items = [{"id": c["id"], "name": c["name"], "text": opportunity_evidence(c)} for c in ordered[:3]]
    return {"answer": answer, "items": items,
            "note": "This is the evidence, not a recommendation. Priorities ranks the problems; you decide what to fix."}


DESIGN_WORDS = {"A/B test": "Split test: half of users see the change", "Staged rollout with holdout": "Gradual rollout, with a group kept on today’s version",
                "Usability study": "Watch people try a prototype", "Fake-door test": "Offer it before building it, and count who asks",
                "Customer interviews": "Customer interviews"}


def experiments_summary(rows: list[dict]) -> dict:
    """How a fix could be tested, and what would show it worked: the top drafted ideas in priority order.
    Rows carry `priority_rank` (from Priorities). The ideas are AI drafts, so the note says they are not validated."""
    drafts = sorted((r for r in rows if r["status"] == "draft"), key=lambda r: (r.get("priority_rank") or 10**6, r["opportunity_id"]))
    held = sum(1 for r in rows if r["status"] in ("failed_checks", "stale"))
    if not drafts:
        return {"answer": "No test ideas are ready to review yet.", "items": [], "note": None}
    answer = f"{len(drafts)} ideas for testing a fix are ready to review. None has been run yet."
    items = []
    for r in drafts[:3]:
        s = r["suggestion"]
        design = s["experiment_design"]["type"]
        text = f"{DESIGN_WORDS.get(design, design)}. It worked if this improves: {s['primary_metric']['name'].lower()}."
        if s["guardrail_metrics"]:
            text += f" Must not get worse: {s['guardrail_metrics'][0]['name'].lower()}."
        items.append({"id": r["opportunity_id"], "name": r["name"], "text": text, "rank": r.get("priority_rank")})
    note = "Drafted by AI and not validated. Review each idea before acting on it."
    if held:
        note += f" {held} more draft{'s were' if held != 1 else ' was'} held back by automatic checks."
    return {"answer": answer, "items": items, "note": note}


# Evaluation: one plain line per part of Gist. Every number is read from the result files named in evals/registry.json
# (through `read`, which observability supplies); the words around them are fixed. Strength comes from the recorded
# verdict, except where a part has its own count to judge by.
STATUS_WORDS = {"met": "Met its targets", "partly_met": "Met some targets", "below_target": "Below target",
                "below_release_bar": "Below target", "measured": "No target set", "development": "Practice run",
                "not_adopted": "Not used"}
QUESTION_KINDS = {"multi_source": "questions that need several sources", "contradictory": "questions where sources disagree",
                  "temporal": "questions about dates", "semantic": "questions worded differently from the records",
                  "direct": "direct questions"}


def _strength(status: str) -> str:
    return "strong" if status == "met" else "weak" if status in ("below_target", "below_release_bar") else "mixed"


def evaluation_summary(runs: list[dict], read) -> dict:
    """Can a reader trust what Gist says, and where is it weak? `read(file, dotted_path)` returns a value from a result file."""
    by_id = {r["id"]: r for r in runs}
    parts: list[dict] = []

    def add(run_id: str, area: str, short: str, text: str, weakness: str | None = None, strength: str | None = None):
        run = by_id[run_id]
        parts.append({"run": run_id, "area": area, "short": short, "text": text, "weakness": weakness,
                      "strength": strength or _strength(run["status"]), "status": STATUS_WORDS.get(run["status"], run["verdict"]),
                      "judged_by": run["judged_by"]})

    if "p23-b5-final" in by_id:
        f, review = by_id["p23-b5-final"]["file"], "evals/phase23/results/benchmark5-final-review-summary.json"
        n, hit = read(f, "retrieval.answerable_questions"), read(f, "retrieval.judged_hit_rate_at_5")
        cats = read(f, "retrieval.by_category") or {}
        worst = min((c["hit_at_5"] for c in cats.values()), default=None)
        weak = [k for k, c in cats.items() if c["hit_at_5"] == worst]
        weakness = (f"{_cap(_list([QUESTION_KINDS.get(k, k) for k in weak]))}: "
                    f"{round(worst * cats[weak[0]]['questions'])} of {cats[weak[0]]['questions']} each.") if weak and worst < 1 else None
        found = round(hit * n)
        add("p23-b5-final", "Ask Gist: finding the right records", "finding the right records",
            f"Found the right records in the top 5 results for {found} of {n} test questions.", weakness,
            "strong" if found >= 0.85 * n else "mixed" if found >= 0.6 * n else "weak")
        good, poor, total = read(review, "overall_answerable.good"), read(review, "overall_answerable.poor"), read(review, "answerable")
        u_ok, u = read(review, "unanswerable_good"), read(review, "unanswerable")
        declined = f"all {u}" if u_ok == u else f"{u_ok} of {u}"
        add("p23-b5-final", "Ask Gist: AI-written answers (paid)", "AI-written answers",
            f"The owner rated {good} of {total} AI answers good and {poor} poor. It declined {declined} questions the records can’t answer.",
            "Fewer than half the answers were rated good." if good * 2 < total else None,
            "weak" if good * 2 < total else "mixed")
    if "p32-clustering" in by_id:
        f = by_id["p32-clustering"]["file"]
        purity, split = read(f, "chosen.test.purity"), read(f, "chosen.test.fragmented_issues") or []
        known = len(read(f, "chosen.test.recall_by_issue") or {})
        add("p32-clustering", "Issues: grouping similar complaints", "grouping complaints",
            f"About {round(purity * 10)} in 10 records sit in a group about their own problem.",
            f"One problem is often split across several groups: {len(split)} of {known} known problems were.")
    if "p33-linking" in by_id:
        f = by_id["p33-linking"]["file"]
        links, precision, recall = read(f, "chosen.test.ticket_links"), read(f, "chosen.test.ticket_precision"), read(f, "chosen.test.ticket_recall")
        add("p33-linking", "Opportunities: linking support tickets", "linking support tickets",
            f"{round(precision * links)} of {links} ticket links were correct.",
            f"It misses some: it found about {round(recall * 10)} in 10 of the tickets that belong. "
            "Its old confidence label didn’t match accuracy, so Gist shows a checklist instead.")
    if "p34-robustness" in by_id:
        f = by_id["p34-robustness"]["file"]
        variants, low = read(f, "variants") or [], read(f, "summary.min_top10_overlap")
        add("p34-robustness", "Priorities: does the order change if we value things differently?", "keeping the ranking stable",
            f"Barely. In {len(variants)} alternative rankings, at least {low} of the top 10 stayed the same.",
            "This shows the order is stable, not that it is right.")
    if "p35-experiment-review" in by_id:
        f = by_id["p35-experiment-review"]["file"]
        useful, rows, target = read(f, "usefulness.useful"), read(f, "rows"), read(f, "targets.useful_at_least")
        add("p35-experiment-review", "Experiments: AI test ideas", "AI test ideas",
            f"The owner rated {useful} of {rows} drafted ideas useful.",
            f"Below the target of {target}. No idea has been run as a real experiment.")
    if "p44-heldout" in by_id:
        f = by_id["p44-heldout"]["file"]
        t = lambda k: read(f, f"totals.{k}")
        add("p44-heldout", "Investigate: AI report (paid)", "AI investigation reports",
            f"Found {t('planted_found')} of {t('planted_total')} causes hidden in the test data on purpose, and wasn’t fooled by "
            f"{t('decoy_top_type_ok')} of {t('decoy_total')} look-alikes. {t('reports_passed')} of {t('questions_run')} reports passed Gist’s checks.",
            "It missed a target because a report timed out.")
    parts.append({"run": None, "area": "Investigate: plain-English answer (free)", "short": "plain-English answers", "strength": "untested",
                  "status": "Not tested on unseen questions", "judged_by": None,
                  "text": "Fixed templates over the measured numbers. Automated tests check it against saved investigations.",
                  "weakness": "Not yet tested on questions Gist had never seen."})

    strong = [p for p in parts if p["strength"] == "strong"]
    weak = [p for p in parts if p["strength"] == "weak"]
    answer = "Gist’s numbers trace to records, but its parts differ in how reliable they are."
    if strong and weak:
        answer = (f"Trust Gist most for {_list([p['short'] for p in strong])}. "
                  f"Be careful with {_list([p['short'] for p in weak])}.")
    items = [{"id": p["area"], "name": p["area"], "text": p["text"] + (f" {p['weakness']}" if p["weakness"] else "")}
             for p in (strong[:1] + weak[:2] or parts[:3])]
    return {"answer": answer, "items": items, "parts": parts,
            "note": "Tested once, on synthetic data and questions Gist had never seen. Results with real customers may differ."}


# ---------------------------------------------------------------- Ask Gist

KIND_NAMES = {"feedback": ("feedback record", "feedback records"), "support_ticket": ("support ticket", "support tickets"),
              "prd": ("product requirements document", "product requirements documents"),
              "release_note": ("release note", "release notes")}


def _day(value: str | None) -> str | None:
    return date.fromisoformat(value[:10]).strftime("%b %-d, %Y") if value else None


def ask_overview(db, status: str, hits: list) -> dict:
    """What the shown sources are, in numbers, from the records themselves (no AI): kinds, dates, areas, how the
    feedback feels, whether the records disagree, and whether several repeat the same sentence."""
    import re
    from collections import Counter
    sentiment: dict[str, str] = {}
    ids = [h.source_id for h in hits if h.kind == "feedback"]
    if ids:
        sentiment = dict(db.execute(f"SELECT id, sentiment FROM feedback WHERE id IN ({','.join('?' * len(ids))})", ids).fetchall())
    if not hits:
        return {"text": "Gist found no source that matches this question.", "sentiment": {}, "agree": None}
    kinds = Counter(h.kind for h in hits)
    parts = [f"{n} {KIND_NAMES.get(k, (k, k + 's'))[n != 1]}" for k, n in kinds.most_common()]
    dates = sorted(h.source_date for h in hits if h.source_date)
    areas = Counter(h.product_area for h in hits if h.product_area)
    lead = {"answered": f"This answer cites {len(hits)} source{'s' if len(hits) != 1 else ''}",
            "partial": f"This partial answer cites {len(hits)} source{'s' if len(hits) != 1 else ''}",
            "insufficient_evidence": f"The closest {len(hits)} source{'s' if len(hits) != 1 else ''} Gist found",
            }.get(status, f"Gist found {len(hits)} source{'s' if len(hits) != 1 else ''} that match your question")
    text = f"{lead}: {_list(parts)}"
    if dates:
        text += f", dated {_day(dates[0])}" + (f" to {_day(dates[-1])}" if dates[-1] != dates[0] else "")
    if areas:
        text += f", {'all about ' + next(iter(areas)) if len(areas) == 1 else 'about ' + _list([a for a, _ in areas.most_common()])}"
    text += "."
    feel = Counter(sentiment.values())
    agree = None
    if feel:
        n = sum(feel.values())
        if feel.get("Positive") and feel.get("Negative"):
            agree = False
            text += (f" The feedback records don't agree: {_list([f'{v} labelled {k.lower()}' for k, v in feel.most_common()])}."
                     " Read both sides before summarising.")
        elif len(feel) == 1:
            agree = True
            text += f" {'All' if n > 2 else 'Both' if n == 2 else 'The'} {n if n > 2 else ''} feedback record{'s' if n != 1 else ''} {'are' if n != 1 else 'is'} labelled {next(iter(feel)).lower()}.".replace("  ", " ")
        else:
            text += f" The feedback records are labelled {_list([f'{v} {k.lower()}' for k, v in feel.most_common()])}."
    sentences = Counter()
    for h in hits:
        body = h.snippet.split(". ", 1)[1] if h.snippet.startswith(h.title + ". ") else h.snippet
        parts = (re.sub(r"^(Customer|Support)( follow-up)?:\s*", "", x.strip()) for x in re.split(r"(?<=[.!?])\s+", body))
        for s in {p for p in parts if len(p) > 30}:
            sentences[s] += 1
    repeated = [(s, n) for s, n in sentences.most_common(1) if n >= 2]
    if repeated:
        s, n = repeated[0]
        text += f" {f'All {n}' if n == len(hits) else f'{n} of them'} repeat the same sentence (“{s}”), so they may be follow-ups or copies rather than separate reports."
    if status == "sources_only":
        text += " Gist ranked these by how closely they match your words and meaning. It hasn't written an answer or checked that they answer the question."
    elif status == "insufficient_evidence":
        text += " They don't cover the question's key terms well enough, so Gist won't answer from them."
    return {"text": text, "sentiment": sentiment, "agree": agree}
