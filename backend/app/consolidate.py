"""Plan a confirmed concept merge without inferring synonyms or losing evidence."""
from collections import defaultdict


def union(*groups):
    return list(dict.fromkeys(x for group in groups for x in group if x))


def signature(edge):
    return (edge["a"], edge["rel"], edge["b"], edge.get("condition", ""),
            edge.get("original_rel") if edge["rel"] == "习题关联" else None)


def plan(source, target, edges):
    changes = []

    def update(kind, old, /, **patch):
        new = dict(old, **patch)
        if new != old:
            new["version"] = old.get("version", 0) + 1
            changes.append((kind, old, new))

    a, b = source["id"], target["id"]
    groups = defaultdict(list)
    loops = []
    for old in edges:
        if not old.get("active"):
            continue
        edge = dict(old)
        for end in ("a", "b"):
            if old[end] == a:
                edge[end] = b
        if edge != old and edge["a"] == edge["b"]:
            loops.append(old)
            update("edge", old, active=False, collapsed_into=b)
        else:
            groups[signature(edge)].append((old, edge))

    for group in groups.values():
        if all(old == new for old, new in group):
            continue
        # Prefer the existing target edge. Keep the old record for every retired id.
        group.sort(key=lambda pair: (pair[0] != pair[1], pair[0]["id"]))
        old, kept = group[0]
        refs = union(*(e["refs"] for _, e in group))
        kept["refs"] = refs
        if len(group) > 1:
            kept["merged_edges"] = union(kept.get("merged_edges", []),
                                         [e["id"] for e, _ in group[1:]])
            kept["verified"] = all(e.get("verified", False) for e, _ in group)
        update("edge", old, **kept)
        for duplicate, _ in group[1:]:
            update("edge", duplicate, active=False, merged_into=kept["id"])

    update("node", source, active=False, merged_into=b)
    aliases = union(target["aliases"].split("|"), [source["name"], source["en"]],
                    source["aliases"].split("|"))
    entries = list(target["entries"])
    for entry in source["entries"]:
        if entry not in entries:
            entries.append(entry)
    refs = union(target["refs"], source["refs"],
                 [target.get("definition_ref"), source.get("definition_ref")])
    update("node", target, aliases="|".join(aliases), entries=entries, refs=refs,
           library_refs=union(target.get("library_refs", []), source.get("library_refs", [])),
           merged_nodes=union(target.get("merged_nodes", []), [a]),
           collapsed_edges=union(target.get("collapsed_edges", []), [e["id"] for e in loops]),
           collapsed_refs=union(target.get("collapsed_refs", []), source.get("collapsed_refs", []),
                                *(e["refs"] for e in loops)))
    return changes
