"""Automatic visibility lifecycle and geometry cache regression tests."""
import json
from pathlib import Path
from app import server, visibility
from tests.test_v088_visibility import candidate


def test_standard_vga_is_persisted_and_reused(tmp_path, monkeypatch):
    c=candidate(); calls=[]; original=visibility.vga
    def counted(*a,**kw):
        calls.append(1);return original(*a,**kw)
    monkeypatch.setattr(visibility,'vga',counted)
    first=server.saved_vga(tmp_path,c)
    assert first['status']=='GEOMETRIC_2D'
    assert (tmp_path/'visibility_vga.json').exists()
    assert server.saved_vga(tmp_path,c)==first
    c['spaces'][0]['equipment_quantity']=10
    assert server.saved_vga(tmp_path,c)==first
    assert len(calls)==1
    c['model3d']['visibility']['opaque_polygons_xy_m']=[]
    second=server.saved_vga(tmp_path,c)
    assert len(calls)==2
    assert second['status']=='GEOMETRIC_2D'


def test_full_graph_metrics_not_limited_to_preview():
    c=candidate();c['model3d']['visibility']['opaque_polygons_xy_m']=[]
    r=visibility.vga(c,spacing=1,max_points=150)
    n=r['point_count']
    assert n>30 and r['edge_count']==n*(n-1)//2
    assert len(r['links_preview'])==400
    for p in r['sample_points']:
        assert p['visual_mean_depth']==1
        assert p['visual_harmonic_integration']==1
        assert p['visual_clustering_coefficient']==1


def test_missing_geometry_does_not_create_visibility(tmp_path):
    c=candidate();c['model3d']['visibility']['complete']=False
    c['model3d']['visibility']['opaque_polygons_xy_m']=[]
    r=server.saved_vga(tmp_path,c)
    assert r['status']=='PROVISIONAL_2D' and 'FOOTPRINT-ONLY' in r['reason']
    assert r['color_range'] is not None
    assert visibility.vga(c)['status']=='UNVERIFIED'


def test_record_supplies_vga_without_manual_request(tmp_path,monkeypatch):
    monkeypatch.setattr(server,'WORK',tmp_path)
    d=tmp_path/'test';d.mkdir()
    c=candidate();c['candidate_id']='test';c['journeys']=[]
    server.write(d/'candidate.json',c)
    server.write(d/'evaluation.json',{'provisional_performance':{},'flow_analysis':{}})
    import app.benchmark_v2 as benchmark
    monkeypatch.setattr(benchmark,'evaluate',lambda *a:{'categories':[], 'composite_score':None,'coverage':{}})
    result=server.record('test')
    assert result['visibility_vga']['status']=='GEOMETRIC_2D'
    assert (d/'visibility_vga.json').is_file()


def test_manual_vga_button_removed():
    js=(server.ROOT/'app/web/app.js').read_text()
    assert 'Calculate terminal VGA' not in js and 'runVga' not in js
    assert "visibilityMode:'vga'" in js
    assert 'state.current.visibility_vga' in js
