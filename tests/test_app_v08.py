import unittest,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.engine import classify,from_candidate,graph_routes,evaluate,jread
from app.server import install_sample,record
class AppTests(unittest.TestCase):
 def test_sample(self):
  install_sample();r=record('sample-001');self.assertEqual(len(r['candidate']['spaces']),12);self.assertEqual(len(r['candidate']['connections']),11);self.assertAlmostEqual(r['candidate']['journeys'][0]['distance_m'],118.825);self.assertEqual(r['candidate']['journeys'][0]['status'],'PASS')
 def test_json_without_geometry_does_not_fabricate_distance(self):
  x=from_candidate(jread(ROOT/'data/candidates/candidate_001_ifc_review_v1.json'))
  self.assertTrue(x['journeys']);self.assertTrue(all(y['distance_m'] is None for y in x['journeys']))
 def test_restricted_space_classifier(self):self.assertEqual(classify('Mechanical Room'),'restricted')
 def test_security_classifier(self):
  self.assertEqual(classify('Pre-Security Circulation'),'presecurity');self.assertEqual(classify('Security Screening'),'security_screening')
 def test_disconnect_and_checkpoint(self):
  s=[{'id':'a','name':'Entrance','type':'entrance','xy':[0,0]},
     {'id':'b','name':'Check-in','type':'checkin','xy':[10,0]},
     {'id':'c','name':'Security','type':'security','xy':[20,0]},
     {'id':'d','name':'Passport Control','type':'passport','xy':[30,0]},
     {'id':'e','name':'Gate','type':'gate','xy':[40,0]}]
  edges=[{'a':'a','b':'b','length_m':10},{'a':'b','b':'c','length_m':10},{'a':'c','b':'d','length_m':10},{'a':'d','b':'e','length_m':10}]
  routes=graph_routes(s,edges)
  self.assertEqual(len(routes),1)
  self.assertEqual(routes[0]['status'],'PASS')
  self.assertEqual(routes[0]['checkpoints'],['Check-in','Security','Passport Control'])
  self.assertEqual(graph_routes(s,[{'a':'a','b':'e','length_m':7}])[0]['status'],'FAIL')
  # Visiting passport ahead of Security must not be considered a valid ordered route.
  wrong=[{'a':'a','b':'d','length_m':10},{'a':'d','b':'b','length_m':10},{'a':'b','b':'c','length_m':10}]
  self.assertEqual(graph_routes(s,wrong)[0]['status'],'FAIL')
 def test_eval_no_invented_score(self):
  install_sample();r=record('sample-001');self.assertIsNone(r['evaluation']['overall_score'])
if __name__=='__main__':unittest.main()
