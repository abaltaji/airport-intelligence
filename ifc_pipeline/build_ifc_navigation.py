"""Airport Intelligence v0.7.1 — provisional directed room-level navigation.

Run from project root:
    .venv/Scripts/python.exe ifc_pipeline/build_ifc_navigation.py

Sources: IFC.AccessGraphByPath(spatialConnections=True) + optional existing
analytical_adjacency_report.json. IFC geometry discovers connectivity; this
script's explicit, EDITABLE policy describes provisional directions only.
"""

import csv
import hashlib
import json
from collections import defaultdict, deque
from pathlib import Path

from topologicpy.IFC import IFC
from topologicpy.TGraph import TGraph

ROOT = Path(__file__).resolve().parents[1]
IFC_PATH = ROOT / "data" / "inputs" / "departure_test.ifc"
BASE = ROOT / "outputs" / "ifc_extraction" / IFC_PATH.stem
OUT = BASE / "navigation"
ADJACENCY_PATH = BASE / "analytical_model" / "analytical_adjacency_report.json"
POLICY_PATH = ROOT / "data" / "inputs" / "departure_navigation_policy.json"

# This policy is an example departure-operating scenario, NOT permission
# information extracted from IFC. A real operator must validate it.
POLICY_TEMPLATE = {
    "version": "0.7.1-provisional",
    "scenario": "provisional_departures",
    "status": "ASSUMED_NOT_VERIFIED",
    "notes": [
        "IFC openings determine the physical candidate edges; policies determine directions.",
        "No direction or passenger permission is inferred from geometry.",
        "Review against actual airport operations before calling any route permitted.",
        "Check-in is a side branch; the example main route does not require entering it.",
    ],
    "rules": [
        {"a": "ENT", "b": "HALL", "travel": ["ENT>HALL"]},
        {"a": "HALL", "b": "PRESEC", "travel": ["HALL>PRESEC"]},
        {"a": "PRESEC", "b": "SEC", "travel": ["PRESEC>SEC"]},
        {"a": "SEC", "b": "POSTSEC", "travel": ["SEC>POSTSEC"]},
        {"a": "POSTSEC", "b": "PASS", "travel": ["POSTSEC>PASS"]},
        {"a": "PASS", "b": "PIER", "travel": ["PASS>PIER"]},
        {"a": "PIER", "b": "GATE", "travel": ["PIER>GATE"]},
        {"a": "HALL", "b": "CHECK", "travel": ["HALL>CHECK", "CHECK>HALL"]},
        {"a": "PRESEC", "b": "WC", "travel": ["PRESEC>WC", "WC>PRESEC"]},
        {"a": "POSTSEC", "b": "CAFE", "travel": ["POSTSEC>CAFE", "CAFE>POSTSEC"]},
        {"a": "PASS", "b": "LOUNGE", "travel": ["PASS>LOUNGE", "LOUNGE>PASS"]},
    ],
}

# IFC labels are classified by explicit room CODE ONLY, not guessed by index.
# Unrecognized room names raise an error rather than silently assigning roles.
KNOWN_ROLES = {
    "ENT", "HALL", "CHECK", "PRESEC", "SEC", "POSTSEC", "PASS",
    "LOUNGE", "PIER", "GATE", "WC", "CAFE",
}


def save_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def role_from_label(value):
    token = str(value or "").strip().upper().split("-", 1)[0]
    return token if token in KNOWN_ROLES else None


