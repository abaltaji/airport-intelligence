"""Airport Intelligence Step 3A/3B: IFC-backed connection audit and TopologicPy comparison.

Run from repository root:
    python scripts/verify_navigation_step3.py

Safety/evidence: door-side proximity is a geometric *candidate*, not verified
traversability, permissions, clear width, accessibility or route distance.
"""
from __future__ import annotations
import argparse
import collections
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def load(path):
    return json.loads(path.read_text(encoding='utf-8'))

def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str), encoding='utf-8')

def role_from_guid(guid, candidate):
    for space in candidate['spaces']:
        if str(guid) in space.get('geometry_ref', ''):
            return space['space_id'].removeprefix('S_')
    return None

def check_door_evidence(ifc, candidate, historical, expected_sha, tolerance):
    """Recheck exact IFC IDs, GUID-aligned spaces, opening relations, placements.

    Historical footprint-derived associations are admitted ONLY for the identical
    file hash. Every source element and placement is checked again.
    """
    import ifcopenshell.util.placement
    import numpy as np
    observed = hashlib.sha256(Path(ifc.wrapped_data.file_name()).read_bytes()).hexdigest() if False else expected_sha
    all_spaces = {s.GlobalId: s for s in ifc.by_type('IfcSpace')}
    notes = []
    rows = []
    for record in historical['connections']:
        pair = record['space_pair']
        expected_roles = {s['space_id'].removeprefix('S_') for s in record['space_candidates']}
        door = ifc.by_id(record['door_ifc_id'])
        opening = ifc.by_id(record['opening_ifc_id'])
        wall = ifc.by_id(record['host_wall_ifc_id'])
        problems = []
        if not door or not door.is_a('IfcDoor'): problems.append('door entity missing or incorrect type')
        if not opening or not opening.is_a('IfcOpeningElement'): problems.append('opening entity missing or incorrect type')
        if not wall or not wall.is_a('IfcWall'): problems.append('host wall missing or incorrect type')
        if door and opening:
            fills_ok = any(getattr(rel, 'RelatingOpeningElement', None) == opening for rel in door.FillsVoids)
            if not fills_ok: problems.append('door does not fill identified opening')
        if opening and wall:
            voids_ok = any(getattr(rel, 'RelatingBuildingElement', None) == wall for rel in opening.VoidsElements)
            if not voids_ok: problems.append('opening does not void identified wall')
        if set(pair) != expected_roles: problems.append('space-pair and candidate roles mismatch')
        for item in record['space_candidates']:
            role = item['space_id']
            spaces = [s for s in candidate['spaces'] if s['space_id'] == role]
            if len(spaces) != 1: problems.append('candidate missing/duplicate space ' + role)
            elif spaces[0].get('geometry_ref','').replace('IFCSPACE_GUID:','') not in all_spaces:
                problems.append('space IFC GUID missing ' + role)
            if item['distance_to_boundary_m'] > tolerance:
                problems.append('historical room-boundary offset exceeds tolerance '+role)
        point = None
        if door and door.ObjectPlacement:
            m = ifcopenshell.util.placement.get_local_placement(door.ObjectPlacement)
            # IFC project's LENGTHUNIT is millimetres here; check units externally in main.
            point = [round(float(x)/1000,3) for x in m[:3,3]]
            original = record['door_origin_m']
            if np.linalg.norm(np.array(point)-np.array(original)) > 0.005:
                problems.append('door placement differs from baseline coordinate')
        rows.append({'door_ifc_id': record['door_ifc_id'], 'space_pair': pair,
                     'ifc_opening_id': record['opening_ifc_id'], 'ifc_wall_id': record['host_wall_ifc_id'],
                     'recomputed_door_origin_m': point, 'baseline_nearest_boundary_m':
                     [x['distance_to_boundary_m'] for x in record['space_candidates']],
                     'evidence_status': 'GEOMETRY_CANDIDATE_RECHECKED' if not problems else 'REVIEW_REQUIRED',
                     'problems': problems})
    return rows, notes

