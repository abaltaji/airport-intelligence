"""Local-only HTTP application. Launch: python run_app.py"""
from __future__ import annotations
import base64, json, os, traceback, uuid, webbrowser, hashlib
from threading import RLock
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit,unquote
from .engine import ROOT, from_candidate,from_ifc,evaluate,provisional_performance_scenario, jread,write

WORK=ROOT/'workspace'; WEB=ROOT/'app'/'web';MAX_BYTES=75*1024*1024
_GRID_RESULTS={}
_VGA_LOCK=RLock()
_VGA_CACHE_VERSION=7
_PROJECT_LOCKS={}
_PROJECT_LOCK_GUARD=RLock()
CACHE_REVISION="0.9.7"
WORK.mkdir(exist_ok=True)

def names():
 out=[]
 for p in sorted(WORK.glob('*/candidate.json')):
  try:
   a=jread(p);out.append({'id':p.parent.name,'name':a['name'],'source':a.get('source'),'spaces':len(a['spaces']),'connections':len(a['connections']),'date':p.stat().st_mtime})
  except Exception:continue
 return out

def saved_vga(directory,candidate):
 """Compute standard VGA once per geometry/settings revision, then persist it."""
 from .visibility import geometry_digest,vga
 path=directory/'visibility_vga.json'
 key={'version':_VGA_CACHE_VERSION,'geometry':geometry_digest(candidate),'eye_height_m':1.6,'spacing_m':[1.5,2.75],'max_points':300}
 with _VGA_LOCK:
  try:
   cached=jread(path)
   if cached.get('key')==key:return cached['result']
  except (OSError,ValueError,KeyError,TypeError):pass
  try:
   result=vga(candidate,eye_height=1.6,spacing=1.5,max_points=300,allow_partial=True,full_grid=True,allow_footprint_preview=True)
   if result.get('status')=='OVER_LIMIT':result=vga(candidate,eye_height=1.6,spacing=2.75,max_points=300,allow_partial=True,full_grid=True,allow_footprint_preview=True)
  except Exception as exc:
   # A visibility failure must not prevent the other graph results from loading.
   return {'status':'ERROR','reason':'Automatic VGA could not complete: '+str(exc)}
  tmp=path.with_suffix('.tmp')
  write(tmp,{'key':key,'result':result});tmp.replace(path)
  return result


def project_lock(directory):
 with _PROJECT_LOCK_GUARD:return _PROJECT_LOCKS.setdefault(str(directory),RLock())

def fingerprint(obj):
 return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def atomic_write(path,obj):
 tmp=path.with_name(path.name+'.tmp');write(tmp,obj);tmp.replace(path)

def active_parameters(directory,c):
 from .scenario_v090 import defaults,normalize
 try:return normalize(c,jread(directory/'parameters_v096.json'))
 except (OSError,ValueError,KeyError,TypeError):pass
 try:
  old=jread(directory/'scenarios_v090.json');return normalize(c,old['scenarios'][old['active']])
 except (OSError,ValueError,KeyError,TypeError):return normalize(c,defaults(c))

def saved_operations(directory,c,parameters=None,reset=False):
 from .scenario_v090 import defaults,normalize,evaluate as evaluate_scenario
 with project_lock(directory):
  params=normalize(c,defaults(c) if reset else parameters if parameters is not None else active_parameters(directory,c))
  key={'revision':CACHE_REVISION,'candidate':fingerprint(c),'parameters':fingerprint(params)}
  path=directory/'operations_v096.json'
  try:
   cached=jread(path)
   if cached.get('key')==key:return cached['result']
  except (OSError,ValueError,KeyError,TypeError):pass
  result=evaluate_scenario(c,params)
  atomic_write(directory/'parameters_v096.json',params)
  atomic_write(path,{'key':key,'result':result})
  return result

