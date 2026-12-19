"""v0.8.9.4 regression checks: measured walking polyline vs room graph.

These are synthetic geometry tests, NOT a replacement for real-IFC validation.
"""
import unittest
from shapely.geometry import box
from app.pedestrian import build_routes, path_length

class RouteEvidenceChecks(unittest.TestCase):
    def setup_terminal(self):
        names=['ENT-01','SEC-01','CIRC-01','CHECKIN-01','CIRC-02','SEC-02','PASS-01','DF-01','GATE-01']
        typ=['entrance','security_screening','circulation','checkin','circulation','security_screening','passport','amenity','gate']
        spaces=[]
        for i,(name,t) in enumerate(zip(names,typ)):
            x=i*3
            spaces.append({'id':str(i),'name':name,'type':t,'xy':[x+1.5,1.5],
                           'polygon':[[x,0],[x+3,0],[x+3,3],[x,3]]})
        connections=[{'id':f'd{i}','a':str(i),'b':str(i+1),'door_xy':[(i+1)*3,1.5]} for i in range(len(spaces)-1)]
        return spaces,connections

    def test_walk_distance_calculated_only_for_geometric_polyline(self):
        rooms,doors=self.setup_terminal()
        journeys,report=build_routes(rooms,doors,stages=('security','checkin','security','passport'),strict_walls=False)
        j=journeys[0]
        self.assertEqual(j['status'],'PASS',str(report))
        self.assertEqual(j['checkpoints'],['SEC-01','CHECKIN-01','SEC-02','PASS-01'])
        self.assertGreater(len(j['route_polyline_xy_m']),2)
        self.assertAlmostEqual(j['distance_m'],round(path_length(j['route_polyline_xy_m']),2),places=2)
        self.assertEqual(j['distance_method'],'POLYGON_PORTAL_VISIBILITY_PATH')
        self.assertEqual(len(j['route_leg_details']),5)

    def test_incomplete_wall_evidence_withholds_distance_and_time(self):
        rooms,doors=self.setup_terminal()
        journeys,report=build_routes(rooms,doors,stages=('security','checkin','security','passport'),strict_walls=True,wall_evidence_complete=False)
        j=journeys[0]
        self.assertIsNone(j['distance_m'])
        self.assertIsNone(j['time_min'])
        self.assertEqual(j['route_polyline_xy_m'],[])
        self.assertEqual(j['distance_method'],'NOT_VERIFIED')
        self.assertEqual(report['status'],'UNVERIFIED')

    def test_solid_wall_blocks_route_even_if_room_graph_links(self):
        rooms,doors=self.setup_terminal()
        journeys,report=build_routes(rooms,doors,stages=('security','checkin','security','passport'),wall_blockers=[box(11.85,-1,12.15,4)],strict_walls=True,wall_evidence_complete=True)
        j=journeys[0]
        self.assertIsNone(j['distance_m'])
        self.assertEqual(j['route_polyline_xy_m'],[])
        self.assertGreater(report['rejected_portals'],0)

if __name__=='__main__':unittest.main()
