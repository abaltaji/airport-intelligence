import unittest
from pathlib import Path
from app.engine import graph_routes,project_stages,processing_stage,infer_open_passages
from app.pedestrian import build_routes
from app.operations import enrich_journeys

class Version0893Routing(unittest.TestCase):
 def spaces(self):
  names=['ENT-01','SEC-01','CIRC-01','CHECKIN-01','CIRC-02','SEC-02','CIRC-03','PASS-01','DF-01','WAITING-01','GATE-01']
  types=['entrance','security_screening','circulation','checkin','circulation','security_screening','circulation','passport','amenity','waiting','gate']
  return [dict(id=str(i),name=n,type=t,xy=[i*2.,0.],polygon=[[i*2.,0],[i*2.+2,0],[i*2.+2,2],[i*2.,2]]) for i,(n,t) in enumerate(zip(names,types))]
 def links(self, spaces):
  pairs=list(zip(range(8),range(1,9)))+[(8,9),(9,10)]
  return [dict(id=f'D-{a}-{b}',a=str(a),b=str(b),door_xy=[(a+1)*2,1.],length_m=2.) for a,b in pairs]
 def test_project_sequence(self):
  self.assertEqual(project_stages('airport_02(3).ifc'),('security','checkin','security','passport'))
  self.assertEqual(project_stages('AIRPORT_O1.ifc'),('checkin','security','passport'))
 def test_repeated_screening_and_amenities_between_stages(self):
  spaces=self.spaces();routes=graph_routes(spaces,self.links(spaces),stages=project_stages('airport_02(3).ifc'))
  self.assertEqual(len(routes),1)
  j=routes[0]
  self.assertEqual(j['status'],'PASS')
  self.assertEqual(j['checkpoints'],['SEC-01','CHECKIN-01','SEC-02','PASS-01'])
  self.assertIn('DF-01',[spaces[int(s)]['name'] for s in j['path']])
  self.assertIn('WAITING-01',[spaces[int(s)]['name'] for s in j['path']])
 def test_one_screening_not_counted_twice(self):
  spaces=[s for s in self.spaces() if s['name']!='SEC-02']
  ids=set(s['id'] for s in spaces)
  routes=graph_routes(spaces,[e for e in self.links(self.spaces()) if e['a'] in ids and e['b'] in ids],stages=('security','checkin','security','passport'))
  self.assertEqual(routes[0]['status'],'FAIL')
 def test_geometry_pedestrian_route(self):
  spaces=self.spaces();routes,diag=build_routes(spaces,self.links(spaces),stages=('security','checkin','security','passport'),strict_walls=False)
  self.assertEqual(len(routes),1)
  self.assertEqual(routes[0]['checkpoints'],['SEC-01','CHECKIN-01','SEC-02','PASS-01'])
  self.assertEqual(routes[0]['status'],'PASS',str(diag))
  self.assertGreater(routes[0]['distance_m'],0)
 def test_operational_processing_repeated_security(self):
  spaces=self.spaces();route=graph_routes(spaces,self.links(spaces),stages=('security','checkin','security','passport'))[0]
  route['time_min']=5
  settings={'arrival_rate_passengers_per_hour':5,'checkpoints':{typ:{'installed_service_positions':3,'mean_service_time_seconds':60} for typ in ['security','checkin','passport']}}
  enrich_journeys(spaces,[route],settings)
  self.assertEqual([p['processing_type'] for p in route['operational_checkpoints']],['security','checkin','security','passport'])
 def test_open_amenity_portal_requires_clear_geometry(self):
  from shapely.geometry import box
  spaces=[dict(id='a',name='CIRC',type='circulation',xy=[1,1],floor_z_m=0,polygon=[[0,0],[2,0],[2,2],[0,2]]),
          dict(id='b',name='DF',type='amenity',xy=[3,1],floor_z_m=0,polygon=[[2,0],[4,0],[4,2],[2,2]])]
  open_links,detail=infer_open_passages(spaces,[],[box(10,10,12,12)],True)
  self.assertEqual(len(open_links),1)
  self.assertEqual(detail['status'],'GEOMETRY_CHECKED')
  blocked,detail=infer_open_passages(spaces,[],[box(1.85,0,2.15,2)],True)
  self.assertEqual(blocked,[])
 def test_no_unsafe_open_passage_without_wall_evidence(self):
  links,diag=infer_open_passages(self.spaces(),[],[],False)
  self.assertEqual(links,[])
  self.assertEqual(diag['status'],'NOT_CHECKED')

if __name__=='__main__':unittest.main()
