"""Airport Intelligence v0.8 app adapter.
Design-stage proxy calculations, never a certification of walkability, access or capacity.
Legacy pipeline preserved separately in scripts/.
"""
from __future__ import annotations
from collections import defaultdict
import hashlib, heapq, json, math, re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def jread(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def write(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,indent=2,ensure_ascii=False),encoding='utf-8')
def slug(x):return re.sub(r'[^A-Za-z0-9]+','_',str(x)).strip('_').upper() or 'SPACE'
def classify(name, code=None):
 """Classify airport rooms using both descriptive IfcSpace.LongName and Name/number.

 A broad function category does not certify passenger access; ambiguous names
 remain unclassified rather than silently assigned to public circulation.
 """
 label=str(name or '').casefold(); number=str(code or '').casefold()
 merged=' '.join((label,number))
 normalized=re.sub(r'[^a-z0-9]+',' ',merged).strip()
 def has(*words):return any(re.search(r'(?<![a-z0-9])'+re.escape(w)+r'(?![a-z0-9])',normalized) for w in words)
 prefix=re.split(r'[-_\s0-9]+',str(code or name or '').upper())[0]
 # Order matters: special restricted types must not become public amenities.
 if has('police','office','offices','administration','admin','bhs','baggage handling','baggage office',
        'electrical','mechanical','plant','server','technical','maintenance','staff','utility','utilities',
        'control room','storage','store','warehouse','service room','equipment','security office','back of house') or prefix in ('BHS','POLICE','OFFICE','MECH','ELEC','STAFF','TECH','BOH','MIV'):
  return 'restricted'
 if has('passport','immigration','border control') or prefix in ('PASS','IMM'):return 'passport'
 if has('self service kiosk','check in kiosk','cuss kiosk') or prefix=='KIOSK':return 'kiosk'
 if has('bag drop','baggage drop') or prefix=='BAGDROP':return 'bagdrop'
 if has('checkin','check in','check','check in counters','ticketing') or prefix in ('CHECK','CHECKIN','CI'):return 'checkin'
 if has('security','screening','security check') or prefix in ('SEC','PRESEC','POSTSEC'):
  if has('pre security') or prefix=='PRESEC':return 'presecurity'
  if has('post security') or prefix=='POSTSEC':return 'postsecurity'
  return 'security_screening' if (prefix=='SEC' or has('screening','security check')) else 'security'
 if has('entrance','entry','arrival entrance','departure entrance') or prefix in ('ENT','ENTRY'):return 'entrance'
 if has('gate','boarding gate') or prefix=='GATE':return 'gate'
 if has('stair','stairs','staircase','elevator','elevators','lift','escalator','ramp') or prefix in ('STAIR','STAIRS','ELEV','LIFT','ESC'):return 'vertical_circulation'
 if has('circulation','corridor','passage','passengers circulation') or prefix in ('CIRC','CIRCULATION','CORR'):return 'circulation'
 if has('waiting','seating','holding','holdroom','seating area') or prefix in ('WAITING','WAIT','SEATING'):return 'waiting'
 if has('atm','prayer','toilet','toilets','wc','restroom','washroom','cafe','coffee','restaurant',
        'food','duty free','retail','shop','commercial','information','first aid') or prefix in ('ATM','WC','CAFE','PRAYER','DF','RETAIL','SHOP','FNB'):
  return 'amenity'
 if has('lounge') or prefix=='LOUNGE':return 'lounge'
 if has('pier') or prefix=='PIER':return 'pier'
 if has('hall','concourse','lobby','atrium') or prefix in ('HALL','LOBBY'):return 'hall'
 return 'unclassified'

def processing_stage(space_type):
 """Map display-oriented functions to mandatory departure processing stages.

 Legacy security values represent screening checkpoints only in older exports.
 Security offices, police and technical spaces are always restricted.
 """
 return 'security' if space_type in ('security_screening','security') else space_type

def space_function_label(space_type):
 return {'security_screening':'Security Screening','security':'Security Screening',
         'checkin':'Check-in','passport':'Passport Control','restricted':'Restricted / Technical'}.get(space_type,space_type.replace('_',' ').title())


def dt(a,b):return math.hypot(a[0]-b[0],a[1]-b[1])
def center(b):return [round((b[0]+b[2])/2,3),round((b[1]+b[3])/2,3)]
def boxdistance(b,p):return math.hypot(max(b[0]-p[0],0,p[0]-b[2]),max(b[1]-p[1],0,p[1]-b[3]))
def boundarydistance(b,p):
 if boxdistance(b,p)>0:return boxdistance(b,p)
 return min(abs(p[0]-b[0]),abs(p[0]-b[2]),abs(p[1]-b[1]),abs(p[1]-b[3]))
DEFAULT_STAGES=('checkin','security','passport')
AIRPORT02_STAGES=('security','checkin','security','passport')

def project_stages(source_name,spaces=None):
 """One checkpoint order per project, not a passenger-scenario dropdown.

 Explicit project rules live in config/airport_checkpoint_sequences.json.
 An unfamiliar project retains the existing AIRPORT_O1 order; the UI must
 disclose the active sequence so assumptions cannot be mistaken for evidence.
 """
 rules=jread(ROOT/'config/airport_checkpoint_sequences.json')
 stem=Path(str(source_name)).stem.lower()
 stem=re.sub(r'\s*\(\d+\)$','',stem)
 for prefix,stages in rules.get('by_model_prefix',{}).items():
  if stem.startswith(prefix.lower()):return tuple(stages)
 # Generic policy: use explicitly named entrance screening roles if identifiable;
 # otherwise the standard full-service sequence is a disclosed reference.
 if spaces:
  entry=[x for x in spaces if processing_stage(x['type'])=='security' and re.search(r'entrance|entry|initial|pre.check.in',str(x.get('display_name',x.get('name',''))),re.I)]
  if entry:
   for x in spaces:
    if processing_stage(x['type'])=='security':x['checkpoint_role']='entry_screening' if x in entry else 'post_checkin_screening'
   return ('security','checkin','security','passport')
 return tuple(rules['default'])

def apply_project_checkpoint_roles(source_name, spaces):
 """Assign project-defined processing roles without changing equipment types."""
 rules=jread(ROOT/'config/airport_checkpoint_sequences.json')
 stem=Path(str(source_name)).stem.lower()
 for prefix,roles in rules.get('checkpoint_roles_by_model_prefix',{}).items():
  if not stem.startswith(prefix.lower()):continue
  byname={slug(name):role for role,names in roles.items() for name in names}
  for sp in spaces:
   if processing_stage(sp['type'])=='security':
    sp['checkpoint_role']=byname.get(slug(sp.get('name','')),'unassigned_screening')
  return True
 return False

def has_stage_roles(spaces, stages):
 return stages.count('security')>1 and any(s.get('checkpoint_role') for s in spaces)

def stage_match(space, stages, k, first_security='', strict=False):
 if k>=len(stages):return False
 typ=processing_stage(space['type'])
 if typ!=stages[k]:return False
 if typ!='security':return True
 if strict:
  role='entry_screening' if 'security' not in stages[:k] else 'post_checkin_screening'
  return space.get('checkpoint_role')==role and space['id']!=first_security
 return space['id']!=first_security

def stage_transition_allowed(source, target, stages, k, first_security='', strict=False):
 """Permit circulation, but never enter a previous/future processing room in a role-specific journey."""
 typ=processing_stage(target['type'])
 if typ in ('restricted','unclassified','staff','technical'):return False

 if source['id']==target['id']:return True # leave a just-served room via its own portal
 if strict and stage_match(source,stages,k,first_security,True):return False # reach the service anchor before leaving the room
 if typ=='gate':return k==len(stages)
 if strict and typ in ('security','checkin','passport'):
  return stage_match(target,stages,k,first_security,True)
 if k<len(stages) and typ in stages[k+1:] and typ!=stages[k] and typ not in stages[:k]:return False
 return True

