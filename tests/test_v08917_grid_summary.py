from app.grid_intelligence import analyze_grid, sample_grid, GRID_STEP

def test_default_grid_and_normalized_betweenness():
    c={'spaces':[{'id':'a','type':'circulation','polygon':[[0,0],[3,0],[3,1],[0,1]]}]}
    g=analyze_grid(c)
    assert GRID_STEP==g['grid_step_m']==1
    assert g['point_count']==3
    pts=sorted(g['points'],key=lambda p:p['x'])
    assert [p['betweenness'] for p in pts]==[0,1,0]
    assert all('closeness' not in p for p in pts)
    assert g['spaces'][0]['max_betweenness']==1

def test_fine_grid_large_floor_exceeds_old_limit():
    c={'spaces':[{'id':'a','type':'circulation','polygon':[[0,0],[60,0],[60,60],[0,60]]}]}
    g=sample_grid(c)
    assert g['status']=='OK' and len(g['nodes'])==3600
