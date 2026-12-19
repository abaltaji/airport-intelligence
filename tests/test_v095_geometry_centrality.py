from math import isclose
from shapely.geometry import box,LineString,Polygon
from app.geometry_v095 import shape,encode
from app.pedestrian import build_routes
from app.grid_intelligence import analyze_grid,sample_grid,_brandes_sample,demand_memberships
from app.engine import classify

def room(id,typ,x,y,w=2,h=2):
    return dict(id=id,name=id,type=typ,xy=[x+w/2,y+h/2],floor_z_m=0,polygon=[[x,y],[x+w,y],[x+w,y+h],[x,y+h]])

def door(id,a,b,x,y):return dict(id=id,a=a,b=b,door_xy=[x,y],length_m=2)

def test_hole_aware_route_no_obstacle_crossing():
    ss=[room('E','entrance',0,0),room('R','circulation',2,0,10,10),room('G','gate',12,8)]
    ss[1]['footprint_parts']=encode(box(2,0,12,10).difference(box(4,2,10,8)))
    r,d=build_routes(ss,[door('d1','E','R',2,1),door('d2','R','G',12,9)],stages=(),route_first=True,strict_walls=True,wall_evidence_complete=True,wall_blockers=[box(50,50,51,51)])
    assert r[0]['distance_m'] is not None
    assert LineString(r[0]['route_polyline_xy_m']).intersection(box(4,2,10,8)).length<1e-6
    assert shape(ss[1]).area==64

def test_portal_bridges_grid_gap_only_when_verified():
    ss=[room('E','entrance',0,0,3,3),room('R','circulation',3.3,0,3,3)]
    c={'spaces':ss,'verified_portals':[{'a':'E','b':'R','points':[[2.9,1.5],[3.4,1.5]]}],'diagnostics':{'wall_geometry':{'complete':True}}}
    assert analyze_grid(c,1.5)['component_count']==1
    c['verified_portals']=[]
    g=analyze_grid(c,1.5);assert g['component_count']==2 and any(not p['connected'] for p in g['points'])

def test_weighted_brandes_matches_reference():
    import networkx as nx
    a=[[1,2],[0,2,3],[0,1,3],[1,2]];weights={(0,1):1.,(0,2):2.,(1,2):1.,(1,3):1.,(2,3):2.};weights.update({(v,u):w for (u,v),w in list(weights.items())})
    graph=nx.Graph();graph.add_weighted_edges_from([(u,v,w) for (u,v),w in weights.items()]);expect=nx.betweenness_centrality(graph,weight='weight')
    assert all(isclose(x,expect[i],abs_tol=1e-9) for i,x in enumerate(_brandes_sample(a,list(range(4)),weights)))

def test_demand_equal_path_split_conserves_od():
    ss=[room('E','entrance',0,0,3,3),room('R1','circulation',3,0,3,3),room('R2','circulation',3,3,3,3),room('G','gate',6,0,3,3)]
    c={'spaces':ss,'journeys':[{'origin_id':'E','destination_id':'G','checkpoint_valid':True,'distance_method':'IFC_WALL_SLICE_POLYGON_PORTAL','equal_shortest_paths':[{'polyline':[[1.5,1.5],[4.5,1.5],[7.5,1.5]],'path':['E','R1','G']},{'polyline':[[1.5,1.5],[4.5,4.5],[7.5,1.5]],'path':['E','R2','G']}]}]}
    g=analyze_grid(c,1.5);m=demand_memberships(c,g)['E__G__International'];assert m['spaces']['R1']==m['spaces']['R2']==.5 and m['spaces']['E']==m['spaces']['G']==1
    assert all(0<w<=1 for _,w in m['points'])

def test_mandatory_checkpoints_required_even_when_direct_shortcut_exists():
    ss=[room('E','entrance',0,0),room('C','checkin',2,0),room('S','security',4,0),room('P','passport',6,0),room('G','gate',8,0)]
    links=[door('d'+str(i),a['id'],b['id'],2*(i+1),1) for i,(a,b) in enumerate(zip(ss,ss[1:]))]
    r,d=build_routes(ss,links,strict_walls=True,wall_evidence_complete=True,wall_blockers=[box(50,50,51,51)])
    assert r[0]['checkpoint_ids']==['C','S','P'] and r[0]['distance_m']==8 and r[0]['checkpoint_valid']
    r,d=build_routes(ss,links[:-2]+[links[-1]],strict_walls=True,wall_evidence_complete=True,wall_blockers=[box(50,50,51,51)])
    assert r[0]['distance_m'] is None and not r[0]['checkpoint_valid']

def test_atm_is_passenger_amenity():assert classify('ATM','ATM-01')=='amenity'