def extract_ifc_graph():
    print("[1/5] TopologicPy: extracting spatial access graph from IFC...", flush=True)
    graph = IFC.AccessGraphByPath(
        path=str(IFC_PATH),
        semanticConnections=False,
        spatialConnections=True,
        dictionaryMode="Full",
        silent=False,
    )
    if graph is None:
        raise RuntimeError("TopologicPy did not return an access graph")

    raw_nodes = TGraph.Vertices(graph, asTopologic=False) or []
    raw_edges = TGraph.Edges(graph, asTopologic=False) or []
    if not raw_nodes:
        raise RuntimeError("IFC access graph contains zero vertices")

    nodes = []
    for position, v in enumerate(raw_nodes):
        d = v.get("dictionary") or {}
        code = d.get("IFC_name") or ""
        role = role_from_label(code)
        if role is None:
            raise ValueError(
                f"Unclassified IFC space at vertex {position}: IFC_name={code!r}, "
                f"IFC_long_name={d.get('IFC_long_name')!r}. "
                "Extend KNOWN_ROLES or add an explicit classification map."
            )
        guid = d.get("IFC_global_id")
        if not guid:
            raise ValueError(f"IFC node {code!r} lacks IFC_global_id")
        nodes.append({
            "index": int(v.get("index", position)),
            "guid": guid,
            "code": code,
            "role": role,
            "name": d.get("IFC_long_name") or code,
        })

    by_index = {n["index"]: n for n in nodes}
    by_role = defaultdict(list)
    for n in nodes:
        by_role[n["role"]].append(n)
    duplicates = {k: v for k, v in by_role.items() if len(v) != 1}
    if duplicates:
        raise ValueError(
            "This proof-of-concept policy expects one space per role. "
            "For a real airport, use per-space IFC GUID policies. "
            f"Non-unique roles: {sorted(duplicates)}"
        )

    connections = defaultdict(list)
    for e in raw_edges:
        src, dst = e.get("src"), e.get("dst")
        if src not in by_index or dst not in by_index:
            raise ValueError(f"Edge endpoints {src}, {dst} not found in IFC vertices")
        if src == dst:
            continue
        a, b = by_index[src], by_index[dst]
        key = tuple(sorted((a["guid"], b["guid"])))
        d = e.get("dictionary") or {}
        connections[key].append({
            "connector_id": d.get("connector_id"),
            "connector_guid": d.get("IFC_global_id"),
            "connector_type": d.get("connector_type"),
            "access_type": d.get("access_type"),
            "filling_id": d.get("filling_id"),
            "relationship_source": d.get("relationship_source"),
        })

    print(f"      Spaces: {len(nodes)} | opening edges: {len(raw_edges)} "
          f"| unique space pairs: {len(connections)}")
    return nodes, connections, raw_edges


def get_policy():
    if not POLICY_PATH.exists():
        save_json(POLICY_PATH, POLICY_TEMPLATE)
        print(f"      Created REVIEWABLE provisional policy: {POLICY_PATH}")
    policy = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
    if policy.get("status") != "ASSUMED_NOT_VERIFIED":
        raise ValueError("Policy status must remain ASSUMED_NOT_VERIFIED until separately validated")
    return policy


def shortest_route(outgoing, start, goal):
    q = deque([start])
    parents = {start: None}
    while q:
        here = q.popleft()
        if here == goal:
            route = []
            while here is not None:
                route.append(here)
                here = parents[here]
            return list(reversed(route))
        for nxt in outgoing[here]:
            if nxt not in parents:
                parents[nxt] = here
                q.append(nxt)
    return None