def stage_cost_advance(cost, k, strict):
 # All stages share a single objective: total geometric path length.
 return cost

def graph_routes(spaces,edges,stages=None):
 """Ordered checkpoint search over a passenger-accessible room network.

 Intermediate circulation, retail, seating and amenity spaces are allowed.
 Repeated screening stages require DISTINCT checkpoint rooms.
 This topological graph never certifies walking distances or geometry.
 """
 stages=tuple(stages or DEFAULT_STAGES)
 strict=has_stage_roles(spaces,stages)
 ids={s['id']:s for s in spaces};adj={sid:[] for sid in ids}
 for edge in edges:
  a,b=edge['a'],edge['b']
  if a not in ids or b not in ids or ids[a]['type']=='restricted' or ids[b]['type']=='restricted':continue
  w=edge.get('length_m')
  if w is None:w=dt(ids[a]['xy'],ids[b]['xy'])
  adj[a].append((b,w));adj[b].append((a,w))
 origins=[x for x in spaces if x['type']=='entrance'];gates=[x for x in spaces if x['type']=='gate']
 missing=[typ for typ in set(stages) if not any(processing_stage(x['type'])==typ for x in spaces)]
 if strict:missing=[f'{typ}:{k}' for k,typ in enumerate(stages) if not any(stage_match(x,stages,k,strict=True) for x in spaces)]
 if not origins or not gates:return []
 journeys=[]
 for entrance in origins:
  start=entrance['id'];initial=(start,0,'');queue=[((0.,),initial)];best={initial:(0.,)};parents={}
  if not missing:
   while queue:
    d,state=heapq.heappop(queue);u,k,first_security=state
    if d!=best.get(state):continue
    typ=processing_stage(ids[u]['type'])
    if typ=='gate':continue
    if stage_match(ids[u],stages,k,first_security,strict):
     next_first=first_security or (u if typ=='security' else '')
     nxt=(u,k+1,next_first)
     nd=stage_cost_advance(d,k,True) if strict else d
     if nxt not in best or nd<best[nxt]:
      best[nxt]=nd;parents[nxt]=state;heapq.heappush(queue,(nd,nxt))
     continue
    for v,w in adj[u]:
     vt=processing_stage(ids[v]['type'])
     if not stage_transition_allowed(ids[u],ids[v],stages,k,first_security,strict):continue
     nxt=(v,k,first_security);nd=d[:-1]+(d[-1]+w,)
     if nxt not in best or nd<best[nxt]:
      best[nxt]=nd;parents[nxt]=state;heapq.heappush(queue,(nd,nxt))
  for gate in gates:
   goals=[(cost,state) for state,cost in best.items() if state[0]==gate['id'] and state[1]==len(stages)]
   found=min(goals) if goals else None;trace=[];room_ids=[];checkpoint_ids=[]
   if found:
    cursor=found[1];trace=[cursor]
    while cursor in parents:cursor=parents[cursor];trace.append(cursor)
    trace.reverse()
    for u,k,_ in trace:
     if not room_ids or room_ids[-1]!=u:room_ids.append(u)
    checkpoint_ids=[trace[i][0] for i in range(1,len(trace)) if trace[i][1]>trace[i-1][1]]
   success=bool(found) and len(checkpoint_ids)==len(stages)
   journeys.append({'id':'departure_'+slug(entrance['name']).lower()+'__'+slug(gate['name']).lower(),
     'name':entrance['name']+' → '+gate['name'],'origin_id':start,'destination_id':gate['id'],
     'path':room_ids if success else [],'distance_m':round(sum(found[0]),2) if success else None,
     'time_min':round(sum(found[0])/66,2) if success else None,
     'checkpoint_stages':list(stages),'checkpoint_ids':checkpoint_ids,
     'checkpoints':[ids[r]['name'] for r in checkpoint_ids],
     'status':'PASS' if success else 'FAIL',
     'explanation':('Ordered room-graph route; actual wall geometry and permission checks still required.' if success else 'No ordered passenger-space room-graph route, or a required distinct checkpoint is missing.'),
     'distance_method':'ROOM_CENTRE_GEOMETRIC_PROXY' if success else 'NOT_VERIFIED'})
 return journeys

def evaluate_route_checkpoints(room_ids, spaces, stages):
 """Read checkpoint occurrences in walking order; no imposed passage detours.

 A second security stage requires a different physical screening room.
 Intermediate circulation/retail/waiting rooms do not affect stage matching.
 """
 lookup={s['id']:s for s in spaces};stages=tuple(stages or ())
 visited=[];ordered=[];k=0;first_security='';strict=has_stage_roles(spaces,stages);violations=[];previous=None
 for sid in room_ids:
  if sid not in lookup or sid==previous:continue
  previous=sid
  kind=processing_stage(lookup[sid]['type'])
  if kind in ('security','checkin','passport') and (not visited or visited[-1]!=sid):visited.append(sid)
  if stage_match(lookup[sid],stages,k,first_security,strict):
   if kind=='security' and not first_security:first_security=sid
   ordered.append(sid);k+=1
  elif strict and kind in ('security','checkin','passport'):
   violations.append(sid)
 return {'checkpoint_ids':ordered,'encountered_processing_ids':visited,
         'checkpoint_stages':list(stages),'checkpoint_valid':k==len(stages) and not violations,'out_of_order_processing_ids':violations,
         'missing_checkpoint_stages':list(stages[k:])}


def shortest_graph_routes(spaces,edges,stages=None):
 """Unconstrained entrance-to-gate Dijkstra; never substitute proxy lengths for measurements."""
 stages=tuple(stages or DEFAULT_STAGES)
 lookup={s['id']:s for s in spaces};adj={sid:[] for sid in lookup}
 for e in edges:
  a,b=e['a'],e['b']
  if a not in lookup or b not in lookup or lookup[a]['type']=='restricted' or lookup[b]['type']=='restricted':continue
  w=e.get('length_m')
  if w is None:w=dt(lookup[a]['xy'],lookup[b]['xy'])
  if w is None:continue
  adj[a].append((b,w));adj[b].append((a,w))
 result=[]
 for origin in (s for s in spaces if s['type']=='entrance'):
  start=origin['id'];distances={start:0.};previous={};heap=[(0.,start)]
  while heap:
   cost,u=heapq.heappop(heap)
   if cost>distances.get(u,float('inf'))+1.e-8:continue
   for v,w in adj[u]:
    new=cost+w
    if new<distances.get(v,float('inf'))-1.e-8:
     distances[v]=new;previous[v]=u;heapq.heappush(heap,(new,v))
  for gate in (s for s in spaces if s['type']=='gate'):
   goal=gate['id'];route=[]
   if goal in distances:
    node=goal;route=[node]
    while node!=start:node=previous[node];route.append(node)
    route.reverse()
   evidence=evaluate_route_checkpoints(route,spaces,stages)
   result.append({'id':'departure_'+slug(origin['name']).lower()+'__'+slug(gate['name']).lower(),
      'name':origin['name']+' → '+gate['name'],'origin_id':start,'destination_id':goal,
      'path':route,'distance_m':None,'time_min':None,'topological_status':'PASS' if route else 'FAIL',
      'status':'WARNING' if route else 'FAIL','checkpoint_evidence':'ROOM_GRAPH_ONLY' if route else 'NOT_VERIFIED',
      **evidence,'checkpoints':[lookup[i]['name'] for i in evidence['checkpoint_ids']],
      'explanation':('Shortest room-graph connectivity only, measured geometry still required.' if route else 'No entrance-to-gate passenger-space connection exists.'),
      'distance_method':'NOT_MEASURED_ROOM_GRAPH'})
 return result

