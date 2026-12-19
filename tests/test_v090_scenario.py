import math
from copy import deepcopy
from app.scenario_v090 import evaluate,defaults,normalize,demand_profiles,PROFILE,TARGET
from app.visibility import vga

def model():
 def space(id,typ,x,eq=None):
  d=dict(id=id,name=id,type=typ,area_m2=1000,xy=[x+5,5],polygon=[[x,0],[x+10,0],[x+10,10],[x,10]],floor_z_m=0)
  if eq is not None:d['equipment_quantity']=eq
  return d
 ss=[space('E','entrance',0),space('H','hall',10),space('C','checkin',20,40),space('SEC','security',30,8),space('P','passport',40,20),space('R','circulation',50),space('W','waiting',60),space('G','gate',70)]
 route=dict(id='r',name='E to G',origin_id='E',destination_id='G',distance_m=70,time_min=70/66,checkpoint_valid=True,checkpoint_stages=['checkin','security','passport'],checkpoint_ids=['C','SEC','P'],path=[s['id'] for s in ss],route_polyline_xy_m=[[5,5],[75,5]],distance_method='IFC_WALL_SLICE_POLYGON_PORTAL')
 # Alternative geometry in real imported candidates is computed independently.
 domestic={**route,'checkpoint_stages':['checkin','security'],'checkpoint_ids':['C','SEC'],'path':['E','H','C','SEC','R','W','G']}
 return {'spaces':ss,'journeys':[route],'domestic_journeys':[domestic],'connections':[{'a':a['id'],'b':b['id']} for a,b in zip(ss,ss[1:])],'source':'IFC'}

def test_approved_full_journey_and_weights_no_distance_target():
 c=model();r=evaluate(c);h=r['hours'][8];row=h['routes'][0];assert r['target']==45 and r['weights']=={'journey':60,'comfort':40}
 assert row['total_min'] is not None and math.isclose(row['total_min'],row['movement_min']+row['processing_min']+row['queue_min']+row['circulation_min'])
 assert row['processing_min']==13.75 and row['distance_m']==70 and h['coverage']==[1,1]
 assert h['partial_overall'] is not None and math.isclose(h['partial_overall'],.6*h['journey_score']+.4*h['comfort_score'])

def test_lower_equipment_capacity_increases_wait_and_queues():
 c=model();p=defaults(c);p['equipment']['C']=10;low=evaluate(c,p);p['equipment']['C']=40;high=evaluate(c,p)
 assert low['hours'][8]['average_wait']>high['hours'][8]['average_wait']
 assert next(x for x in low['hours'][9]['loads'] if x['id']=='C')['queue']>0

def test_unknown_and_zero_equipment_never_zero_wait_or_composite():
 c=model();p=defaults(c);del p['equipment']['SEC'];out=evaluate(c,p);r=out['hours'][8];assert r['routes'][0]['total_min'] is not None and r['partial_overall'] is not None; assert out['equipment_assessment']['SEC']['source'].startswith('Recommended')
 p['equipment']['SEC']=0;r=evaluate(c,p)['hours'][8];assert r['coverage']==[0,1] and r['overall'] is None

def test_flight_conservation_across_midnight_and_override():
 c=model();p=defaults(c);p['gate_mode']='flight';p['flights']=[{'gate':'G','time':'00:15','pax':180,'type':'International'},{'gate':'G','time':'01:00','pax':120,'type':'International'}];p=normalize(c,p);profiles=demand_profiles(p)
 assert abs(sum(sum(v) for v in profiles.values())-300)<1e-8
 assert sum(profiles['G','International'][-24:])>0
 assert abs(evaluate(c,p)['daily_demand']-300)<1e-8

def test_domestic_alternate_and_mixed_classification():
 c=model();p=defaults(c);p['terminal']='Domestic';r=evaluate(c,p)['hours'][8]['routes'][0];assert r['processing_min']==10.75 and len(r['breakdown'])==2
 p['terminal']='Mixed';r=evaluate(c,p)['hours'][8];assert r['coverage']==[0,1] and r['unassigned']>0
 p['gate_types']={'G':'Domestic'};r=evaluate(c,p)['hours'][8];assert r['coverage']==[1,1]

def test_geometry_invalid_unassigned_not_redistributed():
 c=model();c['journeys'][0]['distance_method']='ROOM_PROXY';h=evaluate(c)['hours'][8];assert h['unassigned']==600 and h['coverage']==[0,1] and h['overall'] is None

def test_travelator_overlap_and_no_double_credit():
 c=model();p=defaults(c);p['travelators']=[{'xy':[55,5],'length':8},{'xy':[55,5],'length':8}];h=evaluate(c,p)['hours'][8]['routes'][0];assert 7.99<=h['assisted_m']<=8.01 and h['movement_min']<70/66

def test_fixed_vga_grid_and_provenance():
 from tests.test_v088_visibility import candidate
 c=candidate();r=vga(c,spacing=1.5,max_points=10,full_grid=True,allow_partial=True)
 assert r['grid_spacing_m']==1.5 and r['point_count']<=10
 assert len(r['grid_points'])==r['grid_point_count']
 assert {x['provenance'] for x in r['grid_points']}<={'SAMPLED','INTERPOLATED','UNAVAILABLE'}
