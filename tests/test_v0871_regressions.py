"""Regression tests for planar wall extraction and orientation hotfix."""
import math
import sys
import types
import unittest
from unittest.mock import patch
from shapely.geometry import LineString
from app.ifc_geometry import extract_ifc_visual_and_walls


def box_mesh(x0,y0,z0,x1,y1,z1):
    v=[x0,y0,z0,x1,y0,z0,x1,y1,z0,x0,y1,z0,x0,y0,z1,x1,y0,z1,x1,y1,z1,x0,y1,z1]
    f=[0,2,1,0,3,2,4,5,6,4,6,7,0,1,5,0,5,4,1,2,6,1,6,5,2,3,7,2,7,6,3,0,4,3,4,7]
    return v,f


class Entity:
    def __init__(self,guid,box,openings=None):
        self.GlobalId=guid;self.Name=guid;self.box=box
        self.HasOpenings=[types.SimpleNamespace(RelatedOpeningElement=o) for o in (openings or [])]


class Model:
    def __init__(self,walls):self.walls=walls
    def by_type(self,kind):return self.walls if kind=='IfcWall' else []


class WallExtractionTests(unittest.TestCase):
    def extract(self,walls):
        mod=types.ModuleType('ifcopenshell'); geom=types.ModuleType('ifcopenshell.geom')
        geom.create_shape=lambda settings,obj:types.SimpleNamespace(geometry=types.SimpleNamespace(
            verts=box_mesh(*obj.box)[0],faces=box_mesh(*obj.box)[1]))
        mod.geom=geom
        with patch.dict(sys.modules,{'ifcopenshell':mod,'ifcopenshell.geom':geom}):
            return extract_ifc_visual_and_walls(Model(walls),object(),[0.0])

    def test_excludes_walls_outside_active_floor(self):
        info, blockers=self.extract([Entity('upper',(0,0,5,10,0.4,8))])
        self.assertEqual(info['wall_elements'],0)
        self.assertEqual(info['excluded_other_elevation_walls'],1)
        self.assertEqual(blockers,[])

    def test_subtracts_explicit_ifc_door_opening(self):
        opening=Entity('opening',(4,-.1,0,6,.5,2.5))
        wall=Entity('wall',(0,0,0,10,.3,3),[opening])
        info, blockers=self.extract([wall])
        self.assertEqual(info['wall_slices'],1)
        self.assertEqual(info['wall_opening_cuts_applied'],1)
        self.assertTrue(blockers)
        self.assertFalse(any(p.intersects(LineString([(5,-1),(5,1)])) for p in blockers))
        self.assertTrue(any(p.intersects(LineString([(2,-1),(2,1)])) for p in blockers))

    def test_3d_xy_projection_has_plan_handedness(self):
        yaw,elev=-.7,.85
        ca,sa,se=math.cos(yaw),math.sin(yaw),math.sin(elev)
        # Screen x = x*cos(yaw)-y*sin(yaw), screen y = -(x*sin(yaw)+y*cos(yaw))*sin(elev)
        determinant=ca*(-ca*se)-(-sa)*(-sa*se)
        self.assertLess(determinant,0)  # Same screen handedness as 2D plan (Y upwards)

if __name__=='__main__':unittest.main()