def from_candidate(obj,sidecar=None,geometry=None):
 # Handles current v1.0 Candidate JSON and pre-processed app JSON.
 if isinstance(obj.get('spaces'),list) and obj.get('connections') is not None and obj.get('app_format'):
  return obj
 spaces=[]
 for s in obj.get('spaces',[]):
  sid=s.get('space_id') or s.get('id');name=s.get('original_name') or s.get('name') or sid
  typ=classify(name,s.get('number') or s.get('space_id'))
  area=s.get('gross_area_m2') or s.get('area_m2')
  spaces.append({'id':sid,'name':name,'type':typ,'area_m2':area,'ifc_guid':str(s.get('geometry_ref') or ''),'bounds':None,'xy':None,'level':s.get('level_id'),'evidence':'CANDIDATE_JSON'})
 if geometry:
  for s in spaces:
   match=next((x for x in geometry.get('spaces',[]) if x.get('space_id')==s['id']),None)
   if match and match.get('bounds_m'):
    s['bounds']=[round(v,3) for v in match['bounds_m']];s['xy']=center(s['bounds'])
    if match.get('polygon_xy_m'):s['polygon']=match['polygon_xy_m']
 for i,s in enumerate(spaces):
  if s['xy'] is None:s['xy']=[i*18.,0.]
 edges=[];node_lookup={n['node_id']:n.get('space_id') or 'S_'+n['node_id'].removeprefix('N_') for n in obj.get('navigation_nodes',[])}
 seen=set()
 for e in obj.get('navigation_edges',[]):
  a=node_lookup.get(e.get('from_node'));b=node_lookup.get(e.get('to_node'))
  if not a or not b or a==b:continue
  key=tuple(sorted([a,b]));
  if key in seen:continue
  seen.add(key);length=None
  for v in ('walking_length_m','distance_m','length_m'):
   if isinstance(e.get(v),(int,float)):length=e[v];break
  edges.append({'id':e.get('edge_id') or f'E_{len(edges)}','a':a,'b':b,'length_m':length,'method':'UNMEASURED_CONNECTION' if length is None else 'CANDIDATE_MEASUREMENT'})
 if sidecar:
  wnodes={n['node_id']:n for n in sidecar.get('nodes',[])}
  mapping={}
  for x in sidecar.get('edges',[]):
   s=wnodes.get(x['source'],{}).get('space_id');t=wnodes.get(x['target'],{}).get('space_id')
   if s and t and s!=t:
    mapping[tuple(sorted([s,t]))]=x.get('length_m')
  for e in edges:
   pair=tuple(sorted([e['a'],e['b']]))
   if e['length_m'] is None and all(next((sp for sp in spaces if sp['id']==k),{}).get('bounds') for k in pair):
    aa=next(sp for sp in spaces if sp['id']==e['a']);bb=next(sp for sp in spaces if sp['id']==e['b'])
    e['length_m']=round(dt(aa['xy'],bb['xy']),2);e['method']='ROOM_CENTRE_CONNECTIVITY_PROXY'
 sources=[];scenarios=graph_routes(spaces,edges)
 if not geometry and not sidecar:
  for j in scenarios:
   j['distance_m']=None;j['time_min']=None;j['distance_method']='NO_GEOMETRY_INPUT'
 # The previously measured journey values are in a separate report, not the core candidate.
 return {'app_format':'0.8','candidate_id':obj.get('candidate_id','candidate'), 'name':obj.get('candidate_name',obj.get('candidate_id','Candidate')), 'spaces':spaces,'connections':edges,'journeys':scenarios,'waypoints':sidecar if sidecar else None,'source':'JSON','warnings':['Distances derived from room centres if no route metrics are bundled.','Functional classification inferred from available space names.'],'source_data':{'original_candidate':True}}



def polygondistance(poly,p):
 try:
  if not poly or len(poly)<3:return None
  from shapely.geometry import Point,Polygon
  shape=Polygon(poly)
  if not shape.is_valid:shape=shape.buffer(0)
  if shape.is_empty:return None
  return float(Point(p[0],p[1]).distance(shape.boundary))
 except Exception:return None

def rank_spaces_for_door(spaces,point):
 ranked=[]
 for s in spaces:
  bboxd=boundarydistance(s['bounds'],point)
  from .geometry_v095 import shape
  from shapely.geometry import Point
  g=shape(s);polyd=float(Point(point).distance(g.boundary)) if not g.is_empty else None
  matchd=polyd if polyd is not None else bboxd
  ranked.append({'space':s,'bbox_boundary_distance_m':round(float(bboxd),3),'polygon_boundary_distance_m':None if polyd is None else round(float(polyd),3),'match_distance_m':round(float(matchd),3)})
 return sorted(ranked,key=lambda x:(x['match_distance_m'],x['bbox_boundary_distance_m'],x['space']['name']))

def choose_door_pair(ranked):
 if len(ranked)<2:return None,'Fewer than two space candidates exist around the door midpoint'
 a,b=ranked[0],ranked[1]; third=ranked[2] if len(ranked)>2 else None
 gap=(third['match_distance_m']-b['match_distance_m']) if third else 9e9
 strong_pair=b['match_distance_m']<=0.35 and gap>=0.35
 if strong_pair:return (a,b),'POLYGON_NEAREST_BOUNDARY_PAIR'
 bbox_close=[x for x in ranked if x['bbox_boundary_distance_m']<=0.9]
 if len(bbox_close)==2:return (bbox_close[0],bbox_close[1]),'BOUNDARY_TOLERANCE_PAIR'
 if b['match_distance_m']<=0.2 and (not third or third['match_distance_m']>=b['match_distance_m']+0.2):
  return (a,b),'NEAREST_PAIR_WITH_CLEAR_GAP'
 top=[(x['space']['name'],x['match_distance_m']) for x in ranked[:3]]
 return None,'Door association remained ambiguous from geometric proximity: '+', '.join(f"{n} {d:.3f} m" for n,d in top)

def extract_space_properties(sp,polygon,scale):
 """Prefer exported IFC quantities; do not mislabel net footprint as gross area."""
 area=None;area_type=None;level=None
 try:
  import ifcopenshell.util.element
  q=ifcopenshell.util.element.get_psets(sp,qto_only=True)
  for qty in q.values():
   for key in ('GrossFloorArea','GrossArea','NetFloorArea','NetArea'):
    val=qty.get(key)
    if isinstance(val,(int,float)) and val>0:
     area=round(float(val)*scale*scale,2)
     area_type='EXPORTED_GROSS' if key in ('GrossFloorArea','GrossArea') else 'EXPORTED_NET'
     break
   if area is not None:break
  if area is None:
   for props in ifcopenshell.util.element.get_psets(sp).values():
    for key in ('Area','Room Area','GrossFloorArea','NetFloorArea'):
     val=props.get(key)
     if isinstance(val,(int,float)) and val>0:
      area=round(float(val)*scale*scale,2);area_type='EXPORTED_AREA_UNSPECIFIED';break
    if area is not None:break
 except Exception:pass
 if area is None and polygon and len(polygon)>=3:
  try:
   from shapely.geometry import Polygon
   area=round(float(Polygon(polygon).area),2)
   area_type='GEOMETRIC_FOOTPRINT_NOT_GROSS'
  except Exception:pass
 try:
  # IFC hierarchical containment follows IfcRelAggregates or spatial containment.
  parents=[];visited=set();node=sp
  for _ in range(8):
   parent=None
   for rel in getattr(node,'Decomposes',[]) or []:
    parent=getattr(rel,'RelatingObject',None)
    if parent:break
   if parent is None:
    for rel in getattr(node,'ContainedInStructure',[]) or []:
     parent=getattr(rel,'RelatingStructure',None)
     if parent:break
   if parent is None or parent.id() in visited:break
   visited.add(parent.id());parents.append(parent)
   if parent.is_a('IfcBuildingStorey'):
    level=parent.Name or 'Unnamed storey';break
   node=parent
 except Exception:pass
 return area,area_type,level

