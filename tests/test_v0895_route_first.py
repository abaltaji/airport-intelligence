from app.engine import shortest_graph_routes,evaluate_route_checkpoints
from app.pedestrian import build_routes

def sp(name, typ, x):
    return {'id':name,'name':name,'type':typ,'xy':[x,0],
            'polygon':[[x-0.4,-0.4],[x+0.4,-0.4],[x+0.4,0.4],[x-0.4,0.4]]}

def test_shortest_first_does_not_require_checkpoints():
    spaces=[sp('ENT','entrance',0),sp('COR','circulation',1),sp('GATE','gate',2),
            sp('SCREEN','security_screening',3),sp('CHECK','checkin',4),sp('PASS','passport',5)]
    edges=[{'a':'ENT','b':'COR','length_m':1},{'a':'COR','b':'GATE','length_m':1}]
    j=shortest_graph_routes(spaces,edges,('security','checkin','security','passport'))[0]
    assert j['path']==['ENT','COR','GATE']
    assert j['checkpoint_valid'] is False
    assert j['distance_m'] is None
    assert j['missing_checkpoint_stages']==['security','checkin','security','passport']

def test_checkpoint_validation_allows_arbitrary_intermediate_spaces():
    spaces=[sp('ENT','entrance',0),sp('C1','circulation',1),sp('S1','security_screening',2),
            sp('WAIT','waiting',3),sp('CHECK','checkin',4),sp('C2','circulation',5),
            sp('S2','security_screening',6),sp('PASS','passport',7),sp('DF','amenity',8),sp('GATE','gate',9)]
    route=[s['id'] for s in spaces]
    result=evaluate_route_checkpoints(route,spaces,('security','checkin','security','passport'))
    assert result['checkpoint_valid']
    assert result['checkpoint_ids']==['S1','CHECK','S2','PASS']
    result=evaluate_route_checkpoints(['ENT','S1','CHECK','S1','PASS','GATE'],spaces,('security','checkin','security','passport'))
    assert not result['checkpoint_valid']

def test_walkable_route_first_reports_distance_without_checkpoint_compliance():
    # Two touching polygons with a portal and no processing rooms.
    a=sp('ENT','entrance',0)
    b=sp('GATE','gate',0.8)
    link=[{'id':'D1','a':'ENT','b':'GATE','door_xy':[0.4,0]}]
    js,diag=build_routes([a,b],link,route_first=True,stages=('checkin','security','passport'))
    assert len(js)==1
    assert js[0]['distance_m'] is not None
    assert js[0]['checkpoint_valid'] is False
    assert js[0]['status']=='WARNING'
