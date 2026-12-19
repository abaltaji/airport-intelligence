"""Regression coverage for the v0.8.9.8 evidence-first dashboard markup."""
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
JS=(ROOT/'app/web/app.js').read_text(encoding='utf-8')
HTML=(ROOT/'app/web/index.html').read_text(encoding='utf-8')

class DashboardOverviewTests(unittest.TestCase):
    def test_original_palette_retained(self):
        for value in ('#121214','#1B1B1F','#F0535B','#F2B01E','#5FB3A6','#EDE6DE'):
            self.assertIn(value,HTML)
        self.assertNotIn('#55A994',HTML) # previous mockup teal
    def test_dashboard_sections_present(self):
        for label in ('Entrance-to-Gate Walking Distance','Processing Nodes · Equipment & Capacity','Gate Performance','Critical Performance Findings','function performance()'):
            self.assertIn(label,JS)
    def test_no_invented_scoring_or_congestion_measurements(self):
        self.assertIn('function preliminaryScoreData()',JS)
        self.assertIn('design_hour_departing_passengers',JS)
        self.assertIn('No score has been inferred',JS)
        self.assertIn('Wall-checked ≠ checkpoint-compliant',JS)
    def test_actual_spatial_polygons_and_legends(self):
        self.assertIn('s.polygon?.length>=3',JS)
        self.assertIn('data-overview-spatial',JS)
        self.assertIn('od-gradient-bar',JS)
        self.assertIn('graph-hop depth, not walking distance',JS)
    def test_existing_detailed_graph_stays_available(self):
        self.assertIn('function drawGraph()',JS)
        self.assertIn('function graph()',JS)
        self.assertIn('function performance()',JS)

if __name__=='__main__':unittest.main()