def _open_passage_candidates(pa, pb, tolerance=0.45):
 """Sample overlapping near-parallel room edges, not just a single corner.

 IFC mesh footprints may differ by centimeters even where a passage exists.
 A nearest-point-only probe often lands on a wall at an edge endpoint.
 Candidate points are *never* themselves proof of access: the subsequent
 wall-slice and clearance checks must accept a crossing.
 """
 from shapely.geometry import LineString, Point
 from shapely.ops import nearest_points
 lines=[]
 for source,other in ((pa,pb),(pb,pa)):
  near=source.boundary.intersection(other.boundary.buffer(tolerance))
  def collect(g):
   if g.geom_type in ('LineString','LinearRing') and g.length >= .35:
    lines.append(g)
   elif hasattr(g,'geoms'):
    for sub in g.geoms:collect(sub)
  collect(near)
 candidates=[]
 for line in sorted(lines,key=lambda g:-g.length)[:8]:
  # Multiple samples are necessary for large openings separated by partitions.
  count=max(3,min(11,int(line.length/1.0)+1))
  for i in range(1,count):
   q=line.interpolate(i/count,normalized=True)
   a,_=nearest_points(pa.boundary,q)
   b,_=nearest_points(pb.boundary,q)
   candidates.append(Point((a.x+b.x)*.5,(a.y+b.y)*.5))
 if not candidates:
  a,b=nearest_points(pa.boundary,pb.boundary)
  candidates=[Point((a.x+b.x)*.5,(a.y+b.y)*.5)]
 result=[]
 for p in candidates:
  if not any(p.distance(previous)<.20 for previous in result):result.append(p)
 return result


def infer_open_passages(spaces,existing_connections,wall_blockers,wall_evidence_complete):
 """Infer *wall-checked* doorless pedestrian passages between co-planar spaces.

 A near-shared boundary only generates candidates. It never authorizes an edge
 without an interior-to-interior crossing of sufficient obstacle clearance.
 """
 from shapely.geometry import Polygon,Point,LineString
 from shapely.ops import unary_union
 if not wall_evidence_complete or not wall_blockers:
  return [],{'status':'NOT_CHECKED','reason':'Complete wall-slice evidence is required for inferred open passages.'}
 blockers=unary_union(wall_blockers)
 poly={}
 for sp in spaces:
  if sp['type'] in ('restricted','staff','technical','unclassified') or not sp.get('polygon'):continue
  from .geometry_v095 import shape
  g=shape(sp)
  if not g.is_valid:g=g.buffer(0)
  if g.area>.1:poly[sp['id']]=g
 existing={tuple(sorted((e['a'],e['b']))) for e in existing_connections}
 inferred=[];tested=0;tested_crossings=0;rejected_wall=0;unresolved_candidates=[]
 for i,a in enumerate(spaces):
  pa=poly.get(a['id'])
  if pa is None:continue
  for b in spaces[i+1:]:
   pb=poly.get(b['id']);pair=tuple(sorted((a['id'],b['id'])))
   if pb is None:continue
   za=a.get('floor_z_m');zb=b.get('floor_z_m')
   if za is None or zb is None or abs(za-zb)>.35:continue
   if pa.distance(pb)>.45:continue
   tested+=1
   accepted=[]
   pair_tested_crossings=0
   for point in _open_passage_candidates(pa,pb):
    anchors=[]
    for room in (pa,pb):
     inner=room.buffer(-.08)
     if inner.is_empty:break
     closest=None
     for radius in (.25,.45,.7,1.0):
      options=[]
      for step in range(32):
       angle=2*math.pi*step/32
       probe=Point(point.x+radius*math.cos(angle),point.y+radius*math.sin(angle))
       if inner.covers(probe):options.append((probe.distance(room.boundary),probe))
      if options:
       closest=max(options,key=lambda x:x[0])[1];break
     if closest is None:break
     anchors.append(closest)
    if len(anchors)<2:continue
    cross=LineString([anchors[0],anchors[1]])
    if cross.length>2.2 or not pa.buffer(.025).union(pb.buffer(.025)).buffer(.05).covers(cross):continue
    tested_crossings+=1
    pair_tested_crossings+=1
    if blockers is not None and not blockers.is_empty and blockers.buffer(.01).intersects(cross):
     rejected_wall+=1;continue
    if blockers is not None and not blockers.is_empty and blockers.intersects(cross.buffer(.20)):
     rejected_wall+=1;continue
    accepted.append((point,cross))
    if len(accepted)>=8:break
   if not accepted:
    # Explain suspicious near-adjacencies without declaring them passable.
    if len(unresolved_candidates)<200:
     unresolved_candidates.append({'space_a':a['name'],'space_b':b['name'],
       'boundary_distance_m':round(pa.boundary.distance(pb.boundary),3),
       'reason':'WALL_BLOCKED_OR_UNCLEAR_OPENING' if pair_tested_crossings else 'NO_VALID_CROSSING_FOUND',
       'evidence_status':'NOT_CONNECTED'})
    continue
   point,cross=accepted[0]
   xy=[round(point.x,3),round(point.y,3)]
   inferred.append({'id':f'OPEN_{len(inferred)+1:04d}','a':a['id'],'b':b['id'],
      'door_xy':xy,'length_m':round(dt(a['xy'],b['xy']),2),
      'method':'OPEN_PLAN_GEOMETRY_PROXY',
      'association_method':'SAMPLED_BOUNDARY_IFC_WALL_SLICE_CLEARANCE',
      'evidence':[{'status':'GEOMETRY_SUPPORTED_OPENING','sample_xy_m':[round(q.x,3),round(q.y,3)],
          'crossing_xy_m':[[round(v,3) for v in pt] for pt in line.coords],
          'note':'Wall-checked open crossing. Width, permission and service state require review.'} for q,line in accepted]})
 return inferred,{'status':'GEOMETRY_CHECKED','candidate_pairs':tested,
                   'tested_crossings':tested_crossings,'rejected_wall_crossings':rejected_wall,
                   'inferred_open_connections':len(inferred),
                   'near_boundary_pairs_requiring_review':unresolved_candidates}