def saved_grid(directory,c):
 from .grid_intelligence import analyze_grid,demand_memberships
 # Exclude equipment/demand attributes from the static geometry cache.
 from .visibility import geometry_digest
 key={'revision':CACHE_REVISION,'geometry':geometry_digest(c),'portals':fingerprint(c.get('verified_portals',[])),'blockers':fingerprint(c.get('pedestrian_blocker_parts',c.get('pedestrian_blockers_xy_m',[]))),'routes':fingerprint([c.get('journeys'),c.get('domestic_journeys')]),'wall':c.get('diagnostics',{}).get('wall_geometry',{}),'step':[1.5,2.75]}
 path=directory/'grid_v096.json'
 with project_lock(directory):
  try:
   cached=jread(path)
   if cached.get('key')==key:return cached['result']
  except (OSError,ValueError,KeyError,TypeError):pass
  try:
   result=analyze_grid(c,1.5)
   if result.get('status')=='OVER_LIMIT':result=analyze_grid(c,2.75)
   result['demand_memberships']=demand_memberships(c,result)
  except Exception as exc:result={'status':'ERROR','reason':str(exc),'points':[]}
  if result.get('status')!='ERROR':atomic_write(path,{'key':key,'result':result})
  return result

def record(id):
 directory=WORK/id
 if not (directory/'candidate.json').exists():raise ValueError('Unknown candidate')
 with project_lock(directory):
  c=jread(directory/'candidate.json'); e=jread(directory/'evaluation.json') if (directory/'evaluation.json').exists() else evaluate(c)
  if 'provisional_performance' not in e or 'flow_analysis' not in e:
   e=evaluate(c);atomic_write(directory/'evaluation.json',e)
  grid=saved_grid(directory,c);visibility=saved_vga(directory,c)
  try:operations=saved_operations(directory,c);error=None
  except Exception as exc:operations=None;error=str(exc)
  return {'id':id,'candidate':c,'evaluation':e,'visibility_vga':visibility,'grid':grid,'operations':operations,'operations_error':error}

def install_sample():
 directory=WORK/'sample-001'
 if (directory/'candidate.json').exists():return
 candidate=jread(ROOT/'data/candidates/candidate_001_ifc_review_v1.json')
 geom=jread(ROOT/'reports/geometry_diagnostics.json')
 way=jread(ROOT/'outputs/step3d/waypoint_navigation_graph.json')
 g_report=jread(ROOT/'outputs/step3d/geometry_enrichment_report.json')
 c=from_candidate(candidate,way,geom); c['name']='Sample Departure Terminal · Option A';c['source']='SAMPLE_JSON'
 for j in c['journeys']:
  k='checkin_required_example' if j['id']=='with_checkin' else 'non_checkin_example'
  r=g_report['routes'].get(k,{})
  if r.get('length_m') is not None:
   j['distance_m']=r['length_m'];j['time_min']=r['estimated_minutes_at_1_1_mps'];j['distance_method']='PREVIOUS_IFC_GEOMETRIC_PROXY';j['path']= ['S_'+stop for stop in r['ordered_stops']]
 c['warnings']=['Sample test model, not a real airport operating assessment.','Distances use the approved Phase 1 geometric proxy.']
 write(directory/'candidate.json',c)
 eval_report=evaluate(c)
 previous=jread(ROOT/'outputs/evaluation/candidate_001_evaluation.json')
 eval_report['checks']=[{'indicator':x['indicator_id'].replace('_',' ').title(),'result':x['result'],'reason':x['explanation']} for x in previous['functional_checks']]
 eval_report['summary']={k:sum(x['result']==k for x in eval_report['checks']) for k in ('PASS','FAIL','WARNING')}
 write(directory/'evaluation.json',eval_report)

