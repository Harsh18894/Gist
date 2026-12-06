"""The plain-English layer (app/explain.py): template text built from measured numbers, no AI.

These pin the October activation reading to the underlying counts, check that the same templates hold up for other
questions, and that saved originals stay untouched beside the readable version.
"""
import pytest

from app import explain
from app.investigate import audit, executor

OCTOBER = "Why did the share of new users who activate fall in October?"
_A, _B = {"a_from": "2025-07-01", "a_to": "2025-09-30"}, {"b_from": "2025-10-01", "b_to": "2025-10-31"}
# The plan of the saved October run (INV-6850a9be3e, planned by the model), so the figures it shows can be re-derived.
SAVED_OCTOBER_PLAN = {
    "question": OCTOBER, "planner": "model", "intent": "Investigate October activation-rate decline",
    "window": {"from_date": "2025-10-01", "to_date": "2025-10-31", "label": "October 2025", "baseline": ["2025-07-01", "2025-09-30"]},
    "steps": [
        {"id": "s1", "tool": "compare_periods", "args": {"metric": "activation_rate", **_A, **_B, "by": "segment"}, "purpose": "saved step"},
        {"id": "s2", "tool": "compare_periods", "args": {"metric": "activation_rate", **_A, **_B, "by": "channel"}, "purpose": "saved step"},
        {"id": "s3", "tool": "compare_periods", "args": {"metric": "invite_acceptance_rate", **_A, **_B, "by": "segment"}, "purpose": "saved step"},
        {"id": "s4", "tool": "data_quality", "args": {"from_date": "2025-10-01", "to_date": "2025-10-31"}, "purpose": "saved step"},
        {"id": "s5", "tool": "releases", "args": {"from_date": "2025-09-01", "to_date": "2025-11-30"}, "purpose": "saved step"},
        {"id": "s6", "tool": "search_feedback", "args": {"terms": ["onboarding", "activation", "invite"], "product_area": "Onboarding",
                                                         "from_date": "2025-10-01", "to_date": "2025-10-31"}, "purpose": "saved step"}],
    "notes": []}


@pytest.fixture
def events(events_db, monkeypatch):
    monkeypatch.setenv("GIST_EVENTS_DB_PATH", str(events_db[0]))
    return events_db[0]


def test_october_activation_reads_in_order_and_matches_the_counts(events):
    e = explain.investigation(executor.run(SAVED_OCTOBER_PLAN, log=False))
    assert e["question"] == OCTOBER
    assert e["compared"] == "Compared October 2025 with July–September 2025."
    # 1-2. What changed: the share fell, but the number of people activating did not.
    assert "51.2% compared with 58.2% (down about 7 percentage points)" in e["changed"]["text"]
    assert "194 in October 2025, compared with about 144 a month" in e["changed"]["text"]
    # 3. Most likely: a change in who signed up, with the group's own rate moving the other way.
    assert e["likely"]["kind"] == "segment_mix"
    likely = e["likely"]["text"]
    assert "Individual accounts went from 6% to 41% of new sign-ups" in likely
    assert "Their own activation rate actually rose, from 29.5% to 38.7%" in likely
    # 4. Supporting numbers with their numerators and denominators.
    support = " ".join(s["text"] for s in e["support"])
    assert "431 of 740 new sign-ups" in support and "194 of 379" in support
    assert "Individual accounts: 6% → 41% of new sign-ups (44 → 155)" in support
    assert any(s.get("against") and "Enterprise" in s["text"] for s in e["support"])  # the group that went the other way
    assert "none at all in the earlier period" in support  # a zero baseline is not called a small sample
    # 5. What we don't know, and what to check next.
    assert "Why more new sign-ups came from Individual accounts." in e["unknowns"]
    assert any(u.startswith("One possible explanation is") for u in e["unknowns"])
    assert e["next_checks"]
    assert any("invite acceptance rate rose" in r["text"] for r in e["ruled_out"])
    # Evidence links say what they open, and point at real steps.
    labels = {sid: s["label"] for sid, s in e["steps"].items()}
    assert "See activation by customer group" in labels.values()
    assert {sid for s in e["support"] for sid in s["steps"]} <= set(labels)
    assert e["metric"]["exact"].startswith("Of users who signed up")


def test_free_october_run_reaches_the_same_reading(client, events):
    e = client.post("/api/investigations", json={"question": OCTOBER}).json()["explanation"]
    assert e["likely"]["kind"] == "segment_mix" and "Individual accounts went from" in e["likely"]["text"]
    assert "actually rose" in e["likely"]["text"]


