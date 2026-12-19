"""Airport Intelligence Step 3D — conservative waypoint/metric enrichment.

Produces a MORE DETAILED graph representation than room-level TopologicPy TGraph.
Room footprints and doors are hash-matched historical IFC extractions, rechecked
against the actual IFC by Step 3A. Paths inside room footprints are PLANAR PROXIES,
NOT certified walkable routes. No benchmark scoring is permitted on these distances.

Run from project root:
    python scripts/enrich_navigation_geometry.py
    python scripts/enrich_navigation_geometry.py --topologic
"""
import argparse,copy,hashlib,heapq,json,math,sys
from pathlib import Path
from shapely.geometry import Point, Polygon, LineString
from shapely.ops import nearest_points
ROOT=Path(__file__).resolve().parents[1]

def read(p):return json.loads(p.read_text(encoding='utf-8'))
def write(p,obj):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(obj,indent=2,ensure_ascii=False),encoding='utf-8')
def dist(a,b):return math.dist(a[:2],b[:2])
def round3(n):return round(float(n),3)

def build(candidate,geom,connections):
    spaces={x['space_id']:x for x in geom['spaces']}
    polygons={k:Polygon([(s['bounds_m'][0],s['bounds_m'][1]),(s['bounds_m'][2],s['bounds_m'][1]),(s['bounds_m'][2],s['bounds_m'][3]),(s['bounds_m'][0],s['bounds_m'][3])]) for k,s in spaces.items() if s.get('bounds_m')}
    if set(polygons)!=set(spaces):raise ValueError('Missing space polygons')
    nodes={}; edges=[]; room_nodes={sid:[] for sid in spaces}
    for sid,s in spaces.items():
        n='ANCHOR_'+sid
        nodes[n]={'node_id':n,'kind':'SPACE_ANCHOR','space_id':sid,'xy_m':s['centroid_m'],'evidence':'IFC_FOOTPRINT_CENTROID','origin':'EXTRACTED_POLYGON'}
        room_nodes[sid].append(n)
    for row in connections['connections']:
        if row['status']!='GEOMETRICALLY_SUPPORTED_PAIR_UNVERIFIED_TRAVERSAL':continue
        did=row['door_ifc_id']; origin=Point(row['door_origin_m'][:2]);ns=[]
        for cand in row['space_candidates']:
            sid=cand['space_id']; poly=polygons[sid]
            b=nearest_points(poly.boundary,origin)[0]
            # Distance from opening placement to polygon boundary used only for proxy links.
            p=[float(b.x),float(b.y)];n=f'DOOR_{did}_{sid}'
            nodes[n]={'node_id':n,'kind':'DOOR_SIDE','door_ifc_id':did,'space_id':sid,'xy_m':[round3(v) for v in p], 'evidence':'PROJECTED_TO_IFC_FOOTPRINT_BOUNDARY','origin_xy_m':row['door_origin_m'][:2]}
            room_nodes[sid].append(n);ns.append(n)
        if len(ns)!=2:continue
        length=dist(nodes[ns[0]]['xy_m'],nodes[ns[1]]['xy_m'])
        edges.append({'edge_id':f'CROSS_{did}','source':ns[0],'target':ns[1],'length_m':round3(length),'kind':'DOOR_CROSSING_PROXY','door_ifc_id':did,'nominal_ifc_door_width_m':row['nominal_ifc_width_m'],'effective_width_m':None,'permissions':'NOT_VERIFIED','traversability':'NOT_VERIFIED','distance_status':'GEOMETRIC_PROXY_NOT_WALKABLE_VERIFIED','score_eligible':False,'bidirectional_assumption':True})
    for sid, ids in room_nodes.items():
        poly=polygons[sid]
        for i,a in enumerate(ids):
            for b in ids[i+1:]:
                p1,p2=nodes[a]['xy_m'],nodes[b]['xy_m']
                line=LineString([p1,p2])
                if not poly.buffer(0.002).covers(line):continue
                edges.append({'edge_id':f'ROOM_{sid}_{a}_{b}','source':a,'target':b,'length_m':round3(line.length),'kind':'ROOM_INTERIOR_STRAIGHT_LINE_PROXY','space_id':sid,'effective_width_m':None,'permissions':'NOT_VERIFIED','traversability':'NOT_VERIFIED','distance_status':'GEOMETRIC_PROXY_NOT_WALKABLE_VERIFIED','score_eligible':False,'bidirectional_assumption':True})
    return nodes,edges,room_nodes

