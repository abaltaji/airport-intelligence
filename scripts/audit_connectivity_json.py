"""Inspect exported airport room graph; no invented door links or route distances.

Usage: python scripts/audit_connectivity_json.py path/to/analysis_v08.json
This audit identifies missing edges by space-name and near-boundary geometry.
It never treats polygon proximity as verified pedestrian access.
"""
import json, sys
from collections import defaultdict, deque
from pathlib import Path


def audit(path):
    from shapely.geometry import Polygon
    obj=json.loads(Path(path).read_text(encoding='utf-8'))
    c=obj.get('candidate',obj);spaces=c.get('spaces',[]);edges=c.get('connections',[])
    byid={s['id']:s for s in spaces}
    adj={sid:set() for sid in byid}
    for e in edges:
        if e['a'] in adj and e['b'] in adj:
            adj[e['a']].add(e['b']);adj[e['b']].add(e['a'])
    components=[];seen=set()
    for sid in adj:
        if sid in seen:continue
        q=[sid];seen.add(sid);component=[]
        for node in q:
            component.append(node)
            for nxt in adj[node]:
                if nxt not in seen:seen.add(nxt);q.append(nxt)
        components.append(component)
    components.sort(key=len,reverse=True)
    indexed={sid:i for i,component in enumerate(components) for sid in component}
    entrances=[s for s in spaces if s['type']=='entrance'];gates=[s for s in spaces if s['type']=='gate']
    outcomes={e['name']:{'gate_topologically_reachable':sum(indexed.get(e['id'])==indexed.get(g['id']) for g in gates),
                          'total_gates':len(gates), 'component':indexed.get(e['id'])} for e in entrances}
    focus=[]
    for a in spaces:
        if a['type'] not in ('security_screening','security','circulation','checkin','passport'):continue
        if not a.get('polygon'):continue
        try:pa=Polygon(a['polygon'])
        except Exception:continue
        for b in spaces:
            if a['id']==b['id'] or b['id'] in adj[a['id']] or b['type']=='restricted':continue
            if indexed.get(a['id'])==indexed.get(b['id']):continue
            if not b.get('polygon') or a.get('level')!=b.get('level'):continue
            try:pb=Polygon(b['polygon'])
            except Exception:continue
            if pa.distance(pb)>.45:continue
            focus.append({'space_a':a['name'],'space_b':b['name'],
                         'polygon_separation_m':round(pa.distance(pb),3),
                         'boundary_separation_m':round(pa.boundary.distance(pb.boundary),3),
                         'status':'CANDIDATE_ONLY_WALL_AND_OPENING_VERIFICATION_REQUIRED'})
    # Unordered pair deduplication.
    unique={tuple(sorted((x['space_a'],x['space_b']))):x for x in focus}
    return {'source':str(path),'space_count':len(spaces),'connection_count':len(edges),
            'component_count':len(components),'component_sizes':[len(x) for x in components],
            'entrance_gate_reachability':outcomes,'cross_component_near_boundary_candidates':list(unique.values()),
            'warning':'A near-boundary candidate is NOT a verified passage. Reimport IFC after upgrading to run real wall-slice checks.'}

if __name__=='__main__':
    if len(sys.argv)<2:raise SystemExit('Usage: python scripts/audit_connectivity_json.py analysis_v08.json')
    data=audit(sys.argv[1]);print(json.dumps(data,indent=2,ensure_ascii=False))
