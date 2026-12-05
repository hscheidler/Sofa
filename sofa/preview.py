"""Preview selected source entries; do not infer a work class or create any records."""

import re


def source_entries(snapshot):
    lines = snapshot.decode("utf-8-sig").splitlines()
    headings = []
    start = None
    fence = None

    def entry(end):
        text = "\n".join(lines[start:end]).rstrip()
        title = re.sub(r"^(?:[-*+]|\d+[.)])\s+(?:\[ \]\s+)?", "", lines[start])
        return {"line": start + 1, "end_line": start + len(text.splitlines()),
                "heading": [s for _, s in headings], "title": title, "text": text}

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
        bullet = re.match(r"^(?:[-*+]|\d+[.)])\s+", line)
        if not (heading or bullet):
            continue
        if start is not None:
            yield entry(index)
            start = None
        if heading:
            depth = len(heading[1])
            headings = [(n, h) for n, h in headings if n < depth] + [(depth, heading[2])]
        elif not any(h.startswith("Not Tasks") for _, h in headings) and not re.match(
                r"^[-*+] \[[xX]\]", line):
            start = index
    if start is not None:
        yield entry(len(lines))


def preview_entries(snapshot, profile, selected):
    entries = list(source_entries(snapshot))
    records = []
    pool = profile["budgets"]["projects"]["chufu"]["pool"]
    queue = profile["import"]["into"]
    for number in dict.fromkeys(selected):
        match = next((e for e in entries if e["line"] <= number <= e["end_line"]), None)
        if not match:
            raise ValueError(f"TODO.md:{number} is not inside a previewable list entry")
        if any(record["source"]["line"] == match["line"] for record in records):
            continue
        records.append({
            "source": {"file": "TODO.md", **{k: match[k] for k in ("line", "end_line", "heading")}},
            "proposed": {"title": match["title"], "description": match["text"],
                         "labels": ["sofa:q-" + queue], "metadata": {"sofa": {"schema_version": 1}}},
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
