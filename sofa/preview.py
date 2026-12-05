"""Preview selected source entries; do not infer a work class or create any records."""

import re


def source_entries(snapshot):
    lines = snapshot.decode("utf-8-sig").splitlines()
    sections = []
    bullets = []
    fence = None
    bullet = r"^(?:[-*+]|\d+[.)])\s+"
    for index, line in enumerate(lines):
        marker = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence:
            if re.fullmatch(r"\s*" + fence[0] + "{" + str(len(fence)) + r",}\s*", line):
                fence = None
            continue
        if marker:
            fence = marker[1]
            continue
        heading = re.match(r"^(#{1,6})\s+(.+)$", line)
        if heading:
            bullets = []
            sections.append((index, len(heading[1]), heading[2], bullets))
        elif re.match(bullet, line):
            if not sections:
                sections.append((-1, 0, "", bullets))
            bullets.append(index)

    ancestors = []
    for i, (start, depth, heading, bullets) in enumerate(sections):
        end, next_depth = sections[i + 1][:2] if i + 1 < len(sections) else (len(lines), 0)
        ancestors = [a for a in ancestors if a[0] < depth]
        intro = "\n".join(lines[start + 1:bullets[0] if bullets else end]).strip()
        ancestors.append((depth, heading, intro))
        headings = [h for _, h, _ in ancestors if h]
        if any(h.startswith("Not Tasks") for h in headings):
            continue
        context = [s for _, _, s in ancestors if s]
        # Chufu's "Possible Issues" are narratives: symptom, implications and current handling
        # describe one finding, not three independent work items.
        narrative = bullets and lines[bullets[0]].startswith("- **What happens:**")
        if narrative or (not bullets and depth > 1 and next_depth <= depth):
            ranges = [(start, end, heading)]
            context = [s for _, _, s in ancestors[:-1] if s]
        else:
            ranges = [(b, stop, re.sub(bullet + r"(?:\[ \]\s+)?", "", lines[b]))
                      for b, stop in zip(bullets, [*bullets[1:], end])
                      if not re.match(r"^[-*+] \[[xX]\]", lines[b])]
        for first, stop, title in ranges:
            text = "\n".join(lines[first:stop]).rstrip()
            yield {"line": first + 1, "end_line": first + len(text.splitlines()),
                   "heading": headings, "context": context, "title": title, "text": text}


def select_entries(entries, selected):
    chosen = {}
    for number in selected:
        match = next((e for e in entries if e["line"] <= number <= e["end_line"]), None)
        if not match:
            raise ValueError(f"TODO.md:{number} is not inside a previewable entry")
        chosen[match["line"]] = match
    return chosen.values()


def proposed_issue(entry, queue):
    # Beads bounds the title. The original title and its continuation remain in the description.
    return {"title": entry["title"][:255], "description": entry["text"], "issue_type": "chore",
            "labels": ["sofa:q-" + queue], "metadata": {"sofa": {"schema_version": 1}}}


def preview_entries(snapshot, profile, selected):
    entries = list(source_entries(snapshot))
    records = []
    pool = profile["budgets"]["projects"]["chufu"]["pool"]
    queue = profile["import"]["into"]
    for match in select_entries(entries, selected):
        records.append({
            "source": {"file": "TODO.md", **{k: match[k] for k in ("line", "end_line", "heading", "context")}},
            "proposed": proposed_issue(match, queue),
            "work_class": "unclassified", "budget_pool": pool, "possible_routes_from": queue,
        })
    routes = [{k: v for k, v in p.items() if k in {
        "name", "in", "graph", "out", "out_by_class", "routes", "resume_at", "loop_back",
        "before_merge", "on_correction_limit",
    }} for p in profile["processes"]]
    gate = profile["human_gate"]
    return {"entries": records, "possible_routes": routes,
            "human_gate": {"approved": "resume waiter", "timeout": gate["on_timeout"],
                           "denied": gate["on_denial"]}}
