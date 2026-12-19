from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from shapely.geometry import Polygon
from validate_walkable_geometry import local_route
class TestRouting(unittest.TestCase):
 def setUp(self):self.room=Polygon([(0,0),(10,0),(10,10),(0,10)])
 def test_clear(self):
  r=local_route(self.room,[],(1,5),(9,5),0.2)
  self.assertEqual(r['status'],'CLEAR_AGAINST_MODELED_PLAN_OBSTACLES');self.assertAlmostEqual(r['interior_length_m'],8,places=2)
 def test_detour(self):
  obs=[Polygon([(4,1),(6,1),(6,9),(4,9)])]
  r=local_route(self.room,obs,(1,5),(9,5),0.2)
  self.assertEqual(r['status'],'CLEAR_AGAINST_MODELED_PLAN_OBSTACLES')
  self.assertGreater(r['interior_length_m'],8)
 def test_blocked(self):
  obs=[Polygon([(4,0),(6,0),(6,10),(4,10)])]
  r=local_route(self.room,obs,(1,5),(9,5),0.2)
  self.assertEqual(r['status'],'DISCONNECTED_FREE_SPACE')
 def test_no_clearance(self):
  r=local_route(Polygon([(0,0),(0.1,0),(0.1,0.1),(0,0.1)]),[],(0.01,0.01),(0.09,0.09),0.2)
  self.assertEqual(r['status'],'NO_USABLE_ROOM_AFTER_CLEARANCE')
if __name__=='__main__':unittest.main()
