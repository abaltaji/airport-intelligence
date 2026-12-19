"""v0.9.4 scenario input and route preparation; event-based operations in scenario_v094.
Geometry/permissions remain independently evidenced; incomplete routes are never zero.
"""
from collections import defaultdict, deque
from copy import deepcopy
from math import erf, sqrt, ceil, isfinite
from .benchmark_v2 import kind
from .engine import processing_stage
from .queue_v094 import DURATIONS, THROUGHPUT, role
from .scenario_v094 import evaluate_prepared

TARGET=45.; STEP=5; N=288; RATES={'checkin':525.,'security':120.,'passport':180.}
AREA={'hall':2.,'checkin':1.3,'security':1.,'passport':1.,'holdroom':1.35}
PROFILE=[.15,.10,.07,.05,.12,.40,.80,.95,1,.85,.75,.65,.60,.70,.78,.85,.95,.90,.75,.60,.45,.35,.25,.18]
SOURCES=[
 ('IATA Global Passenger Survey 2025, p. 13','45 minutes: desired gate arrival time for checked-baggage passengers; adopted target, not regulation','https://www.iata.org/contentassets/06c4cf2ba09649008de86be7898af8fa/presentations-2025/global-passenger-survey-gps---results_nick-careen.pdf'),
 ('Di Mascio, Moretti & Piacitelli (2020), Table 3','Optimum LoS area minima and queue ranges; service rates are adopted case-study assumptions','https://doi.org/10.3390/su12218784'),
 ('ACRP Report 25, Volume 2','Aggregate terminal facility sizing and queue calculations','https://crp.trb.org/acrpwebresource2/acrp-report-25-airport-passenger-terminal-planning-and-design-volume-2-spreadsheet-models-and-users-guide/'),
 ('ACRP Report 82','Design-day/peak-period profile method; does not establish our provisional hourly factors','https://crp.trb.org/acrpwebresource2/acrp-report-82-preparing-peak-period-and-operational-profiles-guidebook/'),
 ('Zhu et al. (2020), airport check-in hall speed-density study','Linear speed-density relation; project adaptation to 1.1 m/s','https://journal.ecjtu.edu.cn/hdjtdxen/article/abstract/20200211'),
 ('Stolletz (2011)','Time-dependent airport queues and staffing','https://doi.org/10.1016/j.rtbm.2011.06.012'),
 ('Janssen et al. (2020)','Screening throughput and passenger duration','https://doi.org/10.3390/aerospace7060069'),
 ('Freeman (1978–79)','Degree, closeness, betweenness','https://doi.org/10.1016/0378-8733(78)90021-7'),
 ('Turner et al. (2001)','Visibility graphs and isovists','https://doi.org/10.1068/b2684'),
 ('ACRP Report 67','Passenger conveyance systems; fixed speeds are study assumptions','https://www.nationalacademies.org/publications/22775'),
 ('Optimization of resource demand for passenger services at airports (2020)','Stuttgart entrance arrival distribution, mean 89 min and SD 26 min; adopted case-study assumption','https://doi.org/10.1186/s12544-020-00446-2')]

def finite(v):return isinstance(v,(int,float)) and not isinstance(v,bool) and isfinite(v)
def positive(v,lo=0,hi=1e7):
 if not finite(v) or not lo<=v<=hi:raise ValueError(f'Value must be between {lo} and {hi}')
 return float(v)
def equal(ids):return {i:1/len(ids) for i in ids} if ids else {}
def shares(values,ids):
 if not isinstance(values,dict):raise ValueError('Invalid allocation')
 a={i:positive(values.get(i,0),0,10000) for i in ids}; total=sum(a.values())
 if not total and ids:raise ValueError('Allocation must have a positive total')
 return {i:v/total for i,v in a.items()} if total else {}