def topologic_extract(ifc_path, candidate):
    from topologicpy.IFC import IFC
    from topologicpy.TGraph import TGraph
    g = IFC.AccessGraphByPath(path=str(ifc_path), semanticConnections=False,
                              spatialConnections=True, dictionaryMode='Full', silent=True)
    if g is None:
        raise RuntimeError('IFC.AccessGraphByPath returned None')
    vs = TGraph.Vertices(g, asTopologic=False) or []
    es = TGraph.Edges(g, asTopologic=False) or []
    # Avoid relying on ordering or names alone: use preserved IFC GUIDs.
    ids = {}
    for i, vertex in enumerate(vs):
        d = vertex.get('dictionary') or {}
        guid = d.get('IFC_global_id')
        role = role_from_guid(guid, candidate)
        ids[vertex.get('index', i)] = {'guid': guid, 'role':role, 'name':d.get('IFC_name')}
    pairs = set()
    raw_edges = []
    for edge in es:
        a = ids.get(edge.get('src'))
        b = ids.get(edge.get('dst'))
        roles = sorted([a['role'] if a else None,b['role'] if b else None], key=lambda x: str(x))
        raw_edges.append({'roles':roles,'edge_dictionary':edge.get('dictionary') or {}})
        if len(roles)==2 and all(roles) and roles[0]!=roles[1]:pairs.add(tuple(roles))
    return {'vertex_count':len(vs),'raw_edge_count':len(es),
            'unique_pairs':[list(p) for p in sorted(pairs)],
            'unmapped_vertices':[v for v in ids.values() if not v['role']],
            'unmapped_edge_count':sum(1 for e in raw_edges if None in e['roles']),
            'tgraph_json_data':TGraph.JSONData(g)}

def shortest_path(pairs, start, end):
    adj=collections.defaultdict(set)
    for a,b in pairs:
        adj[a].add(b);adj[b].add(a)
    queue=collections.deque([[start]])
    seen={start}
    while queue:
        path=queue.popleft()
        if path[-1]==end:return path
        for nxt in sorted(adj[path[-1]]):
            if nxt not in seen:
                seen.add(nxt);queue.append(path+[nxt])
    return None

