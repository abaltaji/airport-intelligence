from app.engine import provisional_performance_scenario

def route(time=5, **kwargs):
 return dict({'id':'r','time_min':time,'distance_m':330,'distance_method':'IFC_WALL_SLICE_POLYGON_PORTAL','checkpoint_valid':True,'total_journey_time_min':None},**kwargs)

def scenario(routes):
 return provisional_performance_scenario({'spaces':[{'type':'lounge','area_m2':300}]},routes)

def test_walking_score_without_operational_total():
 r=scenario([route()]); j=r['categories'][0]
 assert j['score']==100 and j['complete'] and r['composite_score'] is not None

def test_equal_route_mean_and_worst_diagnostic():
 j=scenario([route(5),route(14)])['categories'][0]
 assert j['score']==75 and j['worst_walking_time_min']==14

def test_partial_route_coverage():
 r=scenario([route(),route(checkpoint_valid=False)]);j=r['categories'][0]
 assert j['score']==100 and j['eligible_count']==1 and not j['complete'] and r['composite_score'] is None
 assert 'CHECKPOINT_SEQUENCE_NOT_VERIFIED' in j['routes'][1]['exclusion_reasons']

def test_unverified_geometry_and_missing_time():
 j=scenario([route(None,distance_method='NOT_VERIFIED')])['categories'][0]
 assert j['score'] is None and len(j['routes'][0]['exclusion_reasons'])==2

def test_no_routes():
 j=scenario([])['categories'][0]
 assert j['score'] is None and not j['complete']
