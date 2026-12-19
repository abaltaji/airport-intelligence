from app.engine import apply_project_checkpoint_roles,graph_routes,evaluate_route_checkpoints,project_stages
from app.pedestrian import build_routes
from shapely.geometry import box

STAGES=project_stages('airport_02_updated_IFC4.ifc')

def fixture():
    # Main line with an additional entry screening branch that would make a
    # shorter but invalid shortcut after check-in if the roles were ignored.
    names=['ENT-01','SEC-01','CIRC-01','CHECKIN-01','CIRC-02','SEC-04','CIRC-03','PASS-01','CIRC-04','GATE-09']
    types=['entrance','security_screening','circulation','checkin','circulation','security_screening','circulation','passport','circulation','gate']
    def room(n,t,x,y=0):return dict(id=n,name=n,type=t,xy=[x+1,y+1],polygon=[[x,y],[x+2,y],[x+2,y+2],[x,y+2]],floor_z_m=0)
    ss=[room(n,t,2*i) for i,(n,t) in enumerate(zip(names,types))]
    ss += [room('SEC-02','security_screening',6,2),room('CHECKIN-02','checkin',4,2)]
    edges=[dict(id=f'd{i}',a=names[i],b=names[i+1],door_xy=[2*(i+1),1],length_m=2) for i in range(len(names)-1)]
    edges += [dict(id='back',a='CHECKIN-01',b='SEC-02',door_xy=[7,2],length_m=.1),dict(id='alt',a='CIRC-01',b='CHECKIN-02',door_xy=[5,2],length_m=10),dict(id='wrong',a='SEC-02',b='PASS-01',length_m=.1)]
    assert apply_project_checkpoint_roles('airport_02_updated_IFC4.ifc',ss)
    return ss,edges

def test_specific_post_checkin_screening_for_both_graphs():
    ss,ee=fixture(); expected=['SEC-01','CHECKIN-01','SEC-04','PASS-01']
    graph=graph_routes(ss,ee,STAGES)[0]
    assert graph['checkpoints']==expected and graph['status']=='PASS'
    geo,_=build_routes(ss,[e for e in ee if e.get('door_xy')],stages=STAGES,wall_blockers=[box(50,50,51,51)],strict_walls=True,wall_evidence_complete=True)
    assert geo[0]['checkpoint_ids']==expected and geo[0]['checkpoint_valid']
    assert geo[0]['distance_m']==18
    assert geo[0]['path']==[s['id'] for s in ss[:10]]

def test_reject_initial_screening_after_checkin_even_if_distinct():
    ss,ee=fixture();bad=['ENT-01','SEC-01','CHECKIN-01','SEC-02','PASS-01','GATE-09']
    assert not evaluate_route_checkpoints(bad,ss,STAGES)['checkpoint_valid']
    assert not evaluate_route_checkpoints(bad[:4]+['SEC-04','PASS-01','GATE-09'],ss,STAGES)['checkpoint_valid']
    ss=[s for s in ss if s['name']!='SEC-04'];ee=[e for e in ee if 'SEC-04' not in (e['a'],e['b'])]
    assert graph_routes(ss,ee,STAGES)[0]['status']=='FAIL'
    geo,_=build_routes(ss,[e for e in ee if e.get('door_xy')],stages=STAGES)
    assert geo[0]['distance_m'] is None

def test_after_checkin_minimize_total_remaining_distance_not_passport_leg():
    ss,ee=fixture()
    # Two passport options: nearer passport leads to a long gate leg.
    ss += [dict(id='P2',name='PASS-02',type='passport',xy=[13,1])]
    for e in ee:
        if e['a']=='PASS-01':e['length_m']=100
    ee += [dict(a='CIRC-03',b='P2',length_m=4),dict(a='P2',b='GATE-09',length_m=3)]
    assert graph_routes(ss,ee,STAGES)[0]['checkpoint_ids']==['SEC-01','CHECKIN-01','SEC-04','P2']

def test_project_role_config_is_specific_to_airport02():
    ss,_=fixture();fresh=[{k:v for k,v in s.items() if k!='checkpoint_role'} for s in ss]
    assert not apply_project_checkpoint_roles('AIRPORT_O1.ifc',fresh)
    assert all('checkpoint_role' not in s for s in fresh)