def from_ifc(path):
 import ifcopenshell,ifcopenshell.geom,ifcopenshell.util.unit,ifcopenshell.util.element
 model=ifcopenshell.open(str(path));scale=ifcopenshell.util.unit.calculate_unit_scale(model)
 config=ifcopenshell.geom.settings();config.set(config.USE_WORLD_COORDS,True)
 spaces=[];geometry_fail=[]
 for i,sp in enumerate(model.by_type('IfcSpace')):
  name=sp.Name or sp.LongName or f'Space {i+1}';long_name=sp.LongName or '';guid=sp.GlobalId;sid='S_'+guid
  bbox=None;polygon=None;floor_z=None;footprint_parts=[];footprint_area=None
  try:
   sh=ifcopenshell.geom.create_shape(config,sp);v=list(sh.geometry.verts)
   if v:
    floor_z=round(float(min(v[2::3])),3)
    bbox=[min(v[0::3]),min(v[1::3]),max(v[0::3]),max(v[1::3])]
    try:
     from .geometry_v095 import mesh_footprint,encode
     merged=mesh_footprint(v,list(sh.geometry.faces))
     footprint_parts=encode(merged)
     if footprint_parts:
      polygon=max(footprint_parts,key=lambda p:__import__('shapely').geometry.Polygon(p['outer']).area)['outer']
      footprint_area=merged.area
    except Exception:pass
  except Exception as ex:geometry_fail.append({'guid':guid,'reason':str(ex)[:160]})
  area,area_type,level=extract_space_properties(sp,polygon,scale)
  if footprint_area is not None and (area is None or not str(area_type).startswith('EXPORTED')):area=footprint_area;area_type='IFC_MESH_FOOTPRINT_NET'
  if bbox is None: bbox=[i*12.,0.,i*12.+9.,9.]
  bbox=[round(float(v),3) for v in bbox]
  spaces.append({'id':sid,'name':name,'display_name':long_name or name,'ifc_name':name,'ifc_long_name':long_name,'type':classify(long_name or name,name),'function_label':space_function_label(classify(long_name or name,name)),'area_m2':area,'area_type':area_type,'ifc_guid':guid,'bounds':bbox,'xy':center(bbox),'polygon':polygon,'footprint_parts':footprint_parts,'floor_z_m':floor_z,'level':level,'evidence':'IFC_MESH_FOOTPRINT' if polygon else ('IFC_BOUNDING_BOX' if not any(x['guid']==guid for x in geometry_fail) else 'DISPLAY_FALLBACK')})
 if not spaces:raise ValueError('No IfcSpace entities. Model must include space definitions for room-graph extraction.')
 from .equipment_v2 import extract_equipment
 equipment_diagnostics=extract_equipment(model,spaces,config)
 connections=[];undecided=[];connection_lookup={}
 # Prefer explicit physical IFC space boundaries for doors when available.
 boundary_rooms=defaultdict(set)
 for rel in model.by_type('IfcRelSpaceBoundary'):
  elem=getattr(rel,'RelatedBuildingElement',None);sp=getattr(rel,'RelatingSpace',None)
  if elem is not None and sp is not None:boundary_rooms[getattr(elem,'GlobalId','')].add('S_'+sp.GlobalId)
 for door in model.by_type('IfcDoor'):
  try:
   ds=ifcopenshell.geom.create_shape(config,door);v=list(ds.geometry.verts)
   if not v:raise ValueError('No door vertices')
   dp=[(min(v[0::3])+max(v[0::3]))/2,(min(v[1::3])+max(v[1::3]))/2]
   for rel in getattr(door,'FillsVoids',[]) or []:
    opening=getattr(rel,'RelatingOpeningElement',None)
    if opening is None:continue
    try:
     ov=list(ifcopenshell.geom.create_shape(config,opening).geometry.verts)
     if ov:dp=[(min(ov[0::3])+max(ov[0::3]))/2,(min(ov[1::3])+max(ov[1::3]))/2];break
    except Exception:pass
  except Exception as exc:
   undecided.append({'door':door.GlobalId,'reason':'Door shape unavailable: '+str(exc)[:100]});continue
  ranked=rank_spaces_for_door(spaces,dp)
  picked,association_method=choose_door_pair(ranked)
  explicit=set(boundary_rooms.get(door.GlobalId,set()))
  for rel in getattr(door,'FillsVoids',[]) or []:
   opening=getattr(rel,'RelatingOpeningElement',None)
   if opening is not None:explicit.update(boundary_rooms.get(opening.GlobalId,set()))
  matched=[r for r in ranked if r['space']['id'] in explicit and r['match_distance_m']<1.2]
  if len(matched)==2:picked=matched;association_method='IFC_EXPLICIT_SPACE_BOUNDARY'
  if not picked:
   undecided.append({'door':door.GlobalId,'door_xy':[round(x,3) for x in dp],'nearest_spaces':[{'name':x['space']['name'],'bbox_boundary_distance_m':x['bbox_boundary_distance_m'],'polygon_boundary_distance_m':x['polygon_boundary_distance_m']} for x in ranked[:5]],'reason':association_method});continue
  a,b=picked[0]['space'],picked[1]['space']
  if a['id']==b['id']:continue
  key=tuple(sorted([a['id'],b['id']]))
  proxy_length=round(dt(a['xy'],b['xy']),2)
  evidence={'door_guid':door.GlobalId,'door_name':door.Name,'door_xy':[round(x,3) for x in dp],'association_method':association_method,'space_distances':[{'space_id':x['space']['id'],'space_name':x['space']['name'],'bbox_boundary_distance_m':x['bbox_boundary_distance_m'],'polygon_boundary_distance_m':x['polygon_boundary_distance_m']} for x in ranked[:5]]}
  if key in connection_lookup:
   connection_lookup[key]['evidence'].append(evidence);continue
  item={'id':'D_'+door.GlobalId,'a':a['id'],'b':b['id'],'length_m':proxy_length,'method':'ROOM_CENTRE_PROXY','door_guid':door.GlobalId,'door_xy':[round(x,3) for x in dp],'association_method':association_method,'evidence':[evidence]}
  connections.append(item);connection_lookup[key]=item
 # Load triangulated IFC element geometry for both real 3D visualization and
 # physical horizontal wall-solid collision checking.
 from .ifc_geometry import extract_ifc_visual_and_walls
 model3d,wall_blockers=extract_ifc_visual_and_walls(model,config,
     [s['floor_z_m'] for s in spaces if s.get('floor_z_m') is not None])
 wall_complete=(model3d['wall_elements']>0 and model3d['wall_elements']==model3d['wall_slices']
                and not any(x['type'] in ('wall','column') for x in model3d['issues']))
 # Infer only geometrically supported, unobstructed open-plan connections.
 # This can connect waiting rooms, amenities and open circulation where an IFC
 # doorway object is absent; never add edges based on semantics or proximity.
 open_links,open_diagnostics=infer_open_passages(spaces,connections,wall_blockers,wall_complete)
 connections.extend(open_links)
 # Use room-polygon visibility and explicit door-portal nodes for walking routes.
 from .pedestrian import build_routes
 from .benchmark_v2 import reference
 operating=reference()[0]
 stages=project_stages(path,spaces)
 role_policy=apply_project_checkpoint_roles(path,spaces)
 journeys, pedestrian_diagnostics=build_routes(spaces,connections,operating['walking_speed_mps'],
       stages=stages,route_first=False,
       wall_blockers=wall_blockers,strict_walls=True,wall_evidence_complete=wall_complete)
 for j in journeys:
  j['stage_role_policy']=role_policy
  j['ordered_route_available']=bool(j.get('distance_m') is not None and j.get('checkpoint_valid'))
 for s in spaces:
  if s['id'] in pedestrian_diagnostics.get('anchors_xy_m',{}):s['xy']=pedestrian_diagnostics['anchors_xy_m'][s['id']]
 # Build domestic routes independently on the same wall-checked graph.
 domestic_stages=tuple(x for x in stages if x!='passport')
 domestic_spaces=[{**x,'type':'restricted'} if processing_stage(x['type'])=='passport' else x for x in spaces]
 domestic,_=build_routes(domestic_spaces,connections,operating['walking_speed_mps'],stages=domestic_stages,route_first=False,wall_blockers=wall_blockers,strict_walls=True,wall_evidence_complete=wall_complete)
 from .ifc_operational_v090 import enrich
 from .visibility import serialize
 from shapely.ops import unary_union
 pedestrian_blockers_xy_m=serialize(unary_union(wall_blockers)) if wall_blockers else []
 from .geometry_v095 import encode
 pedestrian_blocker_parts=encode(unary_union(wall_blockers)) if wall_blockers else []
 try: operational_geometry=enrich(model,spaces,config,wall_blockers,wall_complete,journeys)
 except Exception as exc: operational_geometry={'status':'PARTIAL','reason':str(exc)}
 # Logical reachability stays separate from geometric walkability: do not
 # label the entire terminal disconnected merely because a wall mesh is missing.
 logical_by_dest={(x.get('origin_id'),x['destination_id']):x for x in shortest_graph_routes(spaces,connections,stages=stages)}
 compliant_by_dest={(x.get('origin_id'),x['destination_id']):x for x in graph_routes(spaces,connections,stages=stages)}
 for j in journeys:
  logical=logical_by_dest.get((j.get('origin_id'),j['destination_id']),{})
  j['topological_path']=logical.get('path',[])
  compliant=compliant_by_dest.get((j.get('origin_id'),j['destination_id']),{})
  j['compliant_topological_path']=compliant.get('path',[]) if compliant.get('status')=='PASS' else []
  j['compliant_topological_status']='ROOM_GRAPH_ONLY' if j['compliant_topological_path'] else 'NOT_FOUND'
  if True:
   j['direct_topological_path']=j['topological_path']
   j['topological_path']=j['compliant_topological_path']
   j['compliant_topological_checkpoint_ids']=compliant.get('checkpoint_ids',[]) if j['compliant_topological_path'] else []
  j['shortest_path_checkpoint_valid']=logical.get('checkpoint_valid',False)
  j['shortest_path_missing_stages']=logical.get('missing_checkpoint_stages',[])
  j['route_first_method']='MINIMUM_TOTAL_ORDERED_WALKING_DISTANCE'
  j['topological_status']=logical.get('status','WARNING')
  j['route_failure_stage']=('ROOM_GRAPH_DISCONNECTED' if not j.get('compliant_topological_path') and logical.get('topological_status')!='PASS' else 'GEOMETRY_OR_DOOR_PORTAL_VALIDATION') if j.get('distance_m') is None else None
  j['route_validation_detail']=('No passenger-space room-graph connection exists between the selected entrance and gate (without requiring checkpoints).' if j['route_failure_stage']=='ROOM_GRAPH_DISCONNECTED' else 'Room graph has a route but one or more door-portal, floor-polygon, or wall-slice checks failed. Inspect diagnostics for the blocking connection.' if j['route_failure_stage'] else 'A geometrically checked route was produced; permissions and door clearance remain provisional.')
  if j.get('distance_m') is None:
   if j.get('failure_detail'):j['route_validation_detail']+=' '+j['failure_detail']
   if role_policy and not j['compliant_topological_path']:
    j['route_validation_detail']='No room-graph route follows the assigned entrance screening → check-in → SEC-04 → passport → gate sequence. Check the connections and checkpoint roles.'
   if j.get('destination_anchor_edges')==0:j['route_validation_detail']+=' Destination gate anchor has no wall-clear pedestrian connection.'
   if j.get('origin_anchor_edges')==0:j['route_validation_detail']+=' Origin entrance anchor has no wall-clear pedestrian connection.'
  fallback=compliant
  if not j.get('checkpoints') and fallback.get('checkpoints'):
   j['checkpoints']=fallback['checkpoints']
   j['checkpoint_ids']=fallback.get('checkpoint_ids',[])
   j['checkpoint_stages']=fallback.get('checkpoint_stages',list(stages))
  j['checkpoint_evidence']='GEOMETRIC_ROUTE' if j.get('distance_m') is not None else ('ROOM_GRAPH_ONLY' if logical.get('topological_status')=='PASS' else 'NOT_VERIFIED')
 # No silent fallback to room-centre measurements if a walkable route fails.
 # Operational queue modelling is kept separate from Phase 1 travel scoring.
 for j in journeys:j['operational_status']='SEPARATE_OPERATIONAL_ASSESSMENT'
 wnodes=[{'node_id':'ANCHOR_'+s['id'],'space_id':s['id'],'xy_m':s['xy'],'kind':'SPACE_ANCHOR'} for s in spaces]
 wedges=[]
 for x in connections:
  for sid in (x['a'],x['b']):
   room=next(s for s in spaces if s['id']==sid)
   node_id='DOOR_'+x['id']+'_'+sid
   wnodes.append({'node_id':node_id,'space_id':sid,'xy_m':x['door_xy'],'kind':'DOOR_SIDE'})
   wedges.append({'source':'ANCHOR_'+sid,'target':node_id,'length_m':round(dt(room['xy'],x['door_xy']),2),'kind':'ROOM_CENTRE_TO_DOOR_PROXY'})
  wedges.append({'source':'DOOR_'+x['id']+'_'+x['a'],'target':'DOOR_'+x['id']+'_'+x['b'],'length_m':0,'kind':'DOOR_CROSSING_PROXY'})
 wp={'nodes':wnodes,'edges':wedges,'evidence_status':'GEOMETRIC_PROXY'}
 topo={'status':'UNAVAILABLE','vertex_count':None,'edge_count':None,'unique_pairs':0}
 try:
  from topologicpy.IFC import IFC
  from topologicpy.TGraph import TGraph
  tg=IFC.AccessGraphByPath(path=str(path),semanticConnections=False,spatialConnections=True,dictionaryMode='Full',silent=True)
  if tg is not None:
   vertices=TGraph.Vertices(tg,asTopologic=False) or []
   eds=TGraph.Edges(tg,asTopologic=False) or []
   gids={v.get('index',i):str((v.get('dictionary') or {}).get('IFC_global_id','')) for i,v in enumerate(vertices)}
   pairs=set()
   for ed in eds:
    a=gids.get(ed.get('src'));b=gids.get(ed.get('dst'))
    if a and b and a!=b:pairs.add(tuple(sorted((a,b))))
   topo={'status':'EXTRACTED','vertex_count':len(vertices),'edge_count':len(eds),'unique_pairs':len(pairs)}
  else:topo['status']='GRAPH_EMPTY'
 except Exception as exc:topo={'status':'BACKEND_UNAVAILABLE_OR_EXTRACTION_ERROR','reason':str(exc)[:200]}
 return {'app_format':'0.9.7','verified_portals':pedestrian_diagnostics.get('verified_portals',[]),'geometry_reachability':pedestrian_diagnostics.get('geometry_reachability',{}),'reachable_floor_parts':pedestrian_diagnostics.get('reachable_floor_parts',{}),'domestic_journeys':domestic,'pedestrian_blockers_xy_m':pedestrian_blockers_xy_m,'pedestrian_blocker_parts':pedestrian_blocker_parts,'operational_geometry':operational_geometry,'candidate_id':slug(Path(path).stem),'name':Path(path).stem,'spaces':spaces,'connections':connections,'journeys':journeys,'checkpoint_stages':list(stages),'waypoints':wp,'model3d':model3d,'source':'IFC','warnings':(['Some space geometries could not be extracted; display fallback positions used.'] if geometry_fail else [])+(['Some door connections require manual review.'] if undecided else [])+['Door-to-space associations use nearest room boundaries and are meant for design-stage graph generation.','Only fully wall-slice validated geometric routes receive numerical walking metrics; door widths, furniture, security and accessibility still require separate verification.'],'diagnostics':{'equipment':equipment_diagnostics,'unresolved_doors':undecided,'space_geometry_failures':geometry_fail,'resolved_connections':len(connections),'open_passages':open_diagnostics,'pedestrian':pedestrian_diagnostics,'wall_geometry':{'wall_elements':model3d['wall_elements'],'wall_slices':model3d['wall_slices'],'complete':wall_complete,'excluded_other_elevation_walls':model3d.get('excluded_other_elevation_walls',0),'wall_opening_cuts_applied':model3d.get('wall_opening_cuts_applied',0),'opening_issues':model3d.get('opening_issues',[])[:20],'issues':model3d['issues'][:30]},'total_doors':len(model.by_type('IfcDoor')),'topologicpy':topo},'ifc_sha256':hashlib.sha256(Path(path).read_bytes()).hexdigest()}


