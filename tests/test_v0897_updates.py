"""v0.8.9.7: explicit screening allowance and evidence status regression."""
from app.operations import enrich_journeys
from app.visibility import isovist, vga
from tests.test_v088_visibility import candidate


def test_screening_allowance_replaces_existing_queue_service():
    rooms=[{'id':'s1','name':'SEC-01','type':'security_screening'},
           {'id':'s2','name':'SEC-04','type':'security_screening'},
           {'id':'c','name':'CHECK-01','type':'checkin'},
           {'id':'p','name':'PASS-01','type':'passport'}]
    j={'time_min':5.0,'checkpoint_stages':['security','checkin','security','passport'],
       'checkpoints':['SEC-01','CHECK-01','SEC-04','PASS-01']}
    settings={'arrival_rate_passengers_per_hour':10,'screening_queue_allowance_min':1.5,
              'checkpoints':{'security':{'installed_service_positions':2,'mean_service_time_seconds':60},
                             'checkin':{'installed_service_positions':2,'mean_service_time_seconds':120},
                             'passport':{'installed_service_positions':2,'mean_service_time_seconds':60}}}
    out=enrich_journeys(rooms,[j],settings)[0]
    assert out['screening_queue_allowance_min']==3.0
    assert out['total_journey_time_min'] is not None
    assert len([c for c in out['operational_checkpoints'] if c.get('allowance_applied')])==2
    assert out['total_journey_time_min']>=8.0


def test_partial_vga_is_explicitly_provisional():
    c=candidate()
    c['model3d']['visibility']['complete']=False
    c['model3d']['visibility']['wall_elements']=3
    c['model3d']['visibility']['wall_slices']=2
    result=vga(c,spacing=2.5,max_points=30,allow_partial=True)
    assert result['status']=='PROVISIONAL_2D'
    assert 'PARTIAL' in result['reason']
    assert result['point_count']>=2
    assert isovist(c,[2,2],allow_partial=True)['status']=='PROVISIONAL_2D'


def test_missing_obstacle_evidence_still_unverified():
    c=candidate()
    c['model3d']['visibility']['complete']=False
    c['model3d']['visibility']['opaque_polygons_xy_m']=[]
    assert vga(c)['status']=='UNVERIFIED'
