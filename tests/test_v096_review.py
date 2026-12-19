from app import server
from app.geometry_v095 import encode,decode_parts
from app.grid_intelligence import analyze_grid
from app.visibility import vga,isovist
from shapely.geometry import box
from shapely.ops import unary_union
from tests.test_v095_geometry_centrality import room
from tests.test_v090_scenario import model

def test_wall_ring_holes_do_not_mask_entire_terminal():
    ring=box(-1,-1,11,11).difference(box(0,0,10,10))
    parts=encode(ring)
    assert abs(unary_union(decode_parts(parts)).area-ring.area)<1e-8
    c={'spaces':[room('E','entrance',0,0,10,10)],'pedestrian_blocker_parts':parts,'model3d':{'visibility':{'complete':True,'opaque_parts':parts}}}
    g=analyze_grid(c,1.5)
    assert g['point_count']>0 and any(p['betweenness']>0 for p in g['points'])
    assert vga(c,spacing=1.5,max_points=30,full_grid=True)['color_range'] is not None

def test_narrow_gate_grid_seed():
    c={'spaces':[room('E','entrance',0,0,3,3),room('G','gate',3,0,.3,.3)],'verified_portals':[{'a':'E','b':'G','points':[[2.9,.15],[3.15,.15]]}]}
    g=analyze_grid(c,1.5)
    assert any(p['space_id']=='G' and p['connected'] for p in g['points'])

def test_project_operations_cache_persists_and_invalidates(tmp_path,monkeypatch):
    from app import scenario_v090 as op
    c=model();calls=[]
    def fake(c,p):calls.append(p['peak']);return {'parameters':p,'hours':[]}
    monkeypatch.setattr(op,'evaluate',fake)
    assert server.saved_operations(tmp_path,c)['parameters']['peak']==600
    assert server.saved_operations(tmp_path,c)['parameters']['peak']==600
    p=op.defaults(c);p['peak']=250
    assert server.saved_operations(tmp_path,c,p)['parameters']['peak']==250
    assert server.saved_operations(tmp_path,c)['parameters']['peak']==250
    assert calls==[600,250]
    assert server.saved_operations(tmp_path,c,reset=True)['parameters']['peak']==600
    assert calls==[600,250,600]

def test_project_grid_cache_ignores_equipment_changes(tmp_path,monkeypatch):
    from app import grid_intelligence as grid
    calls=[];orig=grid.analyze_grid
    def counted(*a,**k):calls.append(1);return orig(*a,**k)
    monkeypatch.setattr(grid,'analyze_grid',counted)
    c=model();a=server.saved_grid(tmp_path,c);c['spaces'][2]['equipment_quantity']=88
    assert server.fingerprint(a)==server.fingerprint(server.saved_grid(tmp_path,c)) and len(calls)==1

def test_ifc_missing_gate_inventory():
    import re
    s=(server.ROOT/'data/inputs/AIRPORT_05.1.ifc').read_text()
    names=re.findall(r"IFCSPACE\('[^']*',#\d+,'([^']+)'",s)
    assert len(names)==102
    assert len([x for x in names if x.startswith('GATE-')])==19
    assert [i for i in range(1,23) if f'GATE-{i:02}' not in names]==[12,13,21]