def test_readable_layer_is_not_written_to_the_audit_log(client, events):
    run = client.post("/api/investigations", json={"question": OCTOBER}).json()
    saved = audit.get(run["id"])
    assert "explanation" not in saved and "withheld_sentences" not in saved
    assert saved["findings"] == run["findings"]  # the original wording is still there for inspection
    assert audit.verify()["ok"]


@pytest.mark.parametrize("question", ["Why did CRM sync failures rise in July?", "Are dashboards slow in March?",
                                      "Why did onboarding activation drop last month?", "Why did sign-ups change in October?"])
def test_templates_hold_for_other_questions(client, events, question):
    e = client.post("/api/investigations", json={"question": question}).json()["explanation"]
    assert e["likely"]["text"] and e["changed"]["text"]
    text = " ".join([e["changed"]["text"], e["likely"]["text"], *(s["text"] for s in e["support"]), *e["unknowns"]])
    assert "-0.0" not in text and "−0.0" not in text and "None" not in text and "nan" not in text.lower()
    assert all(s["label"].startswith("See ") for s in e["steps"].values())


def test_a_measure_gist_does_not_track_is_said_plainly(client, events):
    e = client.post("/api/investigations", json={"question": "Why did revenue fall in May?"}).json()["explanation"]
    assert e["likely"] is None and "doesn't track" in e["changed"]["text"]


def test_withheld_reason_quotes_the_sentence_and_spots_negation():
    block = {"report": None, "raw": '{"summary": "The data does not prove a product change. The root cause is the release."}'}
    found = explain.withheld_reason(block)
    assert {"text": "The data does not prove a product change", "negated": True} in found
    assert {"text": "The root cause is the release", "negated": False} in found
    assert explain.withheld_reason({"report": {"summary": "ok"}, "raw": "x"}) == []


def test_group_names_and_disagreement():
    members = [{"category": "Account access", "feature": "password reset"}] * 3 + [{"category": "Unclear", "feature": "unspecified"}]
    assert explain.group_title(members) == "Account access: password reset"
    assert explain.group_title([{"category": "Unclear", "feature": "unspecified"}]) == "Mixed or unclear reports"
    assert explain.agreement({"Negative": 1, "Positive": 2}) == "Not everyone agrees: of these records, 1 negative and 2 positive."
    assert explain.agreement({"Negative": 3, "Mixed": 1}) is None


def test_every_priority_says_why_it_ranks_where_it_does(client):
    rows = client.get("/api/priorities").json()["rows"]
    assert rows[0]["why"].startswith(f"Ranks 1 of {len(rows)}, with a score of")
    assert all(r["why"].startswith(f"Ranks {r['rank']} of") for r in rows)
    assert all(r["name"] for r in rows)
    assert "sits below number 1" in rows[1]["why"]


def test_ask_overview_counts_what_was_found_and_flags_disagreement():
    class Hit(dict):
        __getattr__ = dict.get

    class DB:
        def execute(self, _sql, ids):
            labels = {"FB-1": "Positive", "FB-2": "Negative", "FB-3": "Positive"}
            return type("Rows", (), {"fetchall": lambda _self: [(i, labels[i]) for i in ids if i in labels]})()

    hits = [Hit(source_id=i, kind="feedback", source_date="2025-09-0" + i[-1], product_area="Dashboard",
                title=f"Feedback {i}", content=f"Text {i}.", snippet=f"Text {i}.") for i in ("FB-1", "FB-2", "FB-3")]
    out = explain.ask_overview(DB(), "sources_only", hits)
    assert out["text"].startswith("Gist found 3 sources")
    assert "don't agree: 2 labelled positive and 1 labelled negative" in out["text"]
    assert out["sentiment"] == {"FB-1": "Positive", "FB-2": "Negative", "FB-3": "Positive"}


def test_a_prompt_update_does_not_mark_saved_experiment_drafts_out_of_date():
    from app import experiments as ex
    data = {"opportunity_id": "OPP-1", "quotes": ["a"]}
    old = ex.input_hash(data, "exp-v1")
    assert old != ex.input_hash(data) and old == ex.input_hash(data, "exp-v1")


