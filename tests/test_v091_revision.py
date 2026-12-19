import math
from app.scenario_v090 import evaluate, defaults
from app.visibility import vga, isovist
from tests.test_v088_visibility import candidate
from tests.test_v090_scenario import model

def test_elapsed_timeline_matches_total_and_checkpoints():
    c=model();p=defaults(c);p['equipment']['C']=15
    row=evaluate(c,p)['hours'][8]['routes'][0]
    assert row['total_min'] is not None
    tl=row['timeline'];assert tl[0]['elapsed_min']==0
    assert [x['id'] for x in tl]==['E','C','SEC','P','G']
    assert all(a['elapsed_min']<=b['elapsed_min'] for a,b in zip(tl,tl[1:]))
    assert math.isclose(tl[-1]['elapsed_min'],row['total_min'])
    for cp in row['breakdown']:
        assert math.isclose(cp['elapsed_min'],cp['arrival_min']+cp['service_min']+cp['wait_min'])
    assert math.isclose(row['total_min'],sum(row[k] for k in ('movement_min','queue_min','processing_min','circulation_min')))

def test_unknown_equipment_no_fabricated_gate_elapsed():
    c=model();p=defaults(c);p['equipment']['SEC']=0
    r=evaluate(c,p)['hours'][8]['routes'][0]
    assert r['total_min'] is None and r['timeline'][-1]['elapsed_min'] is None
    assert not any(x['stage']=='gate' for x in r['timeline'])

def test_vga_model_range_and_uniform_room():
    c=candidate();r=vga(c,spacing=1.5,max_points=30,full_grid=True)
    vals=[p['connectivity_ratio'] for p in r['grid_points'] if p['connectivity_ratio'] is not None]
    assert r['color_range']['min']==min(vals) and r['color_range']['max']==max(vals)
    assert not r['color_range']['uniform']
    assert math.isclose(r['color_range']['mean'],sum(vals)/len(vals))
    c['model3d']['visibility']['opaque_polygons_xy_m']=[]
    r=vga(c,spacing=1.5,max_points=30,full_grid=True)
    assert r['color_range']['uniform'] and math.isclose(r['color_range']['min'],1)
    assert isovist(c,[2,2])['visible_area_m2']>90

def test_spatial_sampling_deterministic_and_provenance():
    c=candidate();a=vga(c,spacing=1.5,max_points=10,full_grid=True);b=vga(c,spacing=1.5,max_points=10,full_grid=True)
    assert a['sample_points']==b['sample_points'] and a['point_count']==10
    assert a['interpolated_count']+a['unavailable_count']+a['point_count']==a['grid_point_count']
    assert all(p['connectivity_ratio'] is None for p in a['grid_points'] if p['provenance']=='UNAVAILABLE')
