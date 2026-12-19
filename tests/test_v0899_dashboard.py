"""v0.8.9.9 layout and centrality regressions."""
from pathlib import Path
import unittest
from subprocess import run
ROOT=Path(__file__).resolve().parents[1]
JS=(ROOT/'app/web/app.js').read_text()
class Dashboard899Tests(unittest.TestCase):
 def test_javascript_parses(self):
  self.assertEqual(run(['node','--check',str(ROOT/'app/web/app.js')],capture_output=True).returncode,0)
 def test_navigation(self):
  self.assertIn('function overview(){const j=journey()',JS)
  self.assertIn('function performance(){',JS)
  self.assertNotIn('<h2>Results & explanations</h2>',JS)
 def test_all_route_graph(self):
  self.assertIn('function performanceAllJourneyChart()',JS)
  self.assertIn('const routes=overviewRoutes(),origins=allOrigins(),gates=allGates()',JS)
  self.assertIn('longest measured route',JS)
 def test_scoring_eligibility(self):
  self.assertIn('j.checkpoint_valid===true',JS)
  self.assertIn('complete:x.complete===true',JS)
  self.assertIn('research',JS.lower())
 def test_centrality_grid_and_reporting(self):
  for key in ('airportCentralities()','centralityGridOverlay(','function centralityReport()','Degree Centrality','Betweenness Centrality','normBetween'):
   self.assertIn(key,JS)
 def test_visibility_labels(self):
  for key in ('VISUAL CONNECTIVITY','VISUAL','VISIBLE SAMPLED VIEWPOINTS','NORMALIZED VISUAL CONNECTIVITY','ISOVIST AREA','TARGET VISIBILITY'):
   self.assertIn(key,JS.upper())
if __name__=='__main__':unittest.main()
