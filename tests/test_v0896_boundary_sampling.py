"""Regression checks derived from Airport 02's exported near-offset room footprints."""
import unittest
from shapely.geometry import box
from app.engine import infer_open_passages, _open_passage_candidates

class NearOffsetDoorlessPassageTests(unittest.TestCase):
 def spaces(self, upper=False):
  # Relative coordinates approximate the SEC-03/CIRCULATION-05 joint in the
  # exported room polygons; this is not a substitute for actual IFC wall slices.
  security=[[ -74.634,-392.055],[-78.864,-387.825],[-74.588,-381.718],[-69.443,-386.863]]
  circulation=[[-74.588,-386.934],[-68.7,-386.934],[-68.7,-381.718],[-74.588,-381.718]]
  return [dict(id='SEC',name='SEC-03',type='security_screening',xy=[-74,-387],floor_z_m=0,polygon=security),
          dict(id='CIRC',name='CIRCULATION-05',type='circulation',xy=[-71,-384],floor_z_m=0,polygon=circulation)]
 def test_near_offset_boundary_can_generate_candidate(self):
  from shapely.geometry import Polygon
  s=self.spaces()
  p=_open_passage_candidates(Polygon(s[0]['polygon']),Polygon(s[1]['polygon']))
  self.assertGreater(len(p),1)
 def test_wall_clearance_still_mandatory(self):
  s=self.spaces()
  open_links,_=infer_open_passages(s,[],[box(500,500,501,501)],True)
  self.assertTrue(open_links, 'near-offset polygons must be evaluated at multiple points')
  blocked,_=infer_open_passages(s,[],[box(-100,-500,100,100)],True)
  self.assertFalse(blocked,'a solid wall cannot be ignored for network connectivity')
 def test_no_complete_wall_evidence_no_edge(self):
  s=self.spaces()
  result,diag=infer_open_passages(s,[],[],False)
  self.assertEqual(result,[])
  self.assertEqual(diag['status'],'NOT_CHECKED')

if __name__=='__main__':unittest.main()
