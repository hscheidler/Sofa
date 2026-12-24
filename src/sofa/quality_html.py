"""Render a quality heatmap snapshot as a self-contained HTML presentation.

The renderer reads the snapshot JSON written by ``quality.scan_project`` and produces a single HTML
document with the current heatmap, changes since the previous snapshot, trends and a compact component
drill-down. It can be used as a module, through ``sofa quality html`` or directly:

    python -m sofa.quality_html .sofa/quality/latest.json -o heatmap.html
    python src/sofa/quality_html.py .sofa/quality -o heatmap.html

No external assets or network requests are used; the output is safe to open from disk or publish as an
artifact.
"""

from __future__ import annotations

import argparse
import html
import sys
from collections import Counter
from pathlib import Path

try:
    from .quality import (FAMILY_ORDER as _QUALITY_FAMILY_ORDER, HTML_REPORT_FILE, LATEST_FILE,
                          _compatible, _read_json, _strip_private)
except ImportError:  # direct script execution: put this checkout's src/ on sys.path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from sofa.quality import (FAMILY_ORDER as _QUALITY_FAMILY_ORDER, HTML_REPORT_FILE, LATEST_FILE,
                              _compatible, _read_json, _strip_private)

FAMILY_ORDER: tuple[str, ...] = tuple(_QUALITY_FAMILY_ORDER)
FAMILY_LABELS = {
    "architecture": "Architecture",
    "object-responsibility": "Object responsibility",
    "object-hierarchy": "Object hierarchy",
    "implementation": "Implementation",
    "test-reliability": "Test reliability",
    "test-structure": "Test structure",
}


def _esc(value):
    return html.escape("" if value is None else str(value), quote=True)


def _num(value, digits=1):
    if value is None:
        return "—"
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def _delta(value, digits=2):
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "—"
    if abs(number) < 0.005:
        return "0"
    return ("+" if number > 0 else "") + f"{number:.{digits}f}"


def _pct(value):
    if value is None:
        return "—"
    try:
        return f"{100 * float(value):.0f}%"
    except (TypeError, ValueError):
        return "—"


def _score_band(score):
    if score is None:
        return "missing"
    if score >= 80:
        return "great"
    if score >= 60:
        return "good"
    if score >= 40:
        return "fair"
    if score >= 20:
        return "poor"
    return "bad"


def _delta_badge(value, *, lower_is_better=False, digits=2, suffix=""):
    if value is None:
        return '<span class="muted">—</span>'
    try:
        number = float(value)
    except (TypeError, ValueError):
        return '<span class="muted">—</span>'
    if abs(number) < 0.005:
        cls, arrow = "delta-neutral", "■"
    else:
        improved = number < 0 if lower_is_better else number > 0
        cls = "delta-good" if improved else "delta-bad"
        arrow = "▼" if number < 0 else "▲"
    title = ("lower is better" if lower_is_better else "higher is better")
    return (f'<span class="delta {cls}" title="{_esc(title)}">{arrow} '
            f'{_esc(_delta(number, digits))}{_esc(suffix)}</span>')


def _rank_delta_badge(value):
    if value is None:
        return '<span class="muted">—</span>'
    if value == 0:
        return '<span class="delta delta-neutral" title="rank unchanged">■ 0</span>'
    cls = "delta-good" if value > 0 else "delta-bad"
    arrow = "▲" if value > 0 else "▼"
    return f'<span class="delta {cls}" title="rank change">{arrow} {abs(value)}</span>'


def _status_badge(status):
    cls = {"scored": "status-scored", "provisional": "status-provisional",
           "unscored": "status-unscored"}.get(status, "status-unscored")
    return f'<span class="badge {cls}">{_esc(status or "unknown")}</span>'


def _delta_map(previous, current):
    """Score/rank/family deltas keyed by component id; empty when scoring is incompatible."""
    if not previous:
        return {}, [], [], False
    prev_by_id = {c.get("id"): c for c in previous.get("components") or [] if isinstance(c, dict)}
    curr_by_id = {c.get("id"): c for c in current.get("components") or [] if isinstance(c, dict)}
    new_ids = sorted(set(curr_by_id) - set(prev_by_id))
    removed_ids = sorted(set(prev_by_id) - set(curr_by_id))
    if not _compatible(previous, current):
        return {}, new_ids, removed_ids, False
    deltas = {}
    for cid in sorted(set(prev_by_id) & set(curr_by_id)):
        old, new = prev_by_id[cid], curr_by_id[cid]
        old_score, new_score = old.get("score"), new.get("score")
        score_delta = (None if old_score is None or new_score is None
                       else round(float(new_score) - float(old_score), 2))
        old_rank, new_rank = old.get("rank"), new.get("rank")
        rank_delta = (None if old_rank is None or new_rank is None
                      else int(old_rank) - int(new_rank))
        family_deltas = {}
        for family in FAMILY_ORDER:
            old_cell = (old.get("families") or {}).get(family) or {}
            new_cell = (new.get("families") or {}).get(family) or {}
            old_d, new_d = old_cell.get("raw_density"), new_cell.get("raw_density")
            if old_d is not None and new_d is not None and abs(float(new_d) - float(old_d)) > 0.0001:
                family_deltas[family] = round(float(new_d) - float(old_d), 4)
        old_status, new_status = old.get("status"), new.get("status")
        deltas[cid] = {
            "score": score_delta,
            "rank": rank_delta,
            "families": family_deltas,
            "old_status": old_status,
            "new_status": new_status,
            "changed": bool(score_delta or rank_delta or family_deltas or old_status != new_status),
        }
    return deltas, new_ids, removed_ids, True


