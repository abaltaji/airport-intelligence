import unittest
from app.engine import classify,graph_routes
from app.operations import enrich_journeys
from app.pedestrian import build_routes

class LargeAirportRevision(unittest.TestCase):
    def test_airport02_room_vocabulary(self):
        expected={
            ('CIRCULATION-01','PASSENGERS CIRCULATION'):'circulation',
            ('WAITING-01','SEATING AREA'):'waiting',
            ('DF-01','DUTY FREE'):'amenity',
            ('POLICE-01','POLICE OFFICES'):'restricted',
            ('PRAYER-01','FEMALE PRAYER ROOM'):'amenity',
            ('STAIRS-01','STAIRS'):'vertical_circulation',
            ('ELEV-01','ELEVATORS'):'vertical_circulation',
            ('BHS-01','BHS BELT'):'restricted',
            ('OFFICE-02','BAGGAGE OFFICE'):'restricted',
        }
        for (code,name),category in expected.items():
            self.assertEqual(classify(name,code),category)

    def test_distinct_five_by_ten_routes_with_checkpoint_alternatives(self):
        spaces=[]
        for i in range(5):spaces.append({'id':f'E{i}','name':f'ENT-{i+1:02}','type':'entrance','xy':[0,i]})
        for i in range(2):spaces.append({'id':f'C{i}','name':f'CHECKIN-{i+1:02}','type':'checkin','xy':[10,i]})
        for i in range(4):spaces.append({'id':f'S{i}','name':f'SEC-{i+1:02}','type':'security','xy':[20,i]})
        spaces.append({'id':'P','name':'PASS-01','type':'passport','xy':[30,0]})
        for i in range(10):spaces.append({'id':f'G{i}','name':f'GATE-{i+1:02}','type':'gate','xy':[40,i]})
        edges=[]
        for prefix,qa,qb in [('E',5,2),('C',2,4),('S',4,1),('P',1,10)]:
            nxt={'E':'C','C':'S','S':'P','P':'G'}[prefix]
            for i in range(qa):
                for j in range(qb):
                    edges.append({'a':f'{prefix}{i}' if prefix!='P' else 'P', 'b':f'{nxt}{j}' if nxt!='P' else 'P', 'length_m':1+(j==0)})
        routes=graph_routes(spaces,edges)
        self.assertEqual(len(routes),50)
        self.assertEqual(len({(r['origin_id'],r['destination_id']) for r in routes}),50)
        self.assertTrue(all(r['status']=='PASS' for r in routes))
        self.assertTrue(all(len(r['checkpoints'])==3 for r in routes))

    def test_checkpoint_specific_processing_positions(self):
        spaces=[{'id':'a','name':'CHECK-01','type':'checkin'}, {'id':'b','name':'CHECK-02','type':'checkin'},
                {'id':'c','name':'SEC-01','type':'security'}, {'id':'d','name':'PASS-01','type':'passport'}]
        journeys=[{'checkpoints':['CHECK-02','SEC-01','PASS-01'],'time_min':2.0}]
        settings={'arrival_rate_passengers_per_hour':20,'checkpoints':{
            'checkin':{'installed_service_positions':6,'mean_service_time_seconds':60},
            'security':{'installed_service_positions':6,'mean_service_time_seconds':60},
            'passport':{'installed_service_positions':6,'mean_service_time_seconds':60}},
            'space_overrides':{'CHECK-02':{'installed_service_positions':8}}}
        enrich_journeys(spaces,journeys,settings)
        self.assertEqual(journeys[0]['operational_checkpoints'][0]['space_name'],'CHECK-02')
        self.assertEqual(journeys[0]['operational_checkpoints'][0]['installed_positions'],8)

if __name__=='__main__':unittest.main()
