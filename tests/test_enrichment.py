import sys,unittest,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from enrich_navigation_geometry import build,route

class TestGeometry(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.candidate=json.loads((ROOT/'data/candidates/candidate_001_ifc_review_v1.json').read_text())
  cls.geom=json.loads((ROOT/'reports/geometry_diagnostics.json').read_text())
  cls.doors=json.loads((ROOT/'reports/door_space_connections.json').read_text())
  cls.nodes,cls.edges,cls.room_nodes=build(cls.candidate,cls.geom,cls.doors)
 def test_structure(self):
  self.assertEqual(len(self.nodes),34)
  self.assertEqual(sum(e['kind']=='DOOR_CROSSING_PROXY' for e in self.edges),11)
  self.assertTrue(all(not e['score_eligible'] for e in self.edges))
 def test_no_demand_claim(self):
  self.assertTrue(all(e['effective_width_m'] is None for e in self.edges))
 def test_checkin_required_distance_greater(self):
  direct=route(self.nodes,self.edges,['ENT','HALL','PRESEC','SEC','POSTSEC','PASS','PIER','GATE'])
  via=route(self.nodes,self.edges,['ENT','CHECK','SEC','PASS','GATE'])
  self.assertEqual(direct['status'],'ESTIMATED_GEOMETRIC_PROXY')
  self.assertGreater(via['length_m'],direct['length_m'])
 def test_amenity_not_forced(self):
  r=route(self.nodes,self.edges,['ENT','HALL','PRESEC','SEC','POSTSEC','PASS','PIER','GATE'])
  used={self.nodes[e['source']]['space_id'] for e in r['edge_path']} | {self.nodes[e['target']]['space_id'] for e in r['edge_path']}
  self.assertFalse(used.intersection({'S_CAFE','S_WC','S_LOUNGE'}))
if __name__=='__main__': unittest.main()