def route(nodes,edges,stops):
    adj={k:[] for k in nodes}
    for e in edges:
        a,b=e['source'],e['target'];w=e['length_m']
        adj[a].append((b,w,e['edge_id']));adj[b].append((a,w,e['edge_id']))
    found=[];total=0.;prev=None
    for a,b in zip(stops,stops[1:]):
        start='ANCHOR_S_'+a;end='ANCHOR_S_'+b
        if start not in adj or end not in adj:return {'status':'NOT_FOUND','missing':[start,end]}
        q=[(0.,start)];best={start:0.};parent={}
        while q:
            d,u=heapq.heappop(q)
            if d>best[u]+1e-9:continue
            if u==end:break
            for v,w,eid in adj[u]:
                nd=d+w
                if nd<best.get(v,float('inf'))-1e-9:best[v]=nd;parent[v]=(u,eid);heapq.heappush(q,(nd,v))
        if end not in best:return {'status':'NO_PATH','from':a,'to':b}
        segment=[];cur=end
        while cur!=start:
            pr,eid=parent[cur];segment.append({'source':pr,'target':cur,'edge_id':eid});cur=pr
        segment.reverse();found.extend(segment);total+=best[end]
    return {'status':'ESTIMATED_GEOMETRIC_PROXY','ordered_stops':stops,'length_m':round3(total),'estimated_minutes_at_1_1_mps':round3(total/1.1/60),'edge_path':found,'score_eligible':False,'passenger_permission_status':'NOT_VERIFIED','free_space_obstacle_validation':'NOT_VERIFIED','note':'Estimated distance through IFC footprint straight-line connections; includes hypothetical space centroid start/end points. NOT a measured walkable path.'}

