import unittest
from shapely.geometry import box
from app.pedestrian import build_routes
from app.ifc_geometry import slice_mesh_xy

class WallRouteTests(unittest.TestCase):
    def basic(self):
        names=[('ENT','entrance'),('CHECK','checkin'),('SEC','security'),('PASS','passport'),('GATE','gate')]
        rooms=[]
        for i,(name,typ) in enumerate(names):
            x=i*10
            rooms.append({'id':name,'name':name,'type':typ,'polygon':[[x,0],[x+10,0],[x+10,10],[x,10]],'xy':[x+5,5]})
        doors=[{'id':f'D{i}','a':rooms[i]['id'],'b':rooms[i+1]['id'],'door_xy':[(i+1)*10,5]} for i in range(4)]
        return rooms,doors

    def test_wall_solid_prevents_unsafe_path(self):
        rooms,doors=self.basic()
        wall=box(19.7,0,20.3,10)  # A real barrier at Security entrance
        journeys,diag=build_routes(rooms,doors,wall_blockers=[wall],strict_walls=True,wall_evidence_complete=True)
        self.assertIn(journeys[0]['status'],('FAIL','WARNING'))
        self.assertIsNone(journeys[0]['distance_m'])
        self.assertEqual(journeys[0]['route_polyline_xy_m'],[])

    def test_incomplete_wall_data_withholds_metric_score(self):
        rooms,doors=self.basic()
        journeys,diag=build_routes(rooms,doors,wall_blockers=[],strict_walls=True,wall_evidence_complete=False)
        self.assertEqual(journeys[0]['status'],'WARNING')
        self.assertIsNone(journeys[0]['distance_m'])
        self.assertEqual(journeys[0]['route_leg_details'],[])

    def test_leg_distances_sum_to_route_distance(self):
        rooms,doors=self.basic()
        journeys,_=build_routes(rooms,doors)
        route=journeys[0]
        self.assertEqual(len(route['route_leg_details']),4)
        self.assertAlmostEqual(sum(l['length_m'] for l in route['route_leg_details']),route['distance_m'],places=2)

    def test_mesh_slice_of_closed_box(self):
        verts=[0,0,0, 2,0,0, 2,1,0, 0,1,0, 0,0,3, 2,0,3, 2,1,3, 0,1,3]
        tris=[0,2,1,0,3,2, 4,5,6,4,6,7, 0,1,5,0,5,4, 1,2,6,1,6,5, 2,3,7,2,7,6, 3,0,4,3,4,7]
        polygons=slice_mesh_xy(verts,tris,1.0)
        self.assertTrue(polygons)
        self.assertAlmostEqual(sum(p.area for p in polygons),2.0,places=3)

if __name__=='__main__':unittest.main()