def provisional_performance_scenario(data, journeys):
 """Declared hypothetical design scenario. NOT a published compliance score."""
 import math
 a=jread(ROOT/'config/provisional_performance_scenario.json')
 results=[]
 def put(key,name,measured,target,unit,source,note,available=True):
  if not available or measured is None or target is None or target<=0:
   results.append({'key':key,'name':name,'score':None,'status':'WARNING','measured':measured,'target':target,'unit':unit,'evidence_type':'PROVISIONAL_SCENARIO','source':source,'reason':note})
   return
  ok=measured>=target if key!='journey_efficiency' else measured<=target
  score=round(100 if ok else max(0,min(100,(measured/target if key!='journey_efficiency' else target/measured)*100)),1)
  results.append({'key':key,'name':name,'score':score,'status':'PASS' if ok else 'FAIL','measured':round(measured,2),'target':round(target,2),'unit':unit,'evidence_type':'PROVISIONAL_SCENARIO','source':source,'reason':note})
 # Walking-only performance is independent of operational queue/service estimates.
 limit=jread(ROOT/'config/provisional_phase1_targets.json')['entrance_to_gate_max_walking_min']
 def nonnegative(value):
  return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value) and value>=0
 routes=[]
 for j in journeys:
  reasons=[]
  if j.get('distance_method')!='IFC_WALL_SLICE_POLYGON_PORTAL' or not nonnegative(j.get('distance_m')):reasons.append('GEOMETRY_NOT_VERIFIED')
  if j.get('checkpoint_valid') is not True:reasons.append('CHECKPOINT_SEQUENCE_NOT_VERIFIED')
  if not nonnegative(j.get('time_min')):reasons.append('WALKING_TIME_UNAVAILABLE')
  value=j.get('time_min')
  score=(100 if value<=limit else 100*limit/value) if not reasons else None
  routes.append({'journey_id':j.get('id'),'name':j.get('name',j.get('id','Unnamed journey')),'walking_time_min':value,'score':score,'exclusion_reasons':reasons})
 eligible=[r for r in routes if r['score'] is not None]
 complete=bool(routes) and len(eligible)==len(routes)
 mean=sum(r['score'] for r in eligible)/len(eligible) if eligible else None
 results.append({'key':'journey_efficiency','name':'Passenger Journey Efficiency','score':round(mean,1) if mean is not None else None,
  'status':('PASS' if all(r['score']==100 for r in eligible) else 'FAIL') if complete else 'WARNING',
  'measured':round(sum(r['walking_time_min'] for r in eligible)/len(eligible),2) if eligible else None,
  'worst_walking_time_min':max((r['walking_time_min'] for r in eligible),default=None),
  'target':limit,'unit':'min','evidence_type':'PROVISIONAL_SCENARIO','source':'PHASE1_PROVISIONAL_7MIN',
  'reason':'Equal-route mean of walking-only scores against the declared project target; queueing and service excluded.',
  'eligible_count':len(eligible),'total_count':len(routes),'complete':complete,'routes':routes})
 # Gate holdroom proxies: departure lounge area need not be a dedicated holdroom.
 lounge=next((x for x in data.get('spaces',[]) if x.get('type') in ('lounge','waiting') and isinstance(x.get('area_m2'),(int,float)) and x['area_m2']>0),None)
 occ=a['assumed_holdroom_occupancy_passengers'];f=a['assumed_seated_fraction']
 needed=occ*(f*a['acrp_25_los_bc_seated_m2_per_passenger']+(1-f)*a['acrp_25_los_bc_standing_m2_per_passenger'])
 usable=(lounge['area_m2']*a['assumed_usable_area_fraction_of_exported_area']) if lounge else None
 put('spatial_adequacy','Spatial Adequacy',usable,needed,'m²','ACRP_25_V1 / ILLUSTRATIVE_OCCUPANCY',
     f"Assumed lounge usable area = {a['assumed_usable_area_fraction_of_exported_area']:.0%} of exported area; {occ} hypothetical occupants ({f:.0%} seated). ACRP holdroom B/C allowances are contextual; this is NOT verified net holdroom area.",available=bool(lounge))
 cap=min(a['assumed_checkin_counters']*a['assumed_checkin_passengers_per_counter_hour'],a['assumed_security_lanes']*a['assumed_security_passengers_per_lane_hour'])
 demand=a['typical_busy_passengers_per_hour']
 put('processing_capacity','Processing Capacity',cap,demand,'passengers/h','HYPOTHETICAL_COUNTER_LANE_THROUGHPUT',
     f"Assumes {a['assumed_checkin_counters']} check-in positions × {a['assumed_checkin_passengers_per_counter_hour']} pax/h and {a['assumed_security_lanes']} security lanes × {a['assumed_security_passengers_per_lane_hour']} pax/h; neither equipment counts nor throughput are measured from IFC.")
 # These must never populate the benchmark-certified overall field.
 weighting={'journey_efficiency':.45,'spatial_adequacy':.35,'processing_capacity':.20}
 valid=complete and all(x['score'] is not None for x in results)
 composite=round(sum(x['score']*weighting[x['key']] for x in results),1) if valid else None
 return {'evidence_type':'PROVISIONAL_SCENARIO','scenario_id':a['scenario_id'],'assumptions':a,'categories':results,'composite_score':composite,
         'note':'Illustrative conditional planning scenario only; NOT a published-standard airport score. Update assumed occupancies, counters, lanes and usable-area factors in config/provisional_performance_scenario.json.'}

