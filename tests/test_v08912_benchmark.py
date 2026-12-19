from app.benchmark_v2 import evaluate, reference, load
from app.pedestrian import build_routes

def model():
 types=['entrance','hall','checkin','kiosk','bagdrop','security','passport','holdroom','gate','gate']
 spaces=[dict(id=str(i),name=f'{t} {i}',type=t,net_usable_area_m2=1000,equipment_quantity=30) for i,t in enumerate(types)]
 data=dict(spaces=spaces,connections=[],checkpoint_stages=['checkin','security','passport'])
 routes=[dict(id=f'r{i}',origin_id='0',destination_id=str(i),time_min=t,distance_m=t*66,distance_method='IFC_WALL_SLICE_POLYGON_PORTAL',checkpoint_valid=True,checkpoint_ids=['2','5','6']) for i,t in [(8,5),(9,14)]]
 return data,routes

def test_full_reference_score_and_equal_gate_allocation():
 d,r=model(); x=evaluate(d,r)
 assert x['categories'][0]['score']==75
 assert x['categories'][1]['score']==100
 assert x['categories'][2]['score']==100
 assert x['composite_score']==88.75
 assert x['node_attributes']['8']['assigned_demand_pax_h']==300
 assert x['node_attributes']['5']['required_quantity']==4

def test_missing_equipment_and_missing_route_not_zero():
 d,r=model();del d['spaces'][5]['equipment_quantity'];x=evaluate(d,r[:1]);j=x['categories'][0]
 assert j['eligible_count']==1 and j['total_count']==2 and not j['complete']
 assert x['composite_score'] is None
 assert x['node_attributes']['5']['capacity_score'] is None

def test_benchmark_paths_and_node_identity():
 graphs=[load(f'knowledge_base/benchmark_{k}_v2.json') for k in ('adjacency','navigation','visibility')]
 ids=[{n['id'] for n in g['nodes']} for g in graphs];assert ids[0]==ids[1]==ids[2]
 for g in graphs:
  assert all(e['source'] in ids[0] and e['target'] in ids[0] for e in g['edges'])
 nav=graphs[1];edges={(e['source'],e['target']) for e in nav['edges']}
 for path in nav['scenario_paths'].values():assert all((a,b) in edges for a,b in zip(path,path[1:]))
 assert not graphs[2]['edges'] # no fabricated geometric sightlines
