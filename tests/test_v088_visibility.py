"""Synthetic 360 degree visibility and VGA regression tests."""
from app.visibility import isovist,vga


def candidate():
    # One connected floor with two opaque wall segments leaving a modeled gap.
    room={'id':'S1','type':'hall','polygon':[[0,0],[10,0],[10,10],[0,10]],'floor_z_m':0}
    wall1=[[4.8,0],[5.2,0],[5.2,4],[4.8,4]]
    wall2=[[4.8,6],[5.2,6],[5.2,10],[4.8,10]]
    return {'spaces':[room],'connections':[],'model3d':{'visibility':{'complete':True,'eye_height_m':1.6,'opaque_polygons_xy_m':[wall1,wall2]}}}


def test_isovist_obstacles_and_opening():
    c=candidate();out=isovist(c,[2,2]);assert out['status']=='GEOMETRIC_2D'
    assert 0<out['visible_area_m2']<100
    assert len(out['visible_polygons_xy_m'])>0
    assert abs(out['viewpoint_xy_m'][0]-2)<.01


def test_isovist_wall_and_restricted_point_invalid():
    c=candidate();out=isovist(c,[5,2]);assert out['status']=='INVALID_POINT'
    out=isovist(c,[100,100]);assert out['status']=='INVALID_POINT'


def test_vga_integration_and_no_fake_targets():
    out=vga(candidate(),spacing=2.5,max_points=80)
    assert out['status']=='GEOMETRIC_2D'
    assert out['point_count']>4
    assert 0<=out['mean_visible_points']<out['point_count']
    assert all(p['visible_points']<out['point_count'] for p in out['sample_points'])


def test_missing_eye_height_evidence_fails_closed():
    c=candidate();c['model3d']['visibility']['complete']=False
    assert isovist(c,[2,2])['status']=='UNVERIFIED'
    assert vga(c)['status']=='UNVERIFIED'
    assert isovist(candidate(),[2,2],eye_height=1.2)['status']=='UNVERIFIED'