def main():
    p=argparse.ArgumentParser();p.add_argument('--ifc',type=Path,default=ROOT/'data/inputs/departure_test.ifc');p.add_argument('--candidate',type=Path,default=ROOT/'data/candidates/candidate_001_ifc_review_v1.json');p.add_argument('--baseline',type=Path,default=ROOT/'reports/geometry_diagnostics.json');p.add_argument('--doors',type=Path,default=ROOT/'reports/door_space_connections.json');p.add_argument('--out',type=Path,default=ROOT/'outputs/step3d');p.add_argument('--topologic',action='store_true',help='Also rerun full original TopologicPy IFC graph comparison');args=p.parse_args()
    sha=hashlib.sha256(args.ifc.read_bytes()).hexdigest();geom=read(args.baseline);candidate=read(args.candidate)
    if sha!=geom['sha256']:raise ValueError('IFC SHA mismatch: regenerate the geometry baseline for changed models')
    doors=read(args.doors)
    if args.topologic:
        # Independent live IFC checks and TopologicPy graph import must work on local VS Code environment.
        from verify_navigation_step3 import check_door_evidence,topologic_extract
        import ifcopenshell
        model=ifcopenshell.open(str(args.ifc));rows,_=check_door_evidence(model,candidate,doors,sha,0.251)
        if any(x['problems'] for x in rows):raise ValueError('IFC door association recheck failed')
        graph=topologic_extract(args.ifc,candidate)
        actual={tuple(sorted(p)) for p in graph['unique_pairs']}
        expected={tuple(sorted(r['space_pair'])) for r in doors['connections']}
        if actual!=expected:raise ValueError('TopologicPy IFC graph conflicts with geometric candidate pairs')
        write(args.out/'topologic_tgraph_existing.json',graph['tgraph_json_data'])
        topologic_status='LIVE_TOPOLOGIC_GRAPH_PAIRS_MATCH'
    else:topologic_status='NOT_RERUN_USE_TOPLOGIC_FLAG'
    nodes,edges,room_nodes=build(candidate,geom,doors)
    outputs={'candidate_id':candidate['candidate_id'],'ifc_sha256':sha,'graph_type':'PORTAL_AND_ROOM_INTERIOR_PROXY','evidence_status':'UNVERIFIED_WALKABLE_PATH','nodes':list(nodes.values()),'edges':edges,'measurement_units':{'length':'m','area':'m2'},'limitations':['Space footprints are hash-matched IFC geometry but simplified rectangular bounds','No interior walls, furniture, queue barriers or clearance envelope modeled','Door origin is not proven to be a true passable doorway center','Bidirectional passage assumed for proxy routing, permission unknown','IFC nominal door width must not be interpreted as effective clear width','Room centroids are arbitrary evaluation anchors, not passenger positions']}
    full=route(nodes,edges,['ENT','HALL','PRESEC','SEC','POSTSEC','PASS','PIER','GATE'])
    withcheck=route(nodes,edges,['ENT','CHECK','SEC','PASS','GATE'])
    report={'status':'GEOMETRIC_PROXY_ONLY','ifc_sha256':sha,'space_count':len(geom['spaces']),'door_connections':len(doors['connections']),'waypoint_count':len(nodes),'proxy_edge_count':len(edges),'topologic_status':topologic_status,'routes':{'non_checkin_example':full,'checkin_required_example':withcheck},'measured_width_status':'NOT_VERIFIED','passenger_permissions':'NOT_VERIFIED','benchmark_score_allowed':False}
    # Enrich spaces and existing room-level candidate edges without overwriting unknown actual walking distances.
    enriched=copy.deepcopy(candidate)
    # The frozen Candidate v1.0 schema forbids arbitrary geometry fields.
    # Keep full coordinates/nominal doorway evidence in the linked waypoint sidecar.
    # Only attach schema-valid measurement provenance to the existing candidate.
    for sp in enriched['spaces']:
        geo=next((s for s in geom['spaces'] if s['space_id']==sp['space_id']),None)
        if geo:
            sp.setdefault('measurements',{})['footprint_area_m2']={
                'status':'MEASURED','source_id':'IFC_SOURCE',
                'method':'hash-matched IFC SweptSolid 2D footprint polygon',
                'notes':'Footprint area and geometry stored in separate waypoint graph; not usable passenger area'
            }
    for e in enriched['navigation_edges']:
        a=e['from_node'].replace('N_','');b=e['to_node'].replace('N_','')
        door=next((r for r in doors['connections'] if set(r['space_pair'])=={a,b}),None)
        if door:
            e.setdefault('measurements',{})['door_nominal_width_m']={
                'status':'DOCUMENTED','source_id':'IFC_SOURCE',
                'method':f"IfcDoor.OverallWidth from door entity #{door['door_ifc_id']}",
                'notes':f"Nominal width {door['nominal_ifc_width_m']} m; not validated effective clear width. Door ID/coordinates in sidecar."
            }
        write(args.out/'waypoint_navigation_graph.json',outputs)
    write(args.out/'candidate_001_geometry_enriched_v1.json',enriched)
    write(args.out/'geometry_enrichment_report.json',report)
    print(json.dumps({k:v for k,v in report.items() if k!='routes'},indent=2))
    for k,v in report['routes'].items(): print(k,v['status'],v.get('length_m'),'m — proxy, NOT valid for scoring')
    print('Saved',args.out)

if __name__=='__main__':
    try:main()
    except Exception as e:print('STEP 3D FAILED:',type(e).__name__,str(e),file=sys.stderr);sys.exit(1)
