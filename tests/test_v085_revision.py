import unittest
from pathlib import Path
from app.engine import provisional_performance_scenario

ROOT=Path(__file__).resolve().parents[1]
class V085Tests(unittest.TestCase):
 def test_provisional_categories_are_not_verified(self):
  data={'spaces':[{'type':'lounge','area_m2':300}]}
  journeys=[{'time_min':4.65,'distance_m':306.9,'distance_method':'IFC_WALL_SLICE_POLYGON_PORTAL','checkpoint_valid':True}]
  got=provisional_performance_scenario(data,journeys)
  self.assertEqual(got['evidence_type'],'PROVISIONAL_SCENARIO')
  self.assertEqual(len(got['categories']),3)
  self.assertTrue(all(x['evidence_type']=='PROVISIONAL_SCENARIO' for x in got['categories']))
  self.assertIsNotNone(got['composite_score'])
 def test_no_lounge_area_means_unscored_spatial_category(self):
  got=provisional_performance_scenario({'spaces':[]},[{'time_min':5}])
  self.assertIsNone(got['composite_score'])
  spatial=next(c for c in got['categories'] if c['key']=='spatial_adequacy')
  self.assertIsNone(spatial['score'])
  self.assertEqual(spatial['status'],'WARNING')
 def test_waypoint_toggle_removed_from_visible_graph_controls(self):
  js=(ROOT/'app/web/app.js').read_text(encoding='utf-8')
  block=js[js.index('function graphControls()'):js.index('function graphLegend()')]
  self.assertNotIn("tabs(['Spaces','Waypoints']",block)
  self.assertIn('Graph Analysis',block)
if __name__=='__main__':unittest.main()
