import unittest
from app.pedestrian import build_routes,path_length
from app.operations import erlang_c,enrich_journeys

class PedestrianTests(unittest.TestCase):
    def baseline(self):
        spaces=[]
        for i,(name,typ) in enumerate([('ENT','entrance'),('CHECK','checkin'),('SEC','security'),('PASS','passport'),('GATE','gate')]):
            x=10*i
            spaces.append(dict(id=name,name=name,type=typ,xy=[x+5,5],polygon=[[x,0],[x+10,0],[x+10,10],[x,10]]))
        connections=[dict(id=f'D{i}',a=spaces[i]['id'],b=spaces[i+1]['id'],door_xy=[(i+1)*10,5]) for i in range(4)]
        return spaces,connections

    def test_shortest_route_crosses_real_door_portals(self):
        spaces,connections=self.baseline()
        journeys,diagnostics=build_routes(spaces,connections)
        self.assertEqual(len(journeys),1)
        r=journeys[0]
        self.assertEqual(r['status'],'PASS')
        self.assertEqual(r['path'],['ENT','CHECK','SEC','PASS','GATE'])
        self.assertEqual(r['distance_m'],40.)
        self.assertAlmostEqual(path_length(r['route_polyline_xy_m']),40.,places=2)
        self.assertEqual(diagnostics['physical_portals'],4)

    def test_no_silent_fallback_when_polygon_missing(self):
        spaces,connections=self.baseline()
        spaces[2]['polygon']=None
        journeys,diagnostics=build_routes(spaces,connections)
        self.assertEqual(journeys[0]['status'],'FAIL')
        self.assertIsNone(journeys[0]['distance_m'])

    def test_queue_and_counter_effect(self):
        q3=erlang_c(80,3,180)
        q6=erlang_c(80,6,180)
        self.assertEqual(q3['status'],'OVER_CAPACITY')
        self.assertEqual(q6['status'],'OK')
        self.assertGreaterEqual(q6['wait_min'],0)
        self.assertEqual(erlang_c(150,2,180)['status'],'OVER_CAPACITY')

    def test_typical_busy_time_components(self):
        spaces,connections=self.baseline()
        journeys,_=build_routes(spaces,connections)
        settings={'arrival_rate_passengers_per_hour':80,'checkpoints':{'checkin':{'installed_service_positions':6,'mean_service_time_seconds':180},'security':{'installed_service_positions':3,'mean_service_time_seconds':45},'passport':{'installed_service_positions':4,'mean_service_time_seconds':60}}}
        enrich_journeys(spaces,journeys,settings)
        j=journeys[0]
        self.assertIsNotNone(j['total_journey_time_min'])
        self.assertEqual(j['operational_status'],'PROVISIONAL_TYPICAL_BUSY')
        self.assertAlmostEqual(j['time_min']+j['queue_time_min']+j['processing_time_min'],j['total_journey_time_min'],places=1)
        self.assertEqual(j['operational_checkpoints'][0]['active_positions'],6)

if __name__=='__main__':unittest.main()