def test_a_run_that_compared_the_later_period_first_reads_in_date_order(events):
    # Early AI-planned runs (before the validator required baseline-first) saved "a" = October, "b" = July–September.
    # Today's validator rejects that plan, so rebuild the old shape by flipping a fresh result.
    run = executor.run(SAVED_OCTOBER_PLAN, log=False)
    r = run["results"]["s1"]
    flip = lambda side: {**side, "a": side["b"], "b": side["a"]}
    d = r["decomposition"]
    run["results"]["s1"] = {**r, "period_a": r["period_b"], "period_b": r["period_a"], "overall": flip(r["overall"]),
                            "groups": [{**flip(g), "share_a": g["share_b"], "share_b": g["share_a"]} for g in r["groups"]],
                            "decomposition": {**d, "total_change": -d["total_change"], "mix_effect": -d["mix_effect"],
                                              "rate_effect": -d["rate_effect"]}}
    e = explain.investigation(run)
    assert "listed the later period first" in e["compared"]
    assert "51.2% compared with 58.2% (down about 7 percentage points)" in e["changed"]["text"]
    assert "Individual accounts went from 6% to 41% of new sign-ups" in e["likely"]["text"]
    assert run["results"]["s1"]["period_a"] == ["2025-10-01", "2025-10-31"]  # the saved result keeps its own order


def test_every_group_and_opportunity_has_a_unique_plain_name(client):
    subs = client.get("/api/issues").json()["sub_themes"]
    names = [s["name"] for s in subs]
    assert len(names) == len(set(names))
    shared = [s for s in subs if " · group " in s["name"]]
    assert shared and all(s["name"].startswith(s["topic"] + " · group ") for s in shared)
    for s in shared:  # numbered largest first
        n = int(s["name"].split(" · group ")[1].split(" of ")[0])
        bigger = [x for x in shared if x["topic"] == s["topic"] and int(x["name"].split(" · group ")[1].split(" of ")[0]) < n]
        assert all(x["size"] >= s["size"] for x in bigger)
    cards = client.get("/api/opportunities").json()
    cards = cards.get("opportunities", cards)
    assert len({c["name"] for c in cards}) == len(cards)


def test_priorities_page_opens_with_a_plain_answer(client):
    data = client.get("/api/priorities").json()
    s, rows = data["summary"], data["rows"]
    assert s["answer"].startswith(f"Start with “{rows[0]['name']}”") and f"of the {len(rows)} problems" in s["answer"]
    assert [i["id"] for i in s["items"]] == [r["opportunity_id"] for r in rows[:3]]
    assert all(i["text"] == r["short"] for i, r in zip(s["items"], rows))
    assert "score" not in " ".join(i["text"] for i in s["items"]).lower()
    assert "only from customer feedback" in s["note"]  # nothing estimated in a fresh database
    client.put(f"/api/priorities/{rows[5]['opportunity_id']}", json={"strategic": "high"})
    assert client.get("/api/priorities").json()["summary"]["note"].startswith("1 of ")


def test_issues_page_opens_with_the_biggest_complaint_and_its_trend(client):
    data = client.get("/api/issues").json()
    s = data["summary"]
    named = sorted((x for x in data["sub_themes"] if not x["needs_triage"]), key=lambda x: (-x["size"], x["id"]))
    rising = sum(x["trend"] == "rising" for x in named)
    assert s["answer"] == (f"Customers complain most about “{named[0]['name']}” ({named[0]['size']} records). "
                           f"{rising} of {len(named)} problems are getting worse.")
    assert [i["id"] for i in s["items"]] == [x["id"] for x in named[:3]]
    for item, sub in zip(s["items"], named):
        assert f"{sub['recent_90_days']} in the last 90 days of data, {sub['prior_90_days']} in the 90 days before" in item["text"]


def test_issues_summary_names_a_fast_riser_outside_the_top_three():
    sub = lambda i, size, trend, recent, prior: {"id": i, "name": f"P{i}", "size": size, "trend": trend, "recent_90_days": recent,
                                                 "prior_90_days": prior, "needs_triage": False}
    s = explain.issues_summary([sub("a", 9, "steady", 3, 3), sub("b", 8, "falling", 1, 5), sub("c", 7, "steady", 2, 2),
                                sub("d", 4, "rising", 4, 0), {**sub("e", 20, "rising", 20, 0), "needs_triage": True}])
    assert s["answer"].endswith("1 of 4 problems are getting worse.")
    assert s["note"] == "Rising fastest: “Pd”, 4 in the last 90 days of data, 0 in the 90 days before." and s["fastest_rising"] == "d"