def defaults(c):
 return {'terminal':'International','peak':600,'entrance_mode':'equal','gate_mode':'equal','entrances':{},'gates':{},'gate_types':{},'flights':[],'equipment':{s['id']:s['equipment_quantity'] for s in c['spaces'] if kind(s) in RATES and finite(s.get('equipment_quantity'))},'travelators':[]}
def normalize(c,p):
 d=defaults(c);p={**d,**(p or {})};ids={s['id']:s for s in c['spaces']}; es=[i for i,s in ids.items() if kind(s)=='entrance'];gs=[i for i,s in ids.items() if kind(s)=='gate']
 if p['terminal'] not in ('International','Domestic','Mixed'):raise ValueError('Invalid terminal type')
 if p['entrance_mode'] not in ('equal','custom') or p['gate_mode'] not in ('equal','custom','flight'):raise ValueError('Invalid demand distribution mode')
 p['peak']=positive(p['peak'],0,100000)
 p['entrances']=shares(p['entrances'],es) if p['entrance_mode']=='custom' else equal(es)
 p['gates']=shares(p['gates'],gs) if p['gate_mode']=='custom' else equal(gs)
 p['gate_types']={i:v for i,v in p['gate_types'].items() if i in gs and v in ('Domestic','International')}
 eq={}
 for i,v in p['equipment'].items():
  if i not in ids or kind(ids[i]) not in RATES:continue
  if v is None:continue
  v=positive(v,0,10000)
  if int(v)!=v:raise ValueError('Equipment quantity must be an integer')
  eq[i]=int(v)
 p['equipment']=eq
 if len(p['flights'])>2000 or len(p['travelators'])>100:raise ValueError('Scenario exceeds design-stage input limits')
 flights=[]
 for f in p['flights']:
  if f.get('gate') not in gs:raise ValueError('Flight gate not identified')
  try:h,m=map(int,f['time'].split(':'));assert 0<=h<24 and 0<=m<60
  except Exception:raise ValueError('Use HH:MM departure time')
  pax=f.get('pax');pax=positive(pax,0,10000) if pax is not None else positive(f['capacity'],0,10000)*positive(f['load_factor'],0,1)
  typ=f.get('type',p['gate_types'].get(f['gate'],p['terminal']))
  if p['terminal']=='Mixed' and typ not in ('Domestic','International'):typ='Unclassified'
  flights.append({'gate':f['gate'],'time':f'{h:02}:{m:02}','pax':pax,'type':typ,'flight':str(f.get('flight',''))[:50]})
 p['flights']=flights
 p['travelators']=[{'xy':[positive(t['xy'][0],-1e7,1e7),positive(t['xy'][1],-1e7,1e7)],'length':positive(t['length'],.1,1000),**({'route_id':str(t['route_id'])} if t.get('route_id') else {})} for t in p['travelators']]
 return p

