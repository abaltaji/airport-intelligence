from pathlib import Path
import json, math
from shapely.geometry import box
from app.pedestrian import build_routes
from app.engine import infer_open_passages
from app.benchmark_v2 import evaluate, load
from test_v08912_benchmark import model

def room(id,typ,x,y,w=2,h=2):
    return dict(id=id,name=id,type=typ,xy=[x+w/2,y+h/2],floor_z_m=0,polygon=[[x,y],[x+w,y],[x+w,y+h],[x,y+h]])

def door(id,a,b,x,y):
    return dict(id=id,a=a,b=b,door_xy=[x,y],length_m=2)

def test_missing_congestion_keeps_walking_only_and_never_claims_full():
    d,r=model(); d['source']='IFC';d['spaces'][5].pop('equipment_quantity');
    for x in r:x['path']=['0','1','2','5','6',x['destination_id']]
    result=evaluate(d,r);j=result['categories'][0]
    assert j['score']==75 and j['walking_count']==2 and j['adjusted_count']==0
    assert j['score_basis']=='Walking only' and not j['complete'] and result['composite_score'] is None
    assert all(x['adjusted_time_min'] is None for x in result['congestion']['journeys'])
    assert all(x['score'] is not None for x in j['routes'])

def test_excluded_kiosks_and_bag_drop_and_all_checkin_demand():
    d,r=model();d['spaces'][3].pop('equipment_quantity');d['spaces'][4].pop('equipment_quantity');x=evaluate(d,r)
    assert {f['subsystem'] for f in x['categories'][2]['facilities']}=={'checkin','security','passport'}
    assert x['node_attributes']['2']['assigned_demand_pax_h']==600
    assert x['node_attributes']['2']['required_quantity']==24
    assert '3' not in x['node_attributes'] and '4' not in x['node_attributes']

def test_partial_matrix_does_not_block_measured_route_assignment():
    d,r=model(); d['source']='IFC';d['spaces'].append(dict(id='C2',name='CHECKIN-02',type='checkin',net_usable_area_m2=1000,equipment_quantity=30))
    r[0]['path']=['0','2','5','6','8'];r[0]['time_min']=5
    x=evaluate(d,r[:1]);j=x['categories'][0]
    assert x['node_attributes']['2']['assigned_demand_pax_h']==300
    assert x['node_attributes']['C2']['assigned_demand_pax_h'] is None
    assert j['walking_count']==1 and j['adjusted_count']==1 and j['score']==100 and not j['complete']
    assert x['congestion']['journeys'][0]['partial_assignment'] is True
    assert x['composite_score'] is None

def test_nearest_checkin_priority_over_shorter_complete_route():
    # Layout: both check-ins reach the gate, but CHECKIN-01 is nearest from E;
    # downstream via CHECKIN-01 is longer than the CHECKIN-02 alternative.
    ss=[room('E','entrance',0,0,2,6),room('CHECKIN-01','checkin',2,1),room('CHECKIN-02','checkin',0,6),room('C1','circulation',4,1,8,2),room('C2','circulation',2,6,10,2),room('G','gate',12,1,2,7)]
    # The portal into alternative 2 is at the far end of the tall entrance.
    edges=[door('d1','E','CHECKIN-01',2,2),door('d2','E','CHECKIN-02',1,6),door('d3','CHECKIN-01','C1',4,2),door('d4','CHECKIN-02','C2',2,7),door('d5','C1','G',12,2),door('d6','C2','G',12,7)]
    routes,_=build_routes(ss,edges,stages=('checkin',))
    assert routes[0]['checkpoint_ids']==['CHECKIN-01']
    # Closest option is not feasible to finish if its downstream door is gone.
    # Remove return route through the entrance using a second mandatory stage
    # instead: test selection by the same generic staged solver separately.
    assert routes[0]['distance_m']>0

def test_direct_open_passage_avoids_artificial_waypoint_and_stays_wall_checked():
    ss=[room('E','entrance',0,0,10,10),room('G','gate',10,0,10,10)]
    links=[dict(id='open',a='E',b='G',method='OPEN_PLAN_GEOMETRY_PROXY',door_xy=[10,1],evidence=[dict(sample_xy_m=[10,1],crossing_xy_m=[[9.9,1],[10.1,1]])])]
    far=box(100,100,101,101)
    r,_=build_routes(ss,links,stages=('checkin',),route_first=True,wall_blockers=[far],strict_walls=True,wall_evidence_complete=True)
    assert r[0]['distance_m']==10 and r[0]['route_polyline_xy_m']==[[5,5],[15,5]]
    r,_=build_routes(ss,links,stages=('checkin',),route_first=True,wall_blockers=[box(9.9,-1,10.1,11)],strict_walls=True,wall_evidence_complete=True)
    assert r[0]['distance_m'] is None

def test_benchmark_graphs_and_catalogue_have_same_active_nodes():
    ids={n['id'] for n in load('knowledge_base/benchmark_nodes_v2.json')}
    assert not {'KIOSK','BAGDROP'}&ids
    for k in ('adjacency','navigation','visibility'):
        g=load(f'knowledge_base/benchmark_{k}_v2.json');assert {n['id'] for n in g['nodes']}==ids
    js=(Path(__file__).resolve().parents[1]/'app/web/app.js').read_text()
    assert 'Combined Plan' in js and 'combined-plan-legend' in js
    assert 'state.congestionMode13' not in js