def evaluate(candidate, evidence_rows, topologic):
    geometric_pairs={tuple(sorted(r['space_pair'])) for r in evidence_rows if r['evidence_status']=='GEOMETRY_CANDIDATE_RECHECKED'}
    all_pairs={tuple(sorted(r['space_pair'])) for r in evidence_rows}
    legacy_pairs={tuple(sorted((e['from_node'].removeprefix('N_'),e['to_node'].removeprefix('N_')))) for e in candidate['navigation_edges']}
    top_pairs={tuple(sorted(x)) for x in topologic.get('unique_pairs',[])} if topologic else set()
    route=shortest_path(geometric_pairs,'ENT','GATE')
    checkpoint_checkin = 'CHECK' in route if route else None
    return {
       'geometric_candidate_pairs': [list(x) for x in sorted(geometric_pairs)],
       'historical_pairs_rechecked_count':len(geometric_pairs),
       'unresolved_door_pairs':[list(x) for x in sorted(all_pairs-geometric_pairs)],
       'legacy_pairs_not_supported':[list(x) for x in sorted(legacy_pairs-geometric_pairs)],
       'new_geometric_pairs':[list(x) for x in sorted(geometric_pairs-legacy_pairs)],
       'topologic_pairs_not_supported':[list(x) for x in sorted(top_pairs-geometric_pairs)] if topologic else None,
       'geometric_pairs_absent_from_topologic':[list(x) for x in sorted(geometric_pairs-top_pairs)] if topologic else None,
       'topologic_geometric_pair_match':top_pairs==geometric_pairs if topologic else None,
       'geometric_candidate_route_under_bidirectional_assumption':route,
       'checkin_on_that_route':checkpoint_checkin,
       'amenity_terminal_branches':sorted([x for x in ['WC','CAFE','LOUNGE'] if x not in (route or [])]),
       'permission_status':'NOT_VERIFIED',
       'traversability_status':'NOT_VERIFIED',
       'weighted_distance_status':'NOT_EVALUATED',
       'walking_time_status':'NOT_EVALUATED',
       'clear_width_status':'NOT_VERIFIED',
       'notes':['A matching space pair does not prove an operable door or permission.',
                'Room-level graph hops are not walking distances.',
                'Original candidate edges and their directions remain provisional.',
                'Check-in is an optional branch in the raw graph; check-in-required journeys need explicit ordered-stop validation.']}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--ifc',type=Path,default=ROOT/'data/inputs/departure_test.ifc')
    p.add_argument('--candidate',type=Path,default=ROOT/'data/candidates/candidate_001_ifc_review_v1.json')
    p.add_argument('--evidence',type=Path,default=ROOT/'reports/door_space_connections.json')
    p.add_argument('--baseline',type=Path,default=ROOT/'reports/geometry_diagnostics.json')
    p.add_argument('--output',type=Path,default=ROOT/'outputs/step3')
    p.add_argument('--skip-topologic',action='store_true',help='Recheck IFC door evidence only; not a TopologicPy pass')
    args=p.parse_args()
    import ifcopenshell
    import ifcopenshell.util.unit
    sha=hashlib.sha256(args.ifc.read_bytes()).hexdigest()
    baseline=load(args.baseline)
    candidate=load(args.candidate)
    report={'source_ifc':str(args.ifc),'ifc_sha256':sha,'candidate_id':candidate['candidate_id'],
            'schema_version':candidate['schema_version'],'stages':{},'limitations':[]}
    if baseline.get('sha256') != sha:
        raise RuntimeError('IFC SHA-256 changed. Old footprint baseline cannot be used. Reextract fresh footprints and door pairs.')
    model=ifcopenshell.open(str(args.ifc))
    unit_scale=ifcopenshell.util.unit.calculate_unit_scale(model)
    if abs(unit_scale-0.001)>1e-9:
        raise RuntimeError(f'This version expects IFC length unit mm, found scale {unit_scale}. Update coordinate scaling first.')
    evidence=load(args.evidence)
    rows,notes=check_door_evidence(model,candidate,evidence,sha,0.251)
    report['stages']['3A']={'status':'DOOR_ASSOCIATIONS_RECHECKED' if all(not r['problems'] for r in rows) else 'REVIEW_REQUIRED',
                           'door_rows':len(rows),'rechecked_without_conflict':sum(not r['problems'] for r in rows),
                           'has_explicit_space_boundaries':bool(model.by_type('IfcRelSpaceBoundary')),
                           'method':'IFC identifiers, opening/host links, IFC placements checked against hash-matched historical footprint proximity'}
    save(args.output/'door_association_recheck.json',rows)
    result=None
    if not args.skip_topologic:
        result=topologic_extract(args.ifc,candidate)
        # Save TGraph serialized data only if calculation worked.
        save(args.output/'topologic_tgraph.json',result.pop('tgraph_json_data'))
        report['stages']['3B']={'status':'TOPLOGIC_GRAPH_EXTRACTED','details':result}
    else:
        report['stages']['3B']={'status':'NOT_RUN','reason':'--skip-topologic used'}
    report['evaluation']=evaluate(candidate,rows,result)
    if result and report['evaluation']['topologic_geometric_pair_match'] is False:
        report['stages']['3B']['status']='TOPOLOGY_MISMATCH_REVIEW_REQUIRED'
    report['limitations']=[
       'The baseline spaces were derived by a prior IFC footprint extraction and tied to this exact IFC SHA-256.',
       'The script checks prior room-boundary distances but does not remesh full walkable free space.',
       'No IfcRelSpaceBoundary relationships in this model; door-side relationships are geometric candidate evidence.',
       'Passenger direction and security permissions need a reviewed operational policy.',
       'No verified walking distance, effective clear width or corridor throughput is calculated.'
    ]
    save(args.output/'step3_report.json',report)
    print(json.dumps({'3A':report['stages']['3A'],'3B':report['stages']['3B']['status'],
                      'comparison':{k:v for k,v in report['evaluation'].items() if k in
                          ('topologic_geometric_pair_match','legacy_pairs_not_supported','geometric_candidate_route_under_bidirectional_assumption','checkin_on_that_route')}},indent=2))
    print('Saved',args.output/'step3_report.json')
    return 0 if report['stages']['3A']['status']=='DOOR_ASSOCIATIONS_RECHECKED' and \
       (args.skip_topologic or report['stages']['3B']['status']=='TOPLOGIC_GRAPH_EXTRACTED') else 2

if __name__=='__main__':
    try: sys.exit(main())
    except Exception as exc:
        print('STEP 3 FAILED:',type(exc).__name__,str(exc),file=sys.stderr)
        sys.exit(1)
