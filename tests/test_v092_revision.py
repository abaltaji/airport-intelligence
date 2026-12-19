import math
from copy import deepcopy
from app.scenario_v090 import evaluate,defaults
from app.visibility import vga
from tests.test_v090_scenario import model
from tests.test_v088_visibility import candidate

def test_segments_and_space_delays_conserve_total():
    c=model();p=defaults(c);p['peak']=1000;p['equipment']['P']=4
    h=evaluate(c,p)['hours'][8];r=h['routes'][0]
    assert r['total_min'] is not None
    assert math.isclose(sum(s['duration_min'] for s in r['segments']),r['total_min'])
    assert math.isclose(sum(s['circulation_min'] for s in r['space_delays']),r['circulation_min'])
    assert r['segments'][-1]['circulation_min']>0
    assert math.isclose(sum(s['duration_min'] for s in r['segments'][:-1]),r['timeline'][-2]['elapsed_min'])
    assert h['average_time']==r['total_min']
    assert math.isclose(h['average_movement'],r['movement_min']+r['circulation_min'])
    assert h['average_base_movement']==r['movement_min']

def test_terminal_route_selection_and_mixed_flight_classification():
    c=model();p=defaults(c);international=evaluate(c,p)['hours'][8]['routes'][0]
    p['terminal']='Domestic';domestic=evaluate(c,p)['hours'][8]['routes'][0]
    assert domestic['valid'] and 'P' not in domestic['checkpoint_ids']
    assert domestic['processing_min']<international['processing_min']
    p['terminal']='Mixed';p['gate_mode']='flight';p['flights']=[{'gate':'G','time':'10:00','pax':100,'type':'Domestic'},{'gate':'G','time':'11:00','pax':100,'type':'International'}]
    out=evaluate(c,p);assert math.isclose(out['daily_demand'],200)
    routes=out['hours'][8]['routes'];assert {r['terminal'] for r in routes}=={'Domestic','International'}
    assert all(r['valid'] for r in routes)
    p['flights'][0]['type']='Unclassified';out=evaluate(c,p);assert any(r['terminal']=='Unclassified' and r['total_min'] is None for r in out['hours'][8]['routes'])

def test_unsupported_domestic_does_not_inherit_international_geometry():
    c=model();c.pop('domestic_journeys');p=defaults(c);p['terminal']='Domestic';r=evaluate(c,p)['hours'][8]['routes'][0]
    assert r['total_min'] is None and r['distance_m'] is None and 'No verified domestic route' in r['explanation']

def test_vga_space_ranking_only_finite_observations():
    out=vga(candidate(),spacing=1.5,max_points=30,full_grid=True)
    rows=out['space_rankings'];assert rows and all(0<=r['mean_ratio']<=1 and r['evaluated_points']>0 for r in rows)
    assert rows==sorted(rows,key=lambda r:(-r['mean_ratio'],r['name']))
