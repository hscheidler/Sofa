"""Recompute the M1.6 report from an experiment's frozen checkpoint, without a running service."""

from collections import defaultdict
from datetime import datetime

from .candidate_checks import checks_pass
from .planning import need


WEEK = 7 * 86400


def seconds(start, end):
    a, b = (datetime.fromisoformat(v.replace("Z", "+00:00")) for v in (start, end))
    need(a.utcoffset() is not None and b.utcoffset() is not None and b >= a, "invalid observation window")
    return (b - a).total_seconds()


def summarize(point):
    manifest, items = point["manifest"], point["items"]
    start, end = point["started_at"], point["observed_at"]
    elapsed = seconds(start, end)
    head = manifest["base"]
    accepted = {}
    for row in point["deliveries"]:
        iid = row["item"]
        need(iid not in accepted and row["base"] == head and row["head"] != head, "broken accepted lineage")
        item = items[iid]
        need(item["head"] == row["head"] and item["evidence"] == row["evidence"], "unbound accepted task")
        for key, phase in (("precheck", "check-build"), ("merge_check", "merge")):
            proof = item[key]
            need(proof["passed"] and checks_pass(proof, row["head"], phase), "missing accepted candidate checks")
        accepted[iid] = row["head"]
        head = row["head"]
    prepared = point["prepared_deliveries"]
    need(head == point["ref"] or len(prepared) == 1 and
         (prepared[0]["base"], prepared[0]["head"]) == (head, point["ref"]),
         "accepted lineage disagrees with experiment ref")
    scoped = set(manifest["offered"])
    for iid in manifest["offered"]:
        scoped.update(items[iid]["children"])
    need(scoped == items.keys(), "missing or unrelated experiment work records")

    unfinished, blocked, parked = [], {}, {}
    for iid, item in items.items():
        step = item["step"]
        if step == "parked":
            parked[iid] = item["reason"]
        elif item["reason"]:
            blocked[iid] = item["reason"]
        elif item["status"] == "closed" and (
                iid in accepted and step == "closed-successful" or iid in manifest["offered"] and step == "closed"):
            continue
        elif iid in manifest["offered"] and step == "planned" and item["children"]:
            continue  # The children are counted individually, even when their source stays open.
        unfinished.append(iid)

    runs = {r["id"]: r for r in point["runs"]}
    sums = dict(input_tokens=0, output_tokens=0, iterations=0, settled=0, pending=0, not_sent=0, pico_usd=0)
    per_run = {k: dict(sums, item=r["item"], step=r["step"], token_limit=r["tokens"],
                       iteration_limit=r["iterations"], ceiling_pico_usd=r["ceiling"]) for k, r in runs.items()}
    periods = defaultdict(int)
    for q in point["requests"]:
        row = per_run[q["run"]]
        # The runner's iteration cap counts all request attempts, even definitive refusals.
        bucket = {"settled": "settled", "pending": "pending", "not-sent": "not_sent"}[q["state"]]
        for total in (sums, row):
            total[bucket] += 1
            total["iterations"] += 1
            if bucket == "settled":
                total["input_tokens"] += q["input"]
                total["output_tokens"] += q["output"]
                total["pico_usd"] += q["cost"]
        if bucket == "settled":
            periods[runs[q["run"]]["period"]] += q["cost"]
    pool = point["pool"]
    periods.setdefault(pool["period"], 0)
    need(periods[pool["period"]] == pool["spent"], "request costs disagree with the shared pool")
    reserved = sum(max(0, r["ceiling"] - per_run[r["id"]]["pico_usd"]) for r in runs.values()
                   if r["state"] == "reserved" and r["period"] == pool["period"])
    occupied = [r["id"] for r in runs.values() if r["state"] in ("reserved", "publishing")]
    if pool["paused"] or point["holds"]:
        for iid in unfinished:
            if iid not in parked:
                blocked.setdefault(iid, pool["paused"] or sorted(point["holds"]))
    waiting = bool(unfinished or occupied or sums["pending"] or prepared or point["active_event"]
                   or pool["paused"] or point["holds"] or point["problems"])
    supervised = point["supervised_seconds"]
    need(0 <= supervised <= elapsed + 0.001, "invalid supervised duration")
    reason = point.get("operator_stop") or ("backlog-complete" if not waiting else
                                             "seven-day-window" if min(elapsed, supervised) >= WEEK else None)
    reviews = defaultdict(list)
    for r in runs.values():
        need(r["item"] in scoped, "unrelated run in experiment ledger")
        if r["step"] == "adversarial-review" and r["state"] == "done":
            reviews[r["item"], r["head"], r["round"]].append(r["verdict"])
    rejected = {key for key, verdicts in reviews.items() if "reject" in verdicts}
    corrections = {r["item"]: r["rounds"] for r in point["corrections"]}
    attempts = {i for i, v in items.items() if v["head"]}
    # Cost for the entire offer includes upstream, parked, and unsuccessful work.
    group_cost = defaultdict(int)
    for r in per_run.values():
        group_cost[r["item"]] += r["pico_usd"]
    followups = point.get("followups", [])
    observed = set()
    for f in followups:
        need(accepted.get(f["item"]) == f["head"] and f["kind"] in ("defect", "revert", "checked")
             and f["reference"] and f["actor"], "unbound follow-up observation")
        seconds(items[f["item"]]["closed_at"], f["at"])
        observed.add(f["item"])
    merged = len(accepted)
    cohorts = {}
    for label, group in (("with_corrections", attempts & corrections.keys()),
                         ("without_corrections", attempts - corrections.keys())):
        count = len(group & accepted.keys())
        cohorts[label] = dict(started=len(group), merged=count, merges_per_wall_day=count*86400/elapsed if elapsed else None,
                              delivery_pico_usd=sum(group_cost[i] for i in group),
                              reviewed_rounds=sum(k[0] in group for k in reviews),
                              rejected_rounds=sum(k[0] in group for k in rejected),
                              recorded_defects=sum(f["kind"] == "defect" and f["item"] in group for f in followups),
                              recorded_reverts=sum(f["kind"] == "revert" and f["item"] in group for f in followups))
    repeated = []
    seen = set()
    for r in reversed(point["runs"]):
        metered = per_run[r["id"]]
        if r["state"] == "failed" and metered["settled"] and r["repeat_key"] in seen:
            repeated.append(dict(run=r["id"], item=r["item"], tokens=metered["input_tokens"] + metered["output_tokens"],
                                 pico_usd=metered["pico_usd"]))
        if metered["settled"] or metered["pending"]:
            seen.add(r["repeat_key"])
    return dict(kind=manifest["kind"], base=manifest["base"], experiment_head=point["ref"], todo_sha256=manifest["todo_sha256"],
                offered=len(manifest["offered"]), limits=manifest["limits"], started_at=start, observed_at=end,
                stopped_at=end if reason else None, stop_reason=reason, elapsed_seconds=elapsed, supervised_seconds=supervised,
                status="stopped" if reason else "running", accepted_merges=merged, accepted=accepted,
                merges_per_wall_day=merged*86400/elapsed if elapsed else None,
                peak_work_in_progress=point["peak_wip"], peak_open_deliveries=point["peak_open_deliveries"],
                unfinished=sorted(unfinished), parked=parked, blocked=blocked,
                holds=point["holds"], pool_pause=pool["paused"], unresolved_runs=occupied,
                outstanding_event=point["active_event"], reconciliation=point["problems"],
                usage=sums, spend_by_period_pico_usd=dict(sorted(periods.items())), pool=pool, per_run=per_run,
                reserved_pico_usd=reserved, available_pico_usd=pool["hard"]-pool["spent"]-reserved,
                waste=dict(repeated_checks=point["repeated_checks"], repeated_model_runs=list(reversed(repeated))),
                quality=dict(window=[start, end], reviewed_rounds=len(reviews), rejected_rounds=len(rejected),
                             blocked_review_rounds=sum("blocked" in v for v in reviews.values()),
                             started_tasks=len(attempts), corrected_tasks=len(corrections),
                             corrective_rounds=sum(corrections.values()), accepted_denominator=merged,
                             candidates=[dict(item=i, head=h, closed_at=items[i]["closed_at"],
                                 delivery_pico_usd=group_cost[i], corrections=corrections.get(i, 0),
                                 rejected_rounds=sum(key[0] == i for key in rejected),
                                 followup_through=max((f["at"] for f in followups if f["item"] == i), default=None))
                                 for i, h in accepted.items()],
                             followed_candidates=len(observed), followups=followups, cohorts=cohorts,
                             fewer_than_two_merges=merged < 2, candidates_without_followup=merged-len(observed),
                             recorded_defects=sum(f["kind"] == "defect" for f in followups),
                             recorded_reverts=sum(f["kind"] == "revert" for f in followups),
                             interpretation="Inconclusive for sustained quality. A local merge is not a production "
                                            "observation; missing follow-up is unknown, not zero defects."))