def evaluate(data,facility=None,targets=None):
 from scripts.evaluate_facilities import evaluate as evaluate_facility
 from scripts.score_candidate import calculate as calculate_score
 spaces=data['spaces'];connections=data['connections'];journeys=data.get('journeys',[])
 # 7-minute design scenario is an adopted provisional project target, not IATA/FAA.
 provisional=jread(ROOT/'config/provisional_phase1_targets.json')
 default_minutes=provisional['entrance_to_gate_max_walking_min']
 targets={j['id']:{'maximum_walking_time_min':default_minutes,'source_id':'PHASE1_PROVISIONAL_7MIN'} for j in journeys} | (targets or {})
 checks=[]
 for j in journeys:
  checks.append({'indicator':'Route · '+j['name'],'result':j['status'],'reason':j['explanation']})
 if not journeys:checks.append({'indicator':'Passenger journey definition','result':'WARNING','reason':'Could not identify entrance and gate; define a passenger scenario.'})
 if journeys:
  checks.append({'indicator':'Passenger route geometry','result':'WARNING','reason':'Polygon/door-portal pedestrian routes are design-stage geometry; door opening width, internal obstacles and permissions remain unverified.' if all(j.get('geometry_status') in ('WALL_SLICE_COLLISION_CHECKED_PORTAL_ASSUMED','ROOM_POLYGON_ONLY') for j in journeys) else 'One or more walkable pedestrian routes could not be verified. No room-centre distance was substituted.'})
  checks.append({'indicator':'Passenger checkpoint access','result':'WARNING','reason':'Door connectivity and route order are evaluated; security access direction, permissions and possible bypass routes are not verified.'})
 for j in journeys:
  if j.get('operational_checkpoints'):
   if j.get('total_journey_time_min') is not None:
    checks.append({'indicator':'Total journey · '+j['name'],'result':'WARNING','reason':f"{j['total_journey_time_min']:.2f} min estimated = {j['time_min']:.2f} min walking + {j['queue_time_min']:.2f} min queuing + {j['processing_time_min']:.2f} min service. Typical Busy scenario; ASSUMED inputs, not standard compliance."})
   else:
    checks.append({'indicator':'Total journey · '+j['name'],'result':'WARNING','reason':'Operational model unavailable or overloaded; confirm the assumed service-position counts, rates and demand.'})
 if data.get('source')=='IFC' and data.get('diagnostics',{}).get('unresolved_doors'):
  checks.append({'indicator':'Door connectivity review','result':'WARNING','reason':f"{len(data['diagnostics']['unresolved_doors'])} door(s) need association review before routing can be treated as complete."})
 for j in journeys:
  if j['distance_m'] is None:continue
  limit=(targets or {}).get(j['id'],{}).get('maximum_distance_m')
  if isinstance(limit,(int,float)) and limit>0:
   checks.append({'indicator':'Walking distance · '+j['name'],'result':'PASS' if j['distance_m']<=limit else 'FAIL','reason':f"{j['distance_m']:.2f} m compared with a project design target of {limit:g} m.",'value':j['distance_m'],'target':limit,'source_type':'PROJECT_TARGET','source_id':(targets or {}).get(j['id'],{}).get('source_id','USER_PROJECT_TARGET')})
 for j in journeys:
  if j.get('time_min') is None:continue
  limit=(targets or {}).get(j['id'],{}).get('maximum_walking_time_min')
  if isinstance(limit,(int,float)) and not isinstance(limit,bool) and limit>0:
   checks.append({'indicator':'Walking time · '+j['name'],'result':'PASS' if j['time_min']<=limit else 'FAIL','reason':f"{j['time_min']:.2f} min walking-time estimate compared with a provisional project target of {limit:g} min at {j.get('walking_speed_mps',1.1)} m/s (not a published airport-wide standard).",'value':j['time_min'],'target':limit,'source_type':'PROJECT_TARGET','source_id':(targets or {}).get(j['id'],{}).get('source_id','USER_PROJECT_TARGET')})
 # A mandatory-route check is distinct from the physical graph's reachability coverage.
 if journeys:
  ids={sp['id']:sp for sp in spaces}
  public={sid for sid,sp in ids.items() if sp['type']!='restricted'}
  adjacency={sid:set() for sid in public}
  for edge in connections:
   if edge['a'] in public and edge['b'] in public:
    adjacency[edge['a']].add(edge['b']);adjacency[edge['b']].add(edge['a'])
  origins=[sp['id'] for sp in spaces if sp['type']=='entrance']
  if origins:
   reached=set(origins);stack=list(origins)
   while stack:
    for nid in adjacency.get(stack.pop(),[]):
     if nid not in reached:reached.add(nid);stack.append(nid)
   destinations=[sp['id'] for sp in spaces if sp['type']=='gate']
   for destination in destinations:
    checks.append({'indicator':'Gate reachability · '+ids[destination]['name'],
     'result':'PASS' if destination in reached else 'FAIL',
     'reason':'Physically connected to at least one entrance in the passenger-space room graph (direction and actual permissions unverified).' if destination in reached else 'No passenger-accessible room path to this gate was found.'})
   checks.append({'indicator':'Passenger-space reachability coverage','result':'PASS' if reached==public else 'WARNING',
                  'reason':f'{len(reached)} of {len(public)} nonrestricted spaces are reachable from one or more entrances. Physical adjacency only; restricted spaces are excluded from the traversal.'})
 facility=facility or {};assessments=[]
 # Shared facility evaluator uses the original candidate shapes and source-bounded benchmark rules.
 try:
  orig={'candidate_id':data['candidate_id'],'spaces':[{'space_id':s['id'],'original_name':s['name'],'gross_area_m2':s['area_m2']} for s in spaces]}
  raw=evaluate_facility(orig,facility,jread(ROOT/'knowledge_base/numerical_benchmark_register_v1.json'))
  assessments=raw.get('assessments',[])
 except Exception as e:checks.append({'indicator':'Facility input validation','result':'WARNING','reason':str(e)})
 for x in assessments:checks.append({'indicator':x.get('metric',x.get('facility_id','Facility')),'result':x.get('result','WARNING'),'reason':x.get('explanation','Facility benchmark comparison.'),'value':x.get('measured_value'),'target':x.get('threshold')})
 summary={x:sum(c['result']==x for c in checks) for x in ['PASS','FAIL','WARNING']}
 preliminary=[]
 for j in journeys:
  t=targets.get(j['id'],{})
  limit=t.get('maximum_walking_time_min');val=j.get('time_min')
  if isinstance(val,(int,float)) and isinstance(limit,(int,float)) and limit>0:
   preliminary.append({'journey_id':j['id'],'name':j['name'],'value':val,'limit':limit,
    'status':'PASS' if val<=limit else 'FAIL','difference':round(limit-val,2),
    'source_type':'PROVISIONAL_PROJECT_TARGET','source_id':t.get('source_id'),
    'provisional_score':100 if val<=limit else round(100*limit/val,1)})
 # For imported existing candidate, use pre-existing complete scoring reports only if supplied and candidate IDs match.
 categories=[{'key':'journey_efficiency','name':'Passenger Journey Efficiency','score':None},{'key':'spatial_adequacy','name':'Spatial Adequacy','score':None},{'key':'processing_capacity','name':'Processing Capacity','score':None}]
 coverage=0;overall=None
 # Reuse the preserved Phase 1 scoring policy when compatible project targets and facility inputs exist.
 try:
  checks_compat=[{'indicator_id':'ROUTE_REACHABILITY_'+j['id'],'result':j['status']} for j in journeys]
  jr=[];target_checks=[]
  for j in journeys:
   jid={'checked_in':'non_checkin','with_checkin':'checkin_required'}.get(j['id'],j['id'])
   jr.append({'journey_id':jid,'distance_m':j.get('distance_m'),'walking_time_min':j.get('time_min')})
   t=(targets or {}).get(j['id'],{})
   for metric,param,unit in [('distance_m','maximum_distance_m','m'),('walking_time_min','maximum_walking_time_min','min')]:
    value=j.get('distance_m' if metric=='distance_m' else 'time_min');limit=t.get(param)
    if value is not None and isinstance(limit,(int,float)) and not isinstance(limit,bool) and limit>0:
     target_checks.append({'indicator_id':'PROJECT_'+jid+'_'+metric,'journey_id':jid,'metric':metric,'result':'PASS' if value<=limit else 'FAIL','measured_value':value,'threshold':limit,'operator':'<=','unit':unit,'source_type':'PROJECT_TARGET','source_id':t.get('source_id','USER_PROJECT_TARGET')})
  compat={'candidate_id':data['candidate_id'],'evaluation_scope':'PHASE1_CONCEPTUAL_DESIGN','functional_checks':checks_compat,'journey_results':jr,'project_target_checks':target_checks,'numeric_benchmark_matches':[]}
  scored=calculate_score(compat,jread(ROOT/'knowledge_base/scoring_methodology_v1.json'),{'assessments':assessments})
  overall=scored['overall_score'];coverage=scored['numeric_coverage_fraction']
  for cat in categories:
   x=scored['categories'].get(cat['key'],{});cat['score']=x.get('score');cat['coverage']=x.get('coverage_fraction');cat['result']=x.get('result')
 except Exception as exc:
  checks.append({'indicator':'Scoring configuration','result':'WARNING','reason':str(exc)})
  summary={x:sum(c['result']==x for c in checks) for x in ['PASS','FAIL','WARNING']}
 from .flow_analysis import calculate as calculate_flow
 flow=calculate_flow(data,jread(ROOT/'config/passenger_flow_scenario.json'))
 from .benchmark_v2 import evaluate as evaluate_v2
 perf=evaluate_v2(data,journeys)
 return {'summary':summary,'checks':checks,'flow_analysis':flow,'preliminary_comparisons':preliminary,'provisional_performance':perf,'categories':perf['categories'],'overall_score':perf['composite_score'],'coverage':sum(w for w,c in zip((.45,.35,.2),perf['categories']) if c['complete']),'journeys':journeys,'note':perf['note'],'benchmarks':jread(ROOT/'knowledge_base/numerical_benchmark_register_v2.json')['benchmarks']}
