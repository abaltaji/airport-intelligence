import unittest
from app.engine import classify,processing_stage,graph_routes
from app.operations import enrich_journeys

class AirportScreening(unittest.TestCase):
 def test_security_screening_is_processing(self):
  for n in range(1,5):
   self.assertEqual(classify('SECURITY SCREENING',f'SEC-{n:02}'),'security_screening')
  self.assertEqual(classify('SECURITY OFFICE','OFFICE-09'),'restricted')
  self.assertEqual(classify('POLICE OFFICES','POLICE-01'),'restricted')
 def test_multi_gate_path_uses_screening(self):
  types=['entrance','checkin','security_screening','passport','gate']
  spaces=[dict(id=str(i),name=f'{t}-{i}',type=t,xy=[i*10,0]) for i,t in enumerate(types)]
  edges=[dict(a=str(i),b=str(i+1),length_m=10) for i in range(4)]
  routes=graph_routes(spaces,edges)
  self.assertEqual(len(routes),1)
  self.assertEqual(routes[0]['status'],'PASS')
  self.assertEqual(len(routes[0]['checkpoints']),3)
 def test_screening_uses_operational_security_config(self):
  spaces=[dict(id='c',name='CHECK-01',type='checkin'),dict(id='s',name='SEC-01',type='security_screening'),dict(id='p',name='PASS-01',type='passport')]
  journeys=[dict(checkpoints=['CHECK-01','SEC-01','PASS-01'],time_min=2)]
  enriched=enrich_journeys(spaces,journeys,{'arrival_rate_passengers_per_hour':5,'checkpoints':{'checkin':{'installed_service_positions':3,'mean_service_time_seconds':60},'security':{'installed_service_positions':3,'mean_service_time_seconds':60},'passport':{'installed_service_positions':3,'mean_service_time_seconds':60}}})
  self.assertEqual(journeys[0]['operational_checkpoints'][1]['processing_type'],'security')

if __name__=='__main__':unittest.main()
