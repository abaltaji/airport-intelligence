"""v0.8.9.10 independently checked small-grid and flow assumptions."""
from app.grid_intelligence import analyze_grid, sample_grid
from app.flow_analysis import calculate
from app.operations import enrich_journeys


def test_four_neighbour_grid_and_centrality():
 c={'spaces':[{'id':'R1','name':'CIRC-01','type':'circulation','polygon':[[0,0],[9,0],[9,9],[0,9]],'floor_z_m':0}], 'connections':[], 'candidate_id':'synthetic-grid-01'}
 result=analyze_grid(c,2)
 assert result['point_count']==25
 assert result['component_count']==1
 assert result['edge_count']==40
 assert all('degree' not in p and 'closeness' not in p for p in result['points'])
 assert any(p['betweenness']>0 for p in result['points'])
 assert result['spaces'][0]['nodes']==25


def test_barrier_separates_grid_components():
 c={'spaces':[{'id':'R1','name':'CIRC-01','type':'circulation','polygon':[[0,0],[5,0],[5,5],[0,5]],'floor_z_m':0},
              {'id':'R2','name':'CIRC-02','type':'circulation','polygon':[[7,0],[12,0],[12,5],[7,5]],'floor_z_m':0}]}
 r=analyze_grid(c,2)
 assert r['component_count']==2
 assert {s['name'] for s in r['spaces']}=={'CIRC-01','CIRC-02'}


def test_supported_grid_limit_reports_excess():
 c={'spaces':[{'id':'R1','name':'CIRC-01','type':'circulation','polygon':[[0,0],[120,0],[120,120],[0,120]],'floor_z_m':0}]}
 assert sample_grid(c,2,max_nodes=2500)['status']=='OVER_LIMIT'
 assert analyze_grid(c,4)['status'] in ('GEOMETRY_2D','PROVISIONAL_2D')


def test_flow_delay_is_separate_from_walking_distance():
 c={'spaces':[{'id':'e','name':'ENT-01','type':'entrance'}, {'id':'a','name':'CIRC-01','type':'circulation'}, {'id':'b','name':'GATE-01','type':'gate'}],
    'journeys':[{'id':'j1','path':['e','a','b'],'checkpoint_valid':True,'distance_method':'IFC_WALL_SLICE_POLYGON_PORTAL','distance_m':150,'total_journey_time_min':8.0}]}
 f=calculate(c,{'design_hour_departing_passengers':1000,'assumed_corridor_clear_width_m':1.0,'assumed_flow_capacity_passengers_per_hour_per_m':250})
 assert f['status']=='PROVISIONAL_SCENARIO'
 assert f['spaces'][0]['name']=='CIRC-01'
 assert f['spaces'][0]['risk']=='HIGH'
 assert f['journeys'][0]['additional_corridor_delay_min']>0
 assert c['journeys'][0]['distance_m']==150


def test_incomplete_checkpoint_journey_has_visited_subtotal_but_no_complete_total():
 spaces=[{'id':'s','name':'SEC-01','type':'security_screening'}]
 j={'time_min':4,'checkpoint_stages':['security','checkin','passport'],'checkpoints':['SEC-01']}
 o=enrich_journeys(spaces,[j],{'screening_queue_allowance_min':1.5})[0]
 assert o['total_journey_time_min'] is None
 assert o['visited_processing_time_min']==1.5
 assert o['visited_route_subtotal_min']==5.5