def test_opportunities_page_opens_with_the_most_reported_problem_and_its_evidence(client):
    data = client.get("/api/opportunities").json()
    s, cards = data["summary"], data["opportunities"]
    ordered = sorted(cards, key=lambda c: (-c["frequency"]["records"], c["id"]))
    solid = sum(c["confidence"]["points"] == 4 for c in cards)
    assert s["answer"].startswith(f"{solid} of {len(cards)} problems pass all 4 evidence checks.")
    assert ordered[0]["name"] in s["answer"]
    for item, card in zip(s["items"], ordered):
        assert item["id"] == card["id"] and item["text"].startswith(f"{card['frequency']['records']} records")
        assert f"{card['sentiment'].get('Negative', 0)} of {sum(card['sentiment'].values())} negative" in item["text"]
        assert f"{card['severity_proxy']['linked_tickets']} support ticket" in item["text"]
    assert "not a recommendation" in s["note"]


def test_experiments_page_lists_ideas_in_priority_order_and_says_they_are_untested(client):
    data = client.get("/api/experiments").json()
    ranks = {r["opportunity_id"]: r["rank"] for r in client.get("/api/priorities").json()["rows"]}
    assert all(e["priority_rank"] == ranks[e["opportunity_id"]] for e in data["experiments"])
    s = data["summary"]
    drafts = sorted((e for e in data["experiments"] if e["status"] == "draft"), key=lambda e: e["priority_rank"])
    if not drafts:
        assert s["answer"] == "No test ideas are ready to review yet." and s["items"] == []
        return
    assert s["answer"].startswith(f"{len(drafts)} ideas for testing a fix") and "None has been run" in s["answer"]
    assert [i["id"] for i in s["items"]] == [e["opportunity_id"] for e in drafts[:3]]
    assert s["note"].startswith("Drafted by AI and not validated.")


def test_experiments_summary_names_the_measure_and_the_number_that_must_not_get_worse():
    draft = lambda i, rank: {"opportunity_id": i, "name": f"P{i}", "status": "draft", "priority_rank": rank, "suggestion": {
        "experiment_design": {"type": "A/B test"}, "primary_metric": {"name": "Sign-in success"},
        "guardrail_metrics": [{"name": "Support contacts", "why": "x"}]}}
    s = explain.experiments_summary([draft("b", 2), draft("a", 1), {"opportunity_id": "c", "status": "failed_checks"}])
    assert [i["id"] for i in s["items"]] == ["a", "b"]
    assert s["items"][0]["text"] == "Split test: half of users see the change. It worked if this improves: sign-in success. Must not get worse: support contacts."
    assert s["note"].endswith("1 more draft was held back by automatic checks.")


def test_evaluation_summary_reads_every_number_from_the_result_files(client):
    import json
    from app.config import ROOT
    data = client.get("/api/eval/benchmarks").json()
    s = data["summary"]
    parts = {p["area"]: p for p in s["parts"]}
    f = lambda path: json.loads((ROOT / path).read_text())
    b5 = f("evals/phase23/results/benchmark5-final.json")["retrieval"]
    found = round(b5["judged_hit_rate_at_5"] * b5["answerable_questions"])
    assert parts["Ask Gist: finding the right records"]["text"] == (
        f"Found the right records in the top 5 results for {found} of {b5['answerable_questions']} test questions.")
    review = f("evals/phase23/results/benchmark5-final-review-summary.json")
    assert f"rated {review['overall_answerable']['good']} of {review['answerable']} AI answers good" in parts["Ask Gist: AI-written answers (paid)"]["text"]
    link = f("evals/phase33/results/linking-v3-owner-key.json")["chosen"]["test"]
    assert parts["Opportunities: linking support tickets"]["text"].startswith(
        f"{round(link['ticket_precision'] * link['ticket_links'])} of {link['ticket_links']} ticket links")
    exp = f("evals/phase35/results/review-v1-summary.json")
    assert f"{exp['usefulness']['useful']} of {exp['rows']} drafted ideas useful" in parts["Experiments: AI test ideas"]["text"]
    assert len(s["items"]) <= 3 and s["answer"].startswith("Trust Gist most for")
    # Strength follows the recorded verdict; the free plain-English layer is never presented as tested.
    assert parts["Investigate: plain-English answer (free)"]["strength"] == "untested"
    assert all(p["strength"] != "strong" for p in s["parts"] if p["run"] and next(r for r in data["runs"] if r["id"] == p["run"])["status"] != "met")


def test_evaluation_summary_numbers_move_with_the_files():
    runs = [{"id": "p35-experiment-review", "file": "x.json", "status": "met", "verdict": "PASS", "judged_by": "owner"}]
    values = {"usefulness.useful": 8, "rows": 11, "targets.useful_at_least": 6}
    s = explain.evaluation_summary(runs, lambda _file, path: values[path])
    assert s["parts"][0]["text"] == "The owner rated 8 of 11 drafted ideas useful." and s["parts"][0]["strength"] == "strong"