def demand_profiles(p):
 """Expected passengers per five-minute bin by (gate, terminal type). Cyclic design day."""
 result=defaultdict(lambda:[0.]*N)
 if p['gate_mode']=='flight':
  cdf=lambda x:(1+erf((x-89)/(26*sqrt(2))))/2
  for f in p['flights']:
   h,m=map(int,f['time'].split(':'));depart=h*60+m
   # Truncated normal: no arrivals after departure. Include previous calendar day.
   weights=[]
   for i in range(N):
    w=0.
    for shift in (-1440,0,1440):
     a=depart-(i+1)*STEP+shift;b=depart-i*STEP+shift
     if b>0:w+=max(0,cdf(b)-cdf(max(0,a)))
    weights.append(w)
   total=sum(weights)
   typ=f['type'] if p['terminal']=='Mixed' else p['terminal']
   for i,w in enumerate(weights):result[f['gate'],typ][i]+=f['pax']*w/total
 else:
  for g,w in p['gates'].items():
   typ=p['gate_types'].get(g,'Unclassified') if p['terminal']=='Mixed' else p['terminal']
   result[g,typ]=[p['peak']*w*PROFILE[i//12]/12 for i in range(N)]
 return result

def verified(j):return j.get('checkpoint_valid') is True and j.get('distance_method')=='IFC_WALL_SLICE_POLYGON_PORTAL' and finite(j.get('distance_m')) and bool(j.get('path'))
def route_variants(c,p):
 base=c.get('journeys',[]); domestic=c.get('domestic_journeys',[])
 es=[s for s in c['spaces'] if kind(s)=='entrance'];gs=[s for s in c['spaces'] if kind(s)=='gate']
 bytype={'International':{(j.get('origin_id'),j.get('destination_id')):j for j in base},'Domestic':{(j.get('origin_id'),j.get('destination_id')):j for j in domestic or base if 'passport' not in j.get('checkpoint_stages',[])}}
 pairs=set(demand_profiles(p))
 if p['terminal']=='Mixed':pairs|={(g['id'],p['gate_types'].get(g['id'],'Unclassified')) for g in gs if not any(x[0]==g['id'] for x in pairs)}
 else:pairs|={(g['id'],p['terminal']) for g in gs}
 out=[]
 for g,typ in sorted(pairs):
  for e in es:
   j=deepcopy(bytype.get(typ,{}).get((e['id'],g),{}));dest=next(x for x in gs if x['id']==g)
   j.update(id=e['id']+'__'+g+'__'+typ,origin_id=e['id'],destination_id=g,terminal=typ,name=e['name']+' → '+dest['name'])
   if not j.get('checkpoint_stages') and typ in ('Domestic','International'):
    stages=c.get('checkpoint_stages') or ['checkin','security','passport'];j['checkpoint_stages']=[x for x in stages if typ!='Domestic' or x!='passport']
   if not verified(j):j['explanation']=j.get('explanation') or ('Classify this gate or flight as domestic or international.' if typ=='Unclassified' else 'No verified '+typ.lower()+' route. Reimport older IFC models to generate both route variants; a domestic route cannot bypass a mandatory controlled area.')
   # A full-service international scenario needs check-in, screening and passport.
   if typ=='International' and not {'checkin','security','passport'}.issubset(j.get('checkpoint_stages',[])):j['checkpoint_valid']=False
   out.append(j)
 return out

def infer_travelators(c,routes,pins):
 """Choose one fixed physical orientation per pin, using selected route when supplied."""
 from shapely.geometry import Point,LineString,Polygon
 from shapely.ops import unary_union
 import math
 from .geometry_v095 import shape,decode_parts
 corridors=[shape(s) for s in c['spaces'] if kind(s) in ('circulation','presecurity','postsecurity','hall','pier') and s.get('polygon')]
 domain=unary_union(corridors)
 # Floor-level collision polygons saved by the new IFC importer.
 obstacles=decode_parts(c.get('pedestrian_blocker_parts',c.get('pedestrian_blockers_xy_m',[])))
 if obstacles:domain=domain.difference(unary_union(obstacles))
 segments=[]
 for r in routes:
  if not verified(r):continue
  pts=r.get('route_polyline_xy_m') or []
  segments.extend((r['id'],LineString([a,b])) for a,b in zip(pts,pts[1:]) if a!=b)
 output=[]
 for t in pins:
  pt=Point(t['xy']);row={**t,'status':'UNAVAILABLE','reason':'Center or belt is outside verified circulation geometry'}
  near=[(seg.distance(pt),seg) for rid,seg in segments if seg.distance(pt)<=1 and (not t.get('route_id') or rid==t['route_id'])]
  if not near:row['reason']='No verified passenger route within 1 m of center';output.append(row);continue
  near.sort(key=lambda v:v[0]);d,seg=near[0];a,b=seg.coords;ux,uy=(b[0]-a[0])/seg.length,(b[1]-a[1])/seg.length
  if any((other.coords[-1][0]-other.coords[0][0])*ux/other.length+(other.coords[-1][1]-other.coords[0][1])*uy/other.length<.95 for dd,other in near if dd<=d+.25):
   row['reason']='Ambiguous orientation or opposing routes; no assistance credited';output.append(row);continue
  x,y=seg.interpolate(seg.project(pt)).coords[0];half=t['length']/2;belt=LineString([(x-ux*half,y-uy*half),(x+ux*half,y+uy*half)])
  if not domain.buffer(.02).covers(belt):
   row['reason']='Requested belt length does not fit the clear circulation; shorten or move it';output.append(row);continue
  row.update(status='PROVISIONAL',reason='Inferred from aligned verified departure routes; design assumption',endpoints=list(belt.coords),direction=[ux,uy],snapped_xy=[x,y]);output.append(row)
 return output

def mobility(c,r,placements,clip=None):
 from shapely.geometry import LineString
 from shapely.ops import unary_union
 pts=r.get('route_polyline_xy_m') or [];segments=[LineString([a,b]) for a,b in zip(pts,pts[1:]) if a!=b];credited=[];used=[]
 for t in placements:
  if t['status']!='PROVISIONAL':continue
  ux,uy=t['direction'];zone=LineString(t['endpoints']).buffer(.7,cap_style=2);parts=[]
  for seg in segments:
   a,b=seg.coords;vx,vy=b[0]-a[0],b[1]-a[1]
   if (vx*ux+vy*uy)/seg.length>.95:parts.append(seg.intersection(zone))
  if clip is not None:parts=[part.intersection(clip) for part in parts]
  if parts and unary_union(parts).length>0:credited.extend(parts);used.append(t)
 assisted=min(r['distance_m'],unary_union(credited).length if credited else 0.)
 return assisted,used

def corridor_width(s):
 if finite(s.get('clear_width_m')) and s['clear_width_m']>0:return s['clear_width_m'],s.get('width_source','IFC clear-width property / measured section')
 # A rectangle's minor dimension is not proof of unobstructed clear width.
 return 2.,'2 m reference fallback; clear width unverified'
def usable_area(s):
 if finite(s.get('net_usable_area_m2')):return s['net_usable_area_m2'],s.get('area_source','Declared usable area')
 a=s.get('area_m2');return (a*.75,'75% fallback; occupancy obstructions not verified') if finite(a) else (None,'Unavailable')
def avg(a):return sum(a)/len(a) if a else None

def evaluate(c,parameters=None):
 p=normalize(c,parameters);profiles=demand_profiles(p);rs=route_variants(c,p);byid={s['id']:s for s in c['spaces']};ready=[];all_demand=[sum(v[t] for v in profiles.values()) for t in range(N)];missing=[0.]*N
 placements=infer_travelators(c,rs,p['travelators']) if p['travelators'] else []
 if not p['entrances']:missing=list(all_demand)
 if not profiles and p['gate_mode']!='flight':all_demand=[p['peak']*PROFILE[i//12]/12 for i in range(N)];missing=list(all_demand)
 for r in rs:
  cp=r.get('checkpoint_ids',[]);stages=[kind(byid[i]) for i in cp if i in byid];required={'checkin','security'}|({'passport'} if r['terminal']=='International' else set())
  r['valid']=verified(r) and r['terminal'] in ('Domestic','International') and len(cp)==len(stages) and required.issubset(stages) and stages==r.get('checkpoint_stages') and all(k in RATES for k in stages) and (r['terminal']!='Domestic' or 'passport' not in stages) and all(i in byid and byid[i].get('type') not in ('restricted','unclassified','staff','technical') for i in r.get('path',[]))
  if r['valid'] and (r['path'][0]!=r['origin_id'] or r['path'][-1]!=r['destination_id']):r['valid']=False
  if r['valid']:
   cursor=0
   for sid in cp:
    try:cursor=r['path'].index(sid,cursor)+1
    except ValueError:r['valid']=False;break
  r['demand']=[x*p['entrances'].get(r['origin_id'],0) for x in profiles.get((r['destination_id'],r['terminal']),[0.]*N)]
  if not r['valid']:
   r['distance_m']=None;r['route_polyline_xy_m']=[]
   for t,x in enumerate(r['demand']):missing[t]+=x
   continue
  r['assisted_m'],r['placements']=mobility(c,r,placements);r['movement_min']=(r['distance_m']-r['assisted_m'])/66+r['assisted_m']/96
  r['corridors']=list(dict.fromkeys(i for i in r['path'] if i in byid and kind(byid[i]) in ('circulation','presecurity','postsecurity','pier','hall')))
  r['checkpoints']=list(r['checkpoint_ids']);r['corridor_legs']=[];start=0
  for stop in [*r['checkpoints'],r['destination_id']]:
   end=r['path'].index(stop,start);r['corridor_legs'].append([i for i in dict.fromkeys(r['path'][start:end]) if i in r['corridors']]);start=end
  r['processing_min']=sum(DURATIONS[role(byid[i])] for i in r['checkpoints'])
  # Per-leg travel time; fallback distributes verified total across legs only if details missing.
  legs=r.get('route_leg_details',[]);n=len(r['checkpoints'])+1
  lengths=[l['length_m'] for l in legs] if len(legs)==n else [r['distance_m']/n]*n
  scale=sum(lengths) or 1.;r['leg_min']=[r['movement_min']*x/scale for x in lengths];r['leg_timing_source']='Measured route-leg lengths; assisted movement distributed proportionally' if len(legs)==n else 'Equal-leg timing fallback; checkpoint times approximate'
  # Intersect actual route polylines with corridor polygons; do not use whole-room length.
  from shapely.geometry import LineString,Polygon
  whole=r.get('route_polyline_xy_m') or [];r['corridor_lengths']=[];r['corridor_length_sources']={};r['local_assistance']=[]
  for k,group in enumerate(r['corridor_legs']):
   pts=legs[k].get('polyline_xy_m',[]) if len(legs)==n else whole
   line=LineString(pts) if len(pts)>=2 else None;available=r['distance_m']*lengths[k]/scale;parts={};remaining=line;local={};leg_assisted=0.
   if len(legs)==n:
    leg_assisted=min(available,mobility(c,{'route_polyline_xy_m':pts,'distance_m':available},placements)[0])
   for sid in group:
    poly=byid[sid].get('polygon');source='Route polyline / IFC space intersection'
    if len(legs)!=n:source+='; leg allocation approximate'
    if remaining is not None and poly and len(poly)>=3:
     from .geometry_v095 import shape
     geom=shape(byid[sid]);piece=remaining.intersection(geom);val=piece.length;remaining=remaining.difference(geom)
     if len(legs)==n:local[sid]=mobility(c,{'route_polyline_xy_m':pts,'distance_m':available},placements,clip=piece)[0]
    else:val=available/max(1,len(group));source='Proportional leg-length fallback; corridor intersection unavailable'
    parts[sid]=val;r['corridor_length_sources'][sid]=source
   factor=min(1.,available/sum(parts.values())) if sum(parts.values()) else 1.
   r['corridor_lengths'].append({i:v*factor for i,v in parts.items()})
   if len(legs)==n:
    local={i:min(parts[i]*factor,v*factor) for i,v in local.items()};r['local_assistance'].append((available,leg_assisted,local))
  if len(legs)==n:
   r['assisted_m']=sum(a for _,a,_ in r['local_assistance']);r['leg_min']=[(l-a)/66+a/96 for l,a,_ in r['local_assistance']];r['movement_min']=sum(r['leg_min']);r['leg_timing_source']='Measured leg lengths and directional travelator overlap'
  ready.append(r)
 return evaluate_prepared(c,p,rs,ready,byid,placements,all_demand,missing,usable_area,corridor_width,AREA)