def _history_series(current, history):
    """Comparable snapshots ending in current, deduplicated and oldest first."""
    identity = (current.get("generated_at"), current.get("revision"))
    compatible = []
    seen = {identity}
    for item in history or ():
        if not isinstance(item, dict) or not _compatible(item, current):
            continue
        key = (item.get("generated_at"), item.get("revision"))
        if key in seen:
            continue
        seen.add(key)
        compatible.append(item)
    compatible.sort(key=lambda s: (str(s.get("generated_at") or ""), str(s.get("revision") or "")))
    return compatible + [current]


def _sparkline(values):
    points = [(index, float(value)) for index, value in enumerate(values) if value is not None]
    if len(points) < 2:
        return '<span class="muted">—</span>'
    width, height, pad = 132, 36, 4
    max_index = max(1, len(values) - 1)
    coords = []
    for index, value in points:
        x = pad + (width - 2 * pad) * (index / max_index)
        y = height - pad - (height - 2 * pad) * max(0.0, min(100.0, value)) / 100.0
        coords.append((x, y))
    poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
    last_value = points[-1][1]
    stroke = "#15803d" if last_value >= 60 else "#b45309" if last_value >= 40 else "#b91c1c"
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.2" fill="{stroke}"/>' for x, y in coords)
    return (f'<svg class="spark" viewBox="0 0 {width} {height}" role="img" '
            f'aria-label="score trend from {points[0][1]:.1f} to {last_value:.1f}">'
            f'<polyline points="{poly}" fill="none" stroke="{stroke}" stroke-width="2.2" '
            f'stroke-linejoin="round" stroke-linecap="round"/>{dots}</svg>')


def _sorted_components(components):
    return sorted(components, key=lambda c: (c.get("rank") is None, c.get("rank") or 0,
                                             str(c.get("id") or "")))


def _family_cell(component, family, delta):
    cell = (component.get("families") or {}).get(family) or {}
    status = cell.get("status")
    if status == "not_applicable":
        return ('<td class="heat-cell n/a" title="not applicable"><span class="cell-main">n/a</span>'
                '<span class="cell-sub">not applicable</span></td>')
    score = cell.get("relative_score")
    density = cell.get("raw_density")
    if score is None:
        title = f"{FAMILY_LABELS.get(family, family)}: no inspected density"
        main = "—"
        sub = _esc(status or "missing")
        return (f'<td class="heat-cell {_score_band(None)}" title="{_esc(title)}">'
                f'<span class="cell-main">{main}</span><span class="cell-sub">{sub}</span></td>')
    title = (f"{FAMILY_LABELS.get(family, family)}: relative score {_num(score)}, raw density "
             f"{_num(density, 2)}/KLOC, status {status}, observations {cell.get('observations', 0)}")
    sub = f"{_num(density, 2)}/KLOC" if density is not None else _esc(status or "")
    delta_html = ""
    if delta is not None:
        delta_html = ('<span class="cell-delta">' +
                      _delta_badge(delta, lower_is_better=True, digits=2) + '</span>')
    return (f'<td class="heat-cell {_score_band(score)}" title="{_esc(title)}">'
            f'<span class="cell-main">{_num(score, 0)}</span>'
            f'<span class="cell-sub">{sub}</span>{delta_html}</td>')


def _family_deltas_html(family_deltas):
    if not family_deltas:
        return '<span class="muted">—</span>'
    chips = []
    for family in FAMILY_ORDER:
        if family not in family_deltas:
            continue
        chips.append(f'<span class="family-chip"><span class="chip-label">'
                     f'{_esc(FAMILY_LABELS.get(family, family))}</span>'
                     f'{_delta_badge(family_deltas[family], lower_is_better=True, digits=2)}</span>')
    return "".join(chips)


def _top_observations(observations, limit=24):
    counts = Counter()
    high = Counter()
    for obs in observations or []:
        if not isinstance(obs, dict):
            continue
        family = str(obs.get("family") or "unknown")
        category = str(obs.get("category") or "uncategorized")
        counts[(family, category)] += 1
        if str(obs.get("confidence") or "").lower() == "high":
            high[(family, category)] += 1
    rows = []
    for (family, category), count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]:
        rows.append((family, category, count, high[(family, category)]))
    return rows, dict(Counter(str(o.get("family") or "unknown")
                              for o in observations or () if isinstance(o, dict)))


