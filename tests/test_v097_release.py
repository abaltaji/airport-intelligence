from copy import deepcopy
from math import isclose
from tests.test_v090_scenario import model
from app.scenario_v090 import defaults,evaluate,infer_travelators,mobility
from app import server

def test_selected_direction_and_snap():
 c=model();r=c['journeys'][0];rev={**r,'id':'reverse','route_polyline_xy_m':list(reversed(r['route_polyline_xy_m']))}
 p=infer_travelators(c,[r,rev],[{'xy':[55,5.8],'length':8,'route_id':'r'}]);assert p[0]['status']=='PROVISIONAL'
 assert isclose(mobility(c,r,p)[0],8);assert mobility(c,rev,p)[0]==0

def test_actual_leg_time_and_total():
 c=model();r=c['journeys'][0];r['route_leg_details']=[{'length_m':20,'polyline_xy_m':[[5,5],[25,5]]},{'length_m':10,'polyline_xy_m':[[25,5],[35,5]]},{'length_m':10,'polyline_xy_m':[[35,5],[45,5]]},{'length_m':30,'polyline_xy_m':[[45,5],[75,5]]}]
 p=defaults(c);p['peak']=25
 a=evaluate(c,p)['hours'][8]['routes'][0];p['travelators']=[{'xy':[55,5.8],'length':8,'route_id':'E__G__International'}];b=evaluate(c,p)['hours'][8]['routes'][0]
 assert a['distance_m']==b['distance_m']==70 and isclose(b['assisted_m'],8)
 assert isclose(a['movement_min']-b['movement_min'],8*(1/66-1/96))
 assert b['total_min']<a['total_min'];assert isclose(a['segments'][0]['movement_min'],b['segments'][0]['movement_min']);assert b['segments'][-1]['movement_min']<a['segments'][-1]['movement_min']

def test_grid_fallback(tmp_path,monkeypatch):
 from app import grid_intelligence,visibility
 calls=[]
 def grid(c,step):
  calls.append(step);return {'status':'OVER_LIMIT'} if step==1.5 else {'status':'OK','points':[],'grid_step_m':step}
 monkeypatch.setattr(grid_intelligence,'analyze_grid',grid)
 assert server.saved_grid(tmp_path,model())['grid_step_m']==2.75 and calls==[1.5,2.75]
 calls.clear()
 def vga(c,**kw):
  step=kw['spacing'];calls.append(step);return {'status':'OVER_LIMIT'} if step==1.5 else {'status':'OK','grid_spacing_m':step}
 monkeypatch.setattr(visibility,'vga',vga)
 assert server.saved_vga(tmp_path,model())['grid_spacing_m']==2.75 and calls==[1.5,2.75]