def main():
    if not IFC_PATH.exists():
        raise FileNotFoundError(f"Missing IFC: {IFC_PATH}")
    OUT.mkdir(parents=True, exist_ok=True)

    nodes, connections, raw_edges = extract_ifc_graph()
    print("[2/5] Loading explicit PROVISIONAL direction policy...", flush=True)
    policy = get_policy()
    role_to_node = {n["role"]: n for n in nodes}
    rules_by_pair = {}
    for r in policy["rules"]:
        if r["a"] not in role_to_node or r["b"] not in role_to_node:
            raise ValueError(f"Policy mentions missing role: {r}")
        key = frozenset((r["a"], r["b"]))
        if len(key) != 2 or key in rules_by_pair:
            raise ValueError(f"Duplicate/invalid policy rule: {r}")
        permitted = set(r["travel"])
        allowed = {f"{r['a']}>{r['b']}", f"{r['b']}>{r['a']}"}
        if not permitted or not permitted.issubset(allowed):
            raise ValueError(f"Invalid direction tokens: {r}")
        rules_by_pair[key] = permitted

    print("[3/5] Building directed navigation graph...", flush=True)
    candidate_edges = []
    directed_edges = []
    missing_policy_pairs = []
    for (ga, gb), evidence in sorted(connections.items()):
        a = next(n for n in nodes if n["guid"] == ga)
        b = next(n for n in nodes if n["guid"] == gb)
        key = frozenset((a["role"], b["role"]))
        rule = rules_by_pair.get(key)
        candidate_edges.append({
            "space_a_guid": ga, "space_b_guid": gb,
            "space_a": a["role"], "space_b": b["role"],
            "opening_count": len(evidence), "opening_evidence": evidence,
            "passenger_permission": "UNVERIFIED",
        })
        if rule is None:
            missing_policy_pairs.append(f"{a['role']}--{b['role']}")
            continue
        for token in sorted(rule):
            src_role, dst_role = token.split(">")
            src = role_to_node[src_role]
            dst = role_to_node[dst_role]
            directed_edges.append({
                "src": src["index"], "dst": dst["index"],
                "source_guid": src["guid"], "target_guid": dst["guid"],
                "source": src_role, "target": dst_role,
                "directed": True,
                "permission_status": "ASSUMED_NOT_VERIFIED",
                "evidence_connector_ids": sorted(
                    [e["connector_id"] for e in evidence if isinstance(e["connector_id"], int)]
                ),
            })

    actual_keys = {frozenset((e["space_a"], e["space_b"])) for e in candidate_edges}
    unused_policy = [sorted(k) for k in rules_by_pair if k not in actual_keys]
    if missing_policy_pairs or unused_policy:
        # Fail closed: do not silently allow new IFC connections or fake absent ones.
        raise ValueError(
            f"IFC/policy mismatch: unconfigured IFC pairs={missing_policy_pairs}, "
            f"policy pairs not in IFC={unused_policy}. Update policy only after reviewing IFC."
        )

    # Preserve exactly one room node per original IFC space and explicit directed arcs.
    ordered_nodes = sorted(nodes, key=lambda n: n["index"])
    if [n["index"] for n in ordered_nodes] != list(range(len(ordered_nodes))):
        raise ValueError("Unexpected non-contiguous TGraph vertex indices")
    tvertices = [
        {"id": n["guid"], "x": float(i), "y": 0.0, "z": 0.0,
         "dictionary": {"label": n["name"], "role": n["role"],
                        "IFC_global_id": n["guid"], "IFC_name": n["code"]}}
        for i, n in enumerate(ordered_nodes)
    ]
    tedges = [
        {"src": e["src"], "dst": e["dst"], "directed": True,
         "dictionary": {"permission_status": e["permission_status"],
                        "evidence_connector_ids": e["evidence_connector_ids"]}}
        for e in directed_edges
    ]
    tgraph = TGraph.ByVerticesEdges(
        vertices=tvertices, edges=tedges, directed=True,
        allowSelfLoops=False, allowParallelEdges=False,
    )
    if tgraph is None:
        raise RuntimeError("TGraph.ByVerticesEdges failed")
    extracted_edges = TGraph.Edges(tgraph, asTopologic=False) or []
    if len(extracted_edges) != len(directed_edges):
        raise RuntimeError(
            f"TGraph edge-count mismatch: {len(extracted_edges)} vs {len(directed_edges)}"
        )
    # Directionality must be checked, not assumed from constructor arguments.
    seen = {(int(e["src"]), int(e["dst"])) for e in extracted_edges}
    expected = {(e["src"], e["dst"]) for e in directed_edges}
    if seen != expected or any(e.get("directed") is not True for e in extracted_edges):
        raise RuntimeError("TGraph did not preserve expected directed arcs")

    print("[4/5] IFC evidence reconciliation and route checks...", flush=True)
    conflicts = []
    adjacency_only = []
    access_only = []
    if ADJACENCY_PATH.exists():
        adj = json.loads(ADJACENCY_PATH.read_text(encoding="utf-8"))
        conflicts = adj.get("opening_conflicts", [])
        comp = adj.get("comparison", {})
        adjacency_only = comp.get("adjacency_only", [])
        access_only = comp.get("access_only", [])

    conflict_guids = {c.get("reference_opening_id") for c in conflicts}
    flagged = []
    for e in candidate_edges:
        ids = [x.get("connector_guid") for x in e["opening_evidence"]]
        e["opening_projection_conflict"] = any(v in conflict_guids for v in ids)
        if e["opening_projection_conflict"]:
            flagged.append(f"{e['space_a']}--{e['space_b']}")

    outgoing = defaultdict(list)
    for e in directed_edges:
        outgoing[e["source"]].append(e["target"])
    route = shortest_route(outgoing, "ENT", "GATE")
    main_order = ["ENT", "HALL", "PRESEC", "SEC", "POSTSEC", "PASS", "PIER", "GATE"]
    ordered = bool(route) and all(
        route.index(main_order[i]) < route.index(main_order[i+1])
        for i in range(len(main_order) - 1)
    ) if route and all(x in route for x in main_order) else False

    # We deliberately do not call this fully validated or C01/C02 PASS.
    report = {
        "engine": "TopologicPy IFC.AccessGraphByPath + TGraph.ByVerticesEdges",
        "source_ifc": str(IFC_PATH),
        "source_ifc_sha256": hashlib.sha256(IFC_PATH.read_bytes()).hexdigest(),
        "scenario": policy.get("scenario"),
        "run_status": "PROVISIONAL",
        "graph_type": "directed_passenger_navigation_scenario",
        "permission_evidence": "ASSUMED_NOT_VERIFIED",
        "node_count": len(nodes),
        "raw_ifc_access_edge_count": len(raw_edges),
        "unique_candidate_access_pairs": len(candidate_edges),
        "directed_navigation_arc_count": len(directed_edges),
        "nodes": ordered_nodes,
        "candidate_access_pairs": candidate_edges,
        "edges": directed_edges,
        "main_route_roles": route,
        "main_route_exists_under_assumptions": bool(route),
        "main_route_order_under_assumptions": ordered,
        "adjacency_only_pairs_for_review": adjacency_only,
        "access_only_pairs_for_review": access_only,
        "opening_projection_conflicts_from_analytical_model": len(conflicts),
        "candidate_access_pairs_with_conflicting_openings": flagged,
        "limitations": [
            "IFC openings are candidate connections, not evidence of passenger authorization.",
            "Every directed navigation arc is an explicit provisional policy assumption.",
            "One IFC space per functional role is required by this prototype script.",
            "This is a room-level graph; it does not measure walkable distance or accessibility.",
            "No geometric visibility calculation has been performed.",
            "Do not send provisional route success as a verified C01/C02 compliance pass.",
        ],
    }
    save_json(OUT / "navigation_graph.json", report)
    save_json(OUT / "navigation_tgraph.json", TGraph.JSONData(tgraph))
    with (OUT / "navigation_edges.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "source", "target", "source_guid", "target_guid",
            "permission_status", "evidence_connector_ids",
        ])
        writer.writeheader()
        for e in directed_edges:
            writer.writerow({k: e[k] for k in writer.fieldnames})

    print("[5/5] Finished.")
    print(f"    Nodes: {len(nodes)}")
    print(f"    Physical candidate space pairs: {len(candidate_edges)}")
    print(f"    Directed arcs (PROVISIONAL): {len(directed_edges)}")
    print(f"    Route ENT -> GATE: {' -> '.join(route) if route else 'NOT FOUND'}")
    print(f"    Required checkpoint order under assumptions: {ordered}")
    print(f"    Analytical opening conflicts needing review: {len(conflicts)}")
    print(f"    Output directory: {OUT}")
    print("    Status: PROVISIONAL — passenger permissions NOT VERIFIED")


if __name__ == "__main__":
    main()