class Handler(BaseHTTPRequestHandler):
 def log_message(self,fmt,*args):return
 def send(self,code,body,ctype='application/json'):
  out=(json.dumps(body,ensure_ascii=False).encode('utf-8') if ctype=='application/json' else body)
  self.send_response(code);self.send_header('Content-Type',ctype+'; charset=utf-8');self.send_header('Content-Length',str(len(out)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(out)
 def fail(self,status,message):self.send(status,{'error':str(message)})
 def do_GET(self):
  try:
   path=urlsplit(self.path).path
   if path=='/api/benchmark':return self.send(200,{'graphs':{k:jread(ROOT/'knowledge_base'/('benchmark_'+k+'_v2.json')) for k in ('adjacency','navigation','visibility')},'scenario':jread(ROOT/'knowledge_base/numerical_benchmark_register_v4.json')})
   if path=='/api/candidates':return self.send(200,{'candidates':names()})
   if path.startswith('/api/candidates/'):
    id=path.split('/')[-1]
    if not id.replace('-','').isalnum():return self.fail(400,'Invalid candidate ID')
    return self.send(200,record(id))
   if path=='/':path='/welcome.html'
   target=(WEB/unquote(path).lstrip('/')).resolve()
   if WEB.resolve() not in target.parents:return self.fail(403,'Not permitted')
   if not target.is_file():return self.fail(404,'Not found')
   ctype= 'text/html' if target.suffix=='.html' else 'text/javascript' if target.suffix=='.js' else 'text/css' if target.suffix=='.css' else 'image/svg+xml' if target.suffix=='.svg' else 'text/plain'
   return self.send(200,target.read_bytes(),ctype)
  except Exception as ex:return self.fail(500,str(ex))
 def do_POST(self):
  try:
   raw_length=int(self.headers.get('Content-Length','0'))
   if raw_length<=0 or raw_length>MAX_BYTES*1.4:return self.fail(413,'Upload too large (maximum 75MB)')
   body=json.loads(self.rfile.read(raw_length))
   route=urlsplit(self.path).path
   if route in ('/api/parameters','/api/scenario'):
    rid=str(body.get('id',''))
    if not rid.replace('-','').isalnum():return self.fail(400,'Invalid candidate ID')
    directory=WORK/rid;c=jread(directory/'candidate.json')
    action=body.get('action','evaluate')
    if action not in ('evaluate','reset','compare','get'):return self.fail(400,'Saved configurations are no longer supported.')
    result=saved_operations(directory,c,None if action in ('compare','get') else body.get('parameters'),reset=action=='reset')
    return self.send(200,{'result':result,'saved':result['parameters']})
   if route=='/api/grid':
    rid=str(body.get('id',''))
    if not rid.replace('-','').isalnum():return self.fail(400,'Invalid candidate ID')
    directory=WORK/rid;cand=jread(directory/'candidate.json')
    return self.send(200,saved_grid(directory,cand))
   if route=='/api/visibility':
    rid=str(body.get('id',''))
    if not rid.replace('-','').isalnum():return self.fail(400,'Invalid candidate ID')
    c=jread(WORK/rid/'candidate.json')
    from .visibility import isovist,vga
    eye=1.6
    if body.get('mode')=='vga':
     return self.send(200,saved_vga(WORK/rid,c))
    xy=body.get('xy')
    if not isinstance(xy,list) or len(xy)!=2:return self.fail(400,'Select a viewpoint on the floor plan')
    return self.send(200,isovist(c,xy,eye,allow_partial=True,allow_footprint_preview=True))
   if route=='/api/import':
    filename=Path(body.get('filename','candidate.json')).name
    ext=Path(filename).suffix.lower()
    if ext not in ('.ifc','.json'):return self.fail(400,'Only IFC and JSON are accepted')
    content=base64.b64decode(body['content'],validate=True)
    if len(content)>MAX_BYTES:return self.fail(413,'File larger than 75MB')
    rid=uuid.uuid4().hex[:12];d=WORK/rid;d.mkdir(parents=True)
    (d/filename).write_bytes(content)
    if ext=='.ifc':
     import re
     upper=content.upper()
     counts={name:len(re.findall(rb'#[0-9]+\s*=\s*'+name.encode()+rb'\s*\(',upper)) for name in ('IFCSPACE','IFCDOOR','IFCOPENINGELEMENT')}
     limits={'IFCSPACE':180,'IFCDOOR':220,'IFCOPENINGELEMENT':250}
     excess=[f'{name}: {counts[name]} > {maximum}' for name,maximum in limits.items() if counts[name]>maximum]
     if excess:raise ValueError('IFC exceeds validated research-model complexity envelope: '+', '.join(excess)+'. Export a simpler passenger-terminal IFC.')
     c=from_ifc(d/filename)
    else:
     source=json.loads(content)
     if not isinstance(source,dict) or not isinstance(source.get('spaces'),list) or not source['spaces']:
      raise ValueError('Candidate JSON must contain a nonempty spaces array.')
     if not source.get('app_format') and ('navigation_nodes' not in source or 'navigation_edges' not in source):
      raise ValueError('Candidate JSON must contain navigation_nodes and navigation_edges arrays.')
     # Optional geometry and waypoint sidecars can be supplied when importing.
     geo=body.get('geometry');way=body.get('waypoints')
     c=from_candidate(source,way,geo)
    c['candidate_id']=rid
    write(d/'candidate.json',c);write(d/'evaluation.json',evaluate(c))
    return self.send(200,record(rid))
   if route=='/api/analyze':
    rid=str(body['id']);
    if not rid.replace('-','').isalnum():return self.fail(400,'Invalid candidate ID')
    c=jread(WORK/rid/'candidate.json')
    # Persist confirmed inputs on the associated functional node, not the whole airport.
    import math
    updates=body.get('node_inputs',{})
    if not isinstance(updates,dict):raise ValueError('Invalid node inputs')
    byid={sp['id']:sp for sp in c['spaces']}
    for sid,values in updates.items():
     if sid not in byid or not isinstance(values,dict):raise ValueError('Unknown space or invalid node input')
     sp=byid[sid]
     for key in ('equipment_quantity','net_usable_area_m2','assigned_demand_pax_h'):
      if key not in values:continue
      value=values[key]
      if not isinstance(value,(int,float)) or isinstance(value,bool) or not math.isfinite(value) or value<0 or (key=='equipment_quantity' and int(value)!=value):raise ValueError('Invalid node value: '+key)
      sp[key]=int(value) if key=='equipment_quantity' else value
      if key=='equipment_quantity':sp['equipment_source']='Project-defined quantity'
      if key=='net_usable_area_m2':sp['area_source']='Project-defined usable area'
    if updates:write(WORK/rid/'candidate.json',c)
    e=evaluate(c,body.get('facilities'),body.get('targets'))
    if rid=='sample-001':
     prior=jread(ROOT/'outputs/evaluation/candidate_001_evaluation.json')
     prev=[{'indicator':x['indicator_id'].replace('_',' ').title(),'result':x['result'],'reason':x['explanation']} for x in prior['functional_checks']]
     extra=[x for x in e['checks'] if x['indicator'].startswith('Walking distance') or x['indicator'].startswith('processing_capacity') or x['indicator'].startswith('usable_area') or x['indicator']=='Facility input validation' or x['indicator']=='Scoring configuration']
     e['checks']=prev+extra;e['summary']={k:sum(x['result']==k for x in e['checks']) for k in ('PASS','FAIL','WARNING')}
    write(WORK/rid/'evaluation.json',e)
    return self.send(200,record(rid))
   return self.fail(404,'Unknown endpoint')
  except Exception as ex:
   self.fail(422,str(ex))

def main(host='127.0.0.1',port=8765):
 install_sample()
 httpd=ThreadingHTTPServer((host,int(port)),Handler)
 print('Airport Intelligence v0.9.7 → http://'+host+':'+str(port))
 print('Press Ctrl+C to stop.');httpd.serve_forever()