def _component_detail(component, delta):
    cid = component.get("id") or ""
    families = component.get("families") or {}
    family_rows = []
    for family in FAMILY_ORDER:
        cell = families.get(family) or {}
        family_rows.append(
            "<tr>"
            f"<th scope=\"row\">{_esc(FAMILY_LABELS.get(family, family))}</th>"
            f"<td>{_esc(cell.get('status') or '—')}</td>"
            f"<td class=\"num\">{_num(cell.get('relative_score'), 1)}</td>"
            f"<td class=\"num\">{_num(cell.get('raw_density'), 2)}</td>"
            f"<td class=\"num\">{_esc(cell.get('observations', 0))}</td>"
            f"<td class=\"num\">{_esc(cell.get('files_inspected', 0))}/{_esc(cell.get('files_total', 0))}</td>"
            f"<td class=\"num\">{_esc(cell.get('lines_inspected', 0))}/{_esc(cell.get('lines_total', 0))}</td>"
            "</tr>"
        )
    paths = [str(p) for p in component.get("paths") or []]
    test_paths = [str(p) for p in component.get("test_paths") or []]
    def path_list(values, limit=8):
        if not values:
            return '<span class="muted">none</span>'
        shown = "".join(f'<code>{_esc(p)}</code>' for p in values[:limit])
        more = f'<span class="muted"> +{len(values) - limit} more</span>' if len(values) > limit else ""
        return shown + more
    delta_note = ""
    if delta:
        bits = []
        if delta.get("score") is not None:
            bits.append("score " + _delta_badge(delta["score"]))
        if delta.get("rank") is not None:
            bits.append("rank " + _rank_delta_badge(delta["rank"]))
        if bits:
            delta_note = '<span class="detail-delta">vs previous: ' + " ".join(bits) + "</span>"
    return (
        f'<details class="component-detail" id="component-{_esc(cid)}">'
        f'<summary><span class="detail-rank">#{_esc(component.get("rank") if component.get("rank") is not None else "—")}</span>'
        f'<span class="detail-name">{_esc(component.get("name") or cid)}</span>'
        f'<span class="muted">{_esc(component.get("kind") or "")}</span>'
        f'<span class="detail-score {_score_band(component.get("score"))}">{_num(component.get("score"), 1)}</span>'
        f'{delta_note}</summary>'
        '<div class="detail-body">'
        f'<p class="detail-meta">{_esc(component.get("size_lines", 0))} lines · '
        f'coverage {_pct(component.get("coverage"))} · status {_status_badge(component.get("status"))}</p>'
        f'<p class="detail-paths"><strong>Paths:</strong> {path_list(paths)}</p>'
        f'<p class="detail-paths"><strong>Test paths:</strong> {path_list(test_paths, 6)}</p>'
        '<div class="table-wrap"><table class="detail-table"><thead><tr>'
        '<th scope="col">Family</th><th scope="col">Status</th><th scope="col" class="num">Score</th>'
        '<th scope="col" class="num">Density/KLOC</th><th scope="col" class="num">Observations</th>'
        '<th scope="col" class="num">Files</th><th scope="col" class="num">Lines</th>'
        '</tr></thead><tbody>' + "".join(family_rows) + '</tbody></table></div>'
        '</div></details>'
    )


