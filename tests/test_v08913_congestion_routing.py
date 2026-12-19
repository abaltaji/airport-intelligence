from shapely.geometry import box
from app.pedestrian import build_routes
from app.benchmark_v2 import evaluate
from test_v08912_benchmark import model


def test_gate_alternate_door_retained_and_wall_not_bypassed():
    spaces=[dict(id='E',name='ENT-01',type='entrance',polygon=[[0,0],[10,0],[10,10],[0,10]]),dict(id='G',name='GATE-09',type='gate',polygon=[[10,0],[20,0],[20,10],[10,10]])]
    edges=[dict(id='door',a='E',b='G',door_xy=[10,2],evidence=[dict(door_xy=[10,8])])]
    wall=box(9.8,0,10.2,6)
    routes,_=build_routes(spaces,edges,wall_blockers=[wall],strict_walls=True,wall_evidence_complete=True,route_first=True)
    assert routes[0]['distance_m'] is not None
    edges[0]['evidence']=[]
    routes,_=build_routes(spaces,edges,wall_blockers=[wall],strict_walls=True,wall_evidence_complete=True,route_first=True)
    assert routes[0]['distance_m'] is None


def test_equipment_count_updates_delay_and_journey_score():
    data,routes=model()
    for r in routes:
        r['path']=['0','1','2','5','6',r['destination_id']]
        r['time_min']=6
    data['spaces'][5]['equipment_quantity']=1
    low=evaluate(data,routes)
    assert low['congestion']['journeys'][0]['adjusted_time_min']>7
    assert low['congestion']['journeys'][0]['exceeds_target']
    assert low['categories'][0]['score']<100
    data['spaces'][5]['equipment_quantity']=4
    high=evaluate(data,routes)
    assert high['congestion']['journeys'][0]['adjusted_time_min']==6
    assert high['categories'][0]['score']==100
    assert high['categories'][2]['score']>low['categories'][2]['score']
    assert high['composite_score']>low['composite_score']


def test_unknown_and_zero_capacity_do_not_invent_finite_delay():
    data,routes=model()
    for r in routes:r['path']=['0','2','5','6',r['destination_id']]
    for value in (None,0):
        data['spaces'][5]['equipment_quantity']=value
        result=evaluate(data,routes)
        assert result['congestion']['journeys'][0]['adjusted_time_min'] is None
        assert result['composite_score'] is None