def render_html(current, previous=None, history=()):
    """Return a self-contained HTML document for ``current`` and its previous-snapshot changes."""
    current = current if isinstance(current, dict) else {}
    components = _sorted_components([c for c in current.get("components") or [] if isinstance(c, dict)])
    deltas, new_ids, removed_ids, compatible = _delta_map(previous, current)
    series = _history_series(current, history)
    observations = current.get("observations") or []
    scan = current.get("scan") or {}
    errors = scan.get("errors") or []
    map_info = current.get("component_map") or {}

    scored = [c for c in components if c.get("score") is not None]
    ordered_scored = sorted(scored, key=lambda c: (-float(c.get("score") or 0), str(c.get("id") or "")))
    average = round(sum(float(c.get("score") or 0) for c in scored) / len(scored), 2) if scored else None
    prev_avg = None
    if compatible and previous and isinstance(previous, dict):
        prev_scored = [c for c in previous.get("components") or [] if c.get("score") is not None]
        if prev_scored:
            prev_avg = round(sum(float(c.get("score") or 0) for c in prev_scored) / len(prev_scored), 2)
    avg_delta = None if average is None or prev_avg is None else round(average - prev_avg, 2)
    changed_ids = [cid for cid, info in deltas.items() if info.get("changed")]
    score_movers = [(deltas[cid]["score"], cid) for cid in deltas
                    if deltas[cid].get("score") not in (None, 0)]
    best_mover = max(score_movers, key=lambda item: item[0]) if score_movers else None
    worst_mover = min(score_movers, key=lambda item: item[0]) if score_movers else None
    coverage = (round(sum(float(c.get("coverage") or 0) for c in components) / len(components), 4)
                if components else None)

    cards = []
    cards.append(
        '<article class="card"><div class="card-label">Average score</div>'
        f'<div class="card-value">{_num(average, 1)}</div>'
        f'<div class="card-sub">across {len(scored)} scored / {len(components)} components '
        f'{_delta_badge(avg_delta) if avg_delta is not None else ""}</div></article>'
    )
    if ordered_scored:
        best, worst = ordered_scored[0], ordered_scored[-1]
        cards.append(
            '<article class="card card-good"><div class="card-label">Cleanest component</div>'
            f'<div class="card-value">{_num(best.get("score"), 1)}</div>'
            f'<div class="card-sub">{_esc(best.get("name") or best.get("id"))}</div></article>'
        )
        cards.append(
            '<article class="card card-warn"><div class="card-label">Needs attention</div>'
            f'<div class="card-value">{_num(worst.get("score"), 1)}</div>'
            f'<div class="card-sub">{_esc(worst.get("name") or worst.get("id"))}</div></article>'
        )
    if previous:
        mover = []
        if best_mover:
            mover.append("best " + _delta_badge(best_mover[0]) + f" {_esc(best_mover[1])}")
        if worst_mover:
            mover.append("worst " + _delta_badge(worst_mover[0]) + f" {_esc(worst_mover[1])}")
        cards.append(
            '<article class="card"><div class="card-label">Changes since previous</div>'
            f'<div class="card-value">{len(changed_ids)}</div>'
            f'<div class="card-sub">{len(new_ids)} new · {len(removed_ids)} removed'
            + (("<br>" + " · ".join(mover)) if mover else "") + '</div></article>'
        )
    else:
        cards.append(
            '<article class="card card-baseline"><div class="card-label">Baseline scan</div>'
            '<div class="card-value">1</div><div class="card-sub">first snapshot; next scan shows changes</div></article>'
        )
    cards.append(
        '<article class="card"><div class="card-label">Coverage</div>'
        f'<div class="card-value">{_pct(coverage)}</div>'
        f'<div class="card-sub">{len(observations)} smell observations'
        f'{" · " + str(len(errors)) + " scan errors" if errors else ""}</div></article>'
    )

    # Current heatmap rows
    heat_rows = []
    for comp in components:
        cid = comp.get("id") or ""
        delta = deltas.get(cid) if compatible else None
        rank = comp.get("rank")
        score = comp.get("score")
        rank_extra = _rank_delta_badge(delta["rank"]) if delta else ""
        score_delta = (_delta_badge(delta["score"]) if delta and delta.get("score") is not None else "")
        row = [
            f'<td class="rank-cell">#{_esc(rank if rank is not None else "—")}'
            f'<div class="cell-delta">{rank_extra}</div></td>',
            f'<th scope="row" class="component-cell"><a href="#component-{_esc(cid)}">'
            f'{_esc(comp.get("name") or cid)}</a>'
            f'<div class="component-meta">{_esc(cid)} · {_esc(comp.get("kind") or "")} · '
            f'{_esc(comp.get("size_lines", 0))} lines</div></th>',
            f'<td class="score-cell {_score_band(score)}"><span class="score-main">{_num(score, 1)}</span>'
            f'<div class="cell-delta">{score_delta}</div></td>',
            f'<td>{_status_badge(comp.get("status"))}</td>',
            f'<td class="num">{_pct(comp.get("coverage"))}</td>',
        ]
        for family in FAMILY_ORDER:
            row.append(_family_cell(comp, family, delta.get("families", {}).get(family) if delta else None))
        heat_rows.append("<tr>" + "".join(row) + "</tr>")

    # Changes section
    changes_html = []
    if not previous:
        changes_html.append(
            '<div class="callout baseline"><strong>Baseline heatmap.</strong> '
            'This is the first snapshot, so there is no previous scan to compare against. '
            'The next scan will show score, rank and smell-density changes here.</div>'
        )
    elif not compatible:
        changes_html.append(
            '<div class="callout warning"><strong>Scoring basis changed.</strong> '
            'The previous snapshot used a different scoring configuration, so numeric deltas are not comparable. '
            'Component presence changes are still listed below.</div>'
        )
    if previous:
        if new_ids or removed_ids:
            chips = []
            if new_ids:
                chips.append('<div><span class="badge status-scored">New</span> ' +
                             " ".join(f'<code>{_esc(cid)}</code>' for cid in new_ids) + '</div>')
            if removed_ids:
                chips.append('<div><span class="badge status-unscored">Removed</span> ' +
                             " ".join(f'<code>{_esc(cid)}</code>' for cid in removed_ids) + '</div>')
            changes_html.append('<div class="presence-changes">' + "".join(chips) + '</div>')
        if compatible:
            changed = [cid for cid in changed_ids]
            if changed:
                changed.sort(key=lambda cid: (-abs(float(deltas[cid].get("score") or 0)), cid))
                change_rows = []
                for cid in changed:
                    info = deltas[cid]
                    old_comp = next((c for c in previous.get("components") or [] if c.get("id") == cid), {})
                    new_comp = next((c for c in components if c.get("id") == cid), {})
                    status_text = (f'{_status_badge(info.get("old_status"))} → '
                                   f'{_status_badge(info.get("new_status"))}')
                    change_rows.append(
                        "<tr>"
                        f'<th scope="row"><a href="#component-{_esc(cid)}">{_esc(new_comp.get("name") or cid)}</a>'
                        f'<div class="component-meta">{_esc(cid)}</div></th>'
                        f'<td class="num">{_num(old_comp.get("score"), 1)} → '
                        f'<strong>{_num(new_comp.get("score"), 1)}</strong> '
                        f'{_delta_badge(info.get("score"))}</td>'
                        f'<td>{_rank_delta_badge(info.get("rank"))}'
                        f'<span class="muted"> #{_esc(old_comp.get("rank") if old_comp.get("rank") is not None else "—")}'
                        f' → #{_esc(new_comp.get("rank") if new_comp.get("rank") is not None else "—")}</span></td>'
                        f'<td>{status_text}</td>'
                        f'<td class="family-deltas">{_family_deltas_html(info.get("families"))}</td>'
                        "</tr>"
                    )
                changes_html.append(
                    '<div class="table-wrap"><table class="changes-table"><thead><tr>'
                    '<th scope="col">Component</th><th scope="col" class="num">Score</th>'
                    '<th scope="col">Rank</th><th scope="col">Status</th>'
                    '<th scope="col">Raw-density changes (lower is better)</th>'
                    '</tr></thead><tbody>' + "".join(change_rows) + '</tbody></table></div>'
                )
            else:
                changes_html.append('<div class="callout info">No component score, rank, status or raw-density '
                                    'changes since the previous scan.</div>')
        if previous.get("revision") and previous.get("revision") != current.get("revision"):
            changes_html.append(
                f'<p class="revision-change">Revision: <code>{_esc(previous.get("revision"))}</code> → '
                f'<code>{_esc(current.get("revision"))}</code></p>'
            )

    # Trends
    trend_rows = []
    if len(series) >= 2:
        for comp in components:
            cid = comp.get("id") or ""
            values = []
            for snap in series:
                match = next((c for c in snap.get("components") or [] if isinstance(c, dict)
                              and c.get("id") == cid), None)
                values.append(None if not match or match.get("score") is None else float(match["score"]))
            trend_rows.append(
                "<tr>"
                f'<th scope="row"><a href="#component-{_esc(cid)}">{_esc(comp.get("name") or cid)}</a></th>'
                f'<td class="spark-cell">{_sparkline(values)}</td>'
                + "".join(f'<td class="num">{_num(value, 1)}</td>' for value in values)
                + "</tr>"
            )
    trend_html = ""
    if len(series) >= 2:
        dates = "".join(f'<th scope="col" class="num">{_esc(str(s.get("generated_at") or "?")[:10])}</th>'
                        for s in series)
        trend_html = (
            '<div class="table-wrap"><table class="trend-table"><thead><tr>'
            '<th scope="col">Component</th><th scope="col">Trend</th>' + dates +
            '</tr></thead><tbody>' + "".join(trend_rows) + '</tbody></table></div>'
            f'<p class="muted">Showing {len(series)} comparable snapshot(s).</p>'
        )
    else:
        trend_html = (f'<div class="callout info">Trend charts appear after at least two comparable snapshots '
                      f'({len(series)} available so far).</div>')

    # Observations summary
    obs_rows, family_counts = _top_observations(observations)
    obs_html = ""
    if observations:
        obs_table_rows = "".join(
            "<tr>"
            f'<td>{_esc(FAMILY_LABELS.get(family, family))}</td>'
            f'<td>{_esc(category)}</td>'
            f'<td class="num">{count}</td>'
            f'<td class="num">{high}</td>'
            "</tr>"
            for family, category, count, high in obs_rows
        )
        family_chips = "".join(
            f'<span class="family-chip"><span class="chip-label">{_esc(FAMILY_LABELS.get(family, family))}</span>'
            f'<span class="badge status-unscored">{count}</span></span>'
            for family, count in sorted(family_counts.items(), key=lambda item: (-item[1], item[0]))
        )
        obs_html = (
            f'<div class="family-chips">{family_chips}</div>'
            '<div class="table-wrap"><table class="observations-table"><thead><tr>'
            '<th scope="col">Family</th><th scope="col">Category</th>'
            '<th scope="col" class="num">Observations</th><th scope="col" class="num">High confidence</th>'
            '</tr></thead><tbody>' + obs_table_rows + '</tbody></table></div>'
            f'<p class="muted">Showing top {len(obs_rows)} smell categories; '
            f'{len(observations)} total observations.</p>'
        )
    else:
        obs_html = '<div class="callout info">No smell observations were recorded in this snapshot.</div>'
    if errors:
        error_items = "".join(
            f'<li><code>{_esc(e.get("component") or "project")}</code> / {_esc(e.get("family"))}: '
            f'{_esc(e.get("error"))}</li>' for e in errors if isinstance(e, dict))
        obs_html += f'<div class="callout warning"><strong>Scan coverage issues</strong><ul>{error_items}</ul></div>'

    details_html = "".join(_component_detail(comp, deltas.get(comp.get("id")) if compatible else None)
                           for comp in components)

    previous_line = "No previous snapshot"
    if previous:
        previous_line = (f'Previous: {_esc(previous.get("generated_at") or "?")} · '
                         f'<code>{_esc(str(previous.get("revision") or "?")[:12])}</code>')
    revision = current.get("revision") or "?"
    generated = current.get("generated_at") or "?"
    map_origin = map_info.get("origin") or "?"
    map_count = map_info.get("components", len(components))
    errors_badge = (f'<span class="badge status-provisional">{len(errors)} scan errors</span>'
                    if errors else '<span class="badge status-scored">clean scan</span>')
    title = f"Quality heatmap — {str(revision)[:12]}"
    family_headers = "".join(
        f'<th scope="col" title="{_esc(family)}">{_esc(FAMILY_LABELS.get(family, family))}</th>'
        for family in FAMILY_ORDER
    )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(title)}</title>
<style>
:root {{
  color-scheme: light;
  --bg: #f5f7fb; --panel: #ffffff; --ink: #172033; --muted: #64748b; --line: #e2e8f0;
  --accent: #14532d; --shadow: 0 12px 30px rgba(15, 23, 42, .08);
  --good: #15803d; --warn: #b45309; --bad: #b91c1c;
}}
* {{ box-sizing: border-box; }}
html {{ scroll-behavior: smooth; }}
body {{ margin: 0; background: var(--bg); color: var(--ink);
  font: 14px/1.5 ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif; }}
a {{ color: #1d4ed8; text-decoration: none; }}
a:hover {{ text-decoration: underline; }}
code {{ font: 12px ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  background: #eef2f7; border-radius: 4px; padding: 1px 5px; }}
header.hero {{ background: linear-gradient(135deg, #0f172a 0%, #1e3a5f 55%, #14532d 100%);
  color: white; padding: 34px 28px 30px; }}
.hero-inner {{ max-width: 1500px; margin: 0 auto; }}
.eyebrow {{ text-transform: uppercase; letter-spacing: .14em; font-size: 11px; font-weight: 700;
  opacity: .8; }}
h1 {{ margin: 6px 0 10px; font-size: clamp(28px, 4vw, 42px); line-height: 1.08; }}
.hero-meta {{ display: flex; flex-wrap: wrap; gap: 8px 18px; align-items: center; color: #dbeafe;
  font-size: 13px; }}
.hero-meta code {{ background: rgba(255,255,255,.14); color: #fff; }}
main {{ max-width: 1500px; margin: 0 auto; padding: 24px 28px 60px; }}
section {{ margin-top: 28px; }}
h2 {{ margin: 0 0 12px; font-size: 21px; letter-spacing: -.01em; }}
h3 {{ margin: 18px 0 8px; font-size: 16px; }}
.lede {{ color: var(--muted); margin: -4px 0 14px; }}
.cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; }}
.card {{ background: var(--panel); border: 1px solid var(--line); border-radius: 14px;
  padding: 16px 18px; box-shadow: var(--shadow); }}
.card-label {{ color: var(--muted); font-size: 12px; font-weight: 700; text-transform: uppercase;
  letter-spacing: .08em; }}
.card-value {{ font-size: 30px; font-weight: 800; letter-spacing: -.03em; margin: 4px 0; }}
.card-sub {{ color: var(--muted); font-size: 12.5px; }}
.card-good {{ border-top: 4px solid #16a34a; }}
.card-warn {{ border-top: 4px solid #d97706; }}
.card-baseline {{ border-top: 4px solid #2563eb; }}
.panel {{ background: var(--panel); border: 1px solid var(--line); border-radius: 14px;
  padding: 16px; box-shadow: var(--shadow); }}
.legend {{ display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin: 0 0 12px;
  color: var(--muted); font-size: 12px; }}
.scale {{ display: flex; height: 10px; width: 210px; border-radius: 999px; overflow: hidden; }}
.scale span {{ flex: 1; }}
.legend .great {{ background: #bbf7d0; }} .legend .good {{ background: #dcfce7; }}
.legend .fair {{ background: #fef3c7; }} .legend .poor {{ background: #ffedd5; }}
.legend .bad {{ background: #fee2e2; }}
.table-wrap {{ overflow-x: auto; border-radius: 12px; border: 1px solid var(--line); background: var(--panel); }}
table {{ width: 100%; border-collapse: collapse; }}
th, td {{ padding: 9px 10px; border-bottom: 1px solid var(--line); text-align: left; vertical-align: middle; }}
thead th {{ background: #f8fafc; color: #475569; font-size: 11px; text-transform: uppercase;
  letter-spacing: .06em; position: sticky; top: 0; z-index: 1; }}
tbody tr:last-child th, tbody tr:last-child td {{ border-bottom: 0; }}
tbody tr:hover {{ background: #f8fafc; }}
.num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
.heatmap-table {{ min-width: 1180px; }}
.heatmap-table th, .heatmap-table td {{ text-align: center; }}
.heatmap-table th.component-cell, .heatmap-table td.rank-cell {{ text-align: left; }}
.component-cell a {{ font-weight: 700; color: var(--ink); }}
.component-meta {{ color: var(--muted); font-size: 11.5px; margin-top: 2px; }}
.rank-cell {{ white-space: nowrap; font-weight: 700; }}
.score-cell {{ font-weight: 800; font-size: 15px; }}
.score-main {{ display: inline-block; min-width: 44px; }}
.heat-cell {{ min-width: 74px; }}
.cell-main {{ display: block; font-weight: 700; font-size: 14px; }}
.cell-sub {{ display: block; font-size: 10.5px; opacity: .78; white-space: nowrap; }}
.cell-delta {{ display: block; margin-top: 3px; font-size: 10.5px; }}
.heat-cell.great, .score-cell.great, .detail-score.great {{ background: #bbf7d0; color: #052e16; }}
.heat-cell.good, .score-cell.good, .detail-score.good {{ background: #dcfce7; color: #14532d; }}
.heat-cell.fair, .score-cell.fair, .detail-score.fair {{ background: #fef3c7; color: #78350f; }}
.heat-cell.poor, .score-cell.poor, .detail-score.poor {{ background: #ffedd5; color: #7c2d12; }}
.heat-cell.bad, .score-cell.bad, .detail-score.bad {{ background: #fee2e2; color: #7f1d1d; }}
.heat-cell.missing, .score-cell.missing, .detail-score.missing {{ background: #f1f5f9; color: #475569; }}
.heat-cell.n/a {{ background: repeating-linear-gradient(135deg, #f8fafc, #f8fafc 5px, #eef2f7 5px, #eef2f7 10px);
  color: #94a3b8; }}
.badge {{ display: inline-block; border-radius: 999px; padding: 2px 8px; font-size: 11px;
  font-weight: 700; white-space: nowrap; }}
.status-scored {{ background: #dcfce7; color: #166534; }}
.status-provisional {{ background: #fef3c7; color: #92400e; }}
.status-unscored {{ background: #e2e8f0; color: #475569; }}
.delta {{ display: inline-block; border-radius: 999px; padding: 1px 6px; font-size: 11px;
  font-weight: 700; white-space: nowrap; }}
.delta-good {{ background: #dcfce7; color: #166534; }}
.delta-bad {{ background: #fee2e2; color: #991b1b; }}
.delta-neutral {{ background: #e2e8f0; color: #475569; }}
.muted {{ color: var(--muted); }}
.callout {{ border-radius: 12px; padding: 13px 16px; margin: 0 0 14px; border: 1px solid var(--line);
  background: #f8fafc; }}
.callout.baseline {{ background: #eff6ff; border-color: #bfdbfe; }}
.callout.warning {{ background: #fffbeb; border-color: #fde68a; }}
.callout.info {{ background: #f0fdf4; border-color: #bbf7d0; }}
.callout ul {{ margin: 8px 0 0; padding-left: 20px; }}
.presence-changes {{ display: grid; gap: 6px; margin-bottom: 12px; }}
.changes-table {{ min-width: 920px; }}
.family-deltas {{ min-width: 420px; }}
.family-chip {{ display: inline-flex; align-items: center; gap: 5px; border: 1px solid var(--line);
  border-radius: 999px; padding: 2px 6px 2px 9px; margin: 2px 4px 2px 0; background: #fff; font-size: 11px; }}
.chip-label {{ color: var(--muted); }}
.revision-change {{ color: var(--muted); font-size: 12.5px; margin: 4px 0 12px; }}
.trend-table {{ min-width: 760px; }}
.spark-cell {{ min-width: 145px; }}
.spark {{ width: 132px; height: 36px; display: block; }}
.observations-table {{ min-width: 620px; }}
.family-chips {{ margin-bottom: 12px; }}
.component-details {{ display: grid; gap: 8px; }}
.component-detail {{ background: var(--panel); border: 1px solid var(--line); border-radius: 12px;
  overflow: hidden; }}
.component-detail summary {{ cursor: pointer; padding: 11px 14px; display: flex; flex-wrap: wrap;
  align-items: center; gap: 8px 12px; list-style: none; }}
.component-detail summary::-webkit-details-marker {{ display: none; }}
.component-detail summary::before {{ content: "▸"; color: var(--muted); }}
.component-detail[open] summary::before {{ content: "▾"; }}
.detail-rank {{ color: var(--muted); font-weight: 700; }}
.detail-name {{ font-weight: 700; }}
.detail-score {{ margin-left: auto; border-radius: 8px; padding: 2px 9px; font-weight: 800; }}
.detail-delta {{ color: var(--muted); font-size: 11.5px; flex-basis: 100%; padding-left: 20px; }}
.detail-body {{ padding: 0 14px 14px 32px; }}
.detail-meta, .detail-paths {{ margin: 6px 0; color: #334155; }}
.detail-paths code {{ margin-right: 4px; }}
.detail-table {{ min-width: 760px; }}
footer {{ max-width: 1500px; margin: 0 auto; padding: 0 28px 32px; color: var(--muted); font-size: 12px; }}
@media (max-width: 700px) {{
  header.hero {{ padding: 24px 18px; }}
  main {{ padding: 18px 14px 44px; }}
  footer {{ padding: 0 14px 24px; }}
  .detail-score {{ margin-left: 0; }}
}}
@media print {{
  body {{ background: #fff; }}
  .panel, .card, .table-wrap {{ box-shadow: none; }}
  details.component-detail {{ break-inside: avoid; }}
  details.component-detail:not([open]) > .detail-body {{ display: none; }}
}}
</style>
</head>
<body>
<header class="hero">
  <div class="hero-inner">
    <div class="eyebrow">Sofa · quality review</div>
    <h1>Code quality heatmap</h1>
    <div class="hero-meta">
      <span>Revision <code>{_esc(revision)}</code></span>
      <span>Generated {_esc(generated)}</span>
      <span>{_esc(previous_line)}</span>
      <span>Component map: {_esc(map_origin)} · {_esc(map_count)} components</span>
      {errors_badge}
    </div>
  </div>
</header>
<main>
  <section class="cards" aria-label="Summary">
    {''.join(cards)}
  </section>

  <section id="current">
    <h2>Current quality heatmap</h2>
    <p class="lede">Composite and family scores are relative within this project (0–100, higher is cleaner).
      Raw smell density is weighted observations per inspected KLOC (lower is better); the composite score is
      the weighted average over inspected families. Click a component name for its detail breakdown.</p>
    <div class="legend" aria-label="Score color legend">
      <span>Needs attention</span>
      <span class="scale" aria-hidden="true"><span class="bad"></span><span class="poor"></span><span class="fair"></span><span class="good"></span><span class="great"></span></span>
      <span>Clean · higher is better · density lower is better</span>
    </div>
    <div class="table-wrap">
      <table class="heatmap-table">
        <thead><tr>
          <th scope="col">Rank</th><th scope="col">Component</th><th scope="col">Score</th>
          <th scope="col">Status</th><th scope="col" class="num">Coverage</th>{family_headers}
        </tr></thead>
        <tbody>
          {''.join(heat_rows) or '<tr><td colspan="12" class="muted">No components in this snapshot.</td></tr>'}
        </tbody>
      </table>
    </div>
  </section>

  <section id="changes">
    <h2>Changes since the previous scan</h2>
    {''.join(changes_html)}
  </section>

  <section id="trends">
    <h2>Trends</h2>
    {trend_html}
  </section>

  <section id="observations">
    <h2>Smell observations</h2>
    {obs_html}
  </section>

  <section id="components">
    <h2>Component details</h2>
    <div class="component-details">
      {details_html or '<div class="callout info">No component details are available.</div>'}
    </div>
  </section>
</main>
<footer>
  Generated by <code>sofa.quality_html</code> from {_esc(current.get("schema") and "schema v" + str(current.get("schema")) or "quality snapshot")} ·
  {_esc(len(components))} components · {_esc(len(observations))} observations · self-contained report (no external assets).
</footer>
</body>
</html>
"""


def _find_quality_dir(source):
    path = Path(source)
    if path.is_file():
        if path.name == LATEST_FILE or (path.parent / "heatmaps").is_dir():
            return path.parent
        if path.parent.name == "heatmaps":
            return path.parent.parent
        return None
    if path.is_dir():
        if (path / ".sofa" / "quality" / LATEST_FILE).is_file():
            return path / ".sofa" / "quality"
        if (path / LATEST_FILE).is_file():
            return path
        if path.name == "quality" and (path / "heatmaps").is_dir():
            return path
    return None


def _history_from_dir(quality_dir):
    folder = quality_dir / "heatmaps"
    if not folder.is_dir():
        return []
    snapshots = []
    for path in sorted(folder.glob("*.json")):
        try:
            snapshots.append(_strip_private(_read_json(path)))
        except ValueError:
            continue
    return snapshots


def load_render_inputs(source, previous_path=None):
    """Load current snapshot, previous snapshot and prior history from a project, quality dir or JSON."""
    source = Path(source)
    if source.is_file():
        current = _read_json(source)
        quality_dir = _find_quality_dir(source)
        history = _history_from_dir(quality_dir) if quality_dir is not None else []
        output_default = source.parent / HTML_REPORT_FILE if source.name == LATEST_FILE else source.with_suffix(".html")
    else:
        quality_dir = _find_quality_dir(source)
        if quality_dir is None:
            raise ValueError(f"no quality heatmap snapshot found under {source}; run `sofa quality scan` first")
        current_path = quality_dir / LATEST_FILE
        if not current_path.is_file():
            heatmaps = sorted((quality_dir / "heatmaps").glob("*.json")) if (quality_dir / "heatmaps").is_dir() else []
            if not heatmaps:
                raise ValueError(f"no quality heatmap snapshot found under {source}; run `sofa quality scan` first")
            current_path = heatmaps[-1]
        current = _read_json(current_path)
        history = _history_from_dir(quality_dir)
        output_default = quality_dir / HTML_REPORT_FILE

    identity = (current.get("generated_at"), current.get("revision"))
    current_at = str(current.get("generated_at") or "")
    prior = []
    for item in history:
        if (item.get("generated_at"), item.get("revision")) == identity:
            continue
        if current_at and str(item.get("generated_at") or "") > current_at:
            continue
        prior.append(item)
    previous = None
    if previous_path is not None:
        previous = _read_json(Path(previous_path))
    elif prior:
        comparable = [item for item in prior if str(item.get("generated_at") or "") <= str(current.get("generated_at") or "")]
        candidates = comparable or prior
        candidates.sort(key=lambda item: (str(item.get("generated_at") or ""), str(item.get("revision") or "")))
        previous = candidates[-1]
    return current, previous, prior, output_default


def render_repo_html(source=".", previous=None):
    """Return the rendered HTML presentation for the snapshot under ``source``."""
    current, previous_snapshot, history, _default_output = load_render_inputs(source, previous)
    return render_html(current, previous_snapshot, history)


def write_html(source=".", output=None, previous=None):
    """Render the snapshot under ``source`` and write the HTML file; return the output path."""
    current, previous_snapshot, history, default_output = load_render_inputs(source, previous)
    rendered = render_html(current, previous_snapshot, history)
    destination = Path(output) if output else default_output
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(rendered, encoding="utf-8", newline="\n")
    return destination


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Render a quality heatmap JSON snapshot as a self-contained HTML report.")
    parser.add_argument("source", nargs="?", default=".",
                        help="project root, quality directory or snapshot JSON file")
    parser.add_argument("-o", "--output", help="output HTML path (default: report.html beside the snapshot)")
    parser.add_argument("--previous", help="explicit previous snapshot JSON for the change section")
    args = parser.parse_args(argv)
    try:
        destination = write_html(args.source, args.output, args.previous)
    except (ValueError, OSError) as exc:
        print(f"quality html: {exc}", file=sys.stderr)
        return 1
    print(destination)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
