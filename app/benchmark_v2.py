"""Independent reference design scenario and evidence-aware Phase 1 scoring."""
import json, math
from collections import Counter, defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(p):return json.loads((ROOT/p).read_text(encoding='utf-8'))
def number(x):return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) and x>=0

def reference():
 s=load('config/reference_passenger_scenario_v1.json'); r=load('knowledge_base/numerical_benchmark_register_v2.json'); b={x['benchmark_id']:x['value'] for x in r['benchmarks']}
 return s,r,b

def kind(x):
 t=x.get('type'); name=' '.join(str(x.get(k,'') or '').lower() for k in ('name','display_name','ifc_long_name'))
 if t=='hall' and ('concourse' in name or 'arrival' in name):return 'circulation'
 if t in ('lounge','waiting') and any(w in name for w in ('vip','business lounge','staff','arrival')):return 'amenity'
 return {'security_screening':'security','waiting':'holdroom','lounge':'holdroom'}.get(t,t)

def route_key(j):return (j.get('origin_id'),j.get('destination_id'),j.get('scenario_id')) if j.get('origin_id') and j.get('destination_id') else (j.get('id'),)

def journey_category(data,journeys,limit):
 routes=[]; seen=set()
 for j in journeys:
  key=route_key(j)
  if key in seen:continue
  seen.add(key); reasons=[]
  if j.get('distance_method')!='IFC_WALL_SLICE_POLYGON_PORTAL' or not number(j.get('distance_m')):reasons.append('GEOMETRY_NOT_VERIFIED')
  if j.get('checkpoint_valid') is not True:reasons.append('CHECKPOINT_SEQUENCE_NOT_VERIFIED')
  if not number(j.get('time_min')):reasons.append('WALKING_TIME_UNAVAILABLE')
  v=j.get('time_min'); score=(100 if v<=limit else 100*limit/v) if not reasons else None
  routes.append({'journey_id':j.get('id'),'name':j.get('name',j.get('id','Route')),'walking_time_min':v,'score':score,'exclusion_reasons':reasons})
 # Expected route matrix independent of extracted journey records.
 origins=[x for x in data.get('spaces',[]) if kind(x)=='entrance'];gates=[x for x in data.get('spaces',[]) if kind(x)=='gate']
 pairs={(j.get('origin_id'),j.get('destination_id')) for j in journeys}
 if origins and gates and all(j.get('origin_id') for j in journeys):
  for o in origins:
   for g in gates:
    if (o['id'],g['id']) not in pairs:routes.append({'journey_id':o['id']+'__'+g['id'],'name':o['name']+' → '+g['name'],'walking_time_min':None,'score':None,'exclusion_reasons':['ROUTE_NOT_GENERATED']})
 eligible=[x for x in routes if x['score'] is not None];complete=bool(routes) and len(eligible)==len(routes)
 return {'key':'journey_efficiency','name':'Journey Efficiency','score':round(sum(x['score'] for x in eligible)/len(eligible),2) if eligible else None,'complete':complete,'eligible_count':len(eligible),'total_count':len(routes),'status':('PASS' if all(x['score']==100 for x in eligible) else 'FAIL') if complete else 'WARNING','target':limit,'unit':'min','routes':routes,'source':'E2G_TIME','worst_walking_time_min':max((x['walking_time_min'] for x in eligible),default=None),'reason':'Equal weight per entrance-to-gate route, under the active project checkpoint policy. Physical travel only.'}

def allocate(data,journeys,groups,scenario,journey):
 """Use node-specific assignments first; route shares for repeated checkpoints.
 No arbitrary equal division of independent holdrooms or screening stages.
 """
 spaces=data.get('spaces',[]); demand=scenario['demand_pax_h']; stages=data.get('checkpoint_stages',[]); byid={x['id']:x for x in spaces}; alloc={}; sources={}; gates=[x for x in spaces if kind(x)=='gate']; origins=[x for x in spaces if kind(x)=='entrance']; n=len(gates)*len(origins)
 connections=defaultdict(set)
 for e in data.get('connections',[]):
  connections[e['a']].add(e['b']);connections[e['b']].add(e['a'])
 for g in gates:alloc[g['id']]=demand/len(gates);sources[g['id']]='Equal gate demand distribution'
 for k,(_,_,share,_) in groups.items():
  matches=[x for x in spaces if kind(x)==k]; total=demand*share; passes=max(1,stages.count(k))
  if not matches:continue
  overrides={x['id']:x.get('assigned_demand_pax_h') for x in matches if number(x.get('assigned_demand_pax_h'))}
  if len(overrides)==len(matches) and math.isclose(sum(overrides.values()),total*passes,rel_tol=1e-6,abs_tol=.01):
   for sid,q in overrides.items():alloc[sid]=q;sources[sid]='Project-defined node demand'
   continue
  if k=='holdroom' and gates:
   # A single shared holdroom is the standard shared-catchment scenario.
   if len(matches)==1:alloc[matches[0]['id']]=demand;sources[matches[0]['id']]='Shared holdroom reference scenario';continue
   assignments=Counter(); ambiguous=False; mids={x['id'] for x in matches}
   observed=defaultdict(set)
   for j in journeys:
    if j.get('checkpoint_valid') is not True or j.get('distance_method')!='IFC_WALL_SLICE_POLYGON_PORTAL' or not number(j.get('distance_m')):continue
    passed=[sid for sid in j.get('path',[]) if sid in mids]
    if passed:observed[j.get('destination_id')].add(passed[-1])
   for g in gates:
    linked=connections[g['id']]&mids
    explicit=g.get('holdroom_id')
    if explicit in mids:linked={explicit}
    elif len(linked)!=1 and len(observed[g['id']])==1:linked=observed[g['id']]
    if len(linked)!=1:ambiguous=True;continue
    assignments[next(iter(linked))]+=demand/len(gates)
   for x in matches:
    if ambiguous and not assignments[x['id']]:continue
    alloc[x['id']]=assignments[x['id']];sources[x['id']]='Equal gate demand; associated holdroom by connection or consistent route' if not ambiguous else 'Known gate associations (partial matrix)'
   continue
  if len(matches)==1 and passes==1:
   alloc[matches[0]['id']]=total;sources[matches[0]['id']]='Standard facility demand';continue
  if k=='hall' and n and len(matches)>1:
   seen=set();counts=Counter();mids={x['id'] for x in matches}
   for j in journeys:
    key=(j.get('origin_id'),j.get('destination_id'))
    if key in seen or j.get('checkpoint_valid') is not True or j.get('distance_method')!='IFC_WALL_SLICE_POLYGON_PORTAL' or not number(j.get('distance_m')):continue
    visits=set(j.get('path',[])) & mids
    if not visits:continue
    seen.add(key);counts.update(visits)
   if seen:
    for x in matches:
     if not counts[x['id']] and len(seen)!=n:continue
     alloc[x['id']]=total*counts[x['id']]/n;sources[x['id']]='Hall visitation under reference routes' if len(seen)==n else 'Hall visitation (partial matrix)'
   continue
  # Active ordered routes establish reference assignments.
  if k in stages and n:
   rows=[j for j in journeys if j.get('checkpoint_valid') is True and j.get('distance_method')=='IFC_WALL_SLICE_POLYGON_PORTAL' and number(j.get('distance_m'))]
   seen=set();counts=Counter();complete=True
   for j in rows:
    key=(j.get('origin_id'),j.get('destination_id'))
    if key in seen:continue
    nodes=[sid for sid in j.get('checkpoint_ids',[]) if sid in byid and kind(byid[sid])==k]
    if len(nodes)!=passes or len(set(nodes))!=passes:continue
    seen.add(key);counts.update(nodes)
   if complete and seen:
    for x in matches:
     if not counts[x['id']] and len(seen)!=n:continue
     alloc[x['id']]=total*counts[x['id']]/n;sources[x['id']]='Equal origin/gate reference route assignment' if len(seen)==n else 'Assigned demand from measured routes only (partial matrix)'
 return alloc,sources

def evaluate(data,journeys,legacy_journey=None):
 s,r,b=reference(); demand=s['demand_pax_h'];spaces=data.get('spaces',[]); shares=s['passenger_shares']; dwell=s['dwell_minutes']
 groups={'checkin':('CHECKIN_QUEUE','CHECKIN',shares['checkin'],dwell['checkin']),'security':('SECURITY_QUEUE','SECURITY',1,dwell['security']),'passport':('DEPARTURE_PASSPORT_QUEUE','DEPARTURE_PASSPORT',s.get('international_share',1),dwell['passport']),'hall':('DEPARTURE_HALL',None,1,dwell['hall']),'holdroom':(None,None,1,dwell['holdroom'])}
 stages=data.get('checkpoint_stages',[]); required={'hall','holdroom','security'}|{k for k in ('checkin',) if groups[k][2]>0}|({'passport'} if 'passport' in stages else set());required|={kind(x) for x in spaces if kind(x) in groups and kind(x)!='passport'}
 journey=journey_category(data,journeys,b['E2G_TIME']);alloc,sources=allocate(data,journeys,groups,s,journey)
 spatial=[];processing=[];nodes={};gates=[x for x in spaces if kind(x)=='gate']
 for g in gates:nodes[g['id']]={'assigned_demand_pax_h':alloc[g['id']],'demand_source':sources[g['id']]}
 for k in sorted(required):
  if k not in groups:continue
  los,rate,share,dwell_min=groups[k];matches=[x for x in spaces if kind(x)==k];total=demand*share
  if total==0:continue
  for x in matches or [None]:
   sid=x.get('id') if x else None;q=alloc.get(sid) if x else total
   # zero assigned demand is an explicit non-applicable node, not a perfect score
   if q==0:
    if sid:nodes[sid]={'assigned_demand_pax_h':0,'demand_source':sources.get(sid),'status':'No demand assigned under reference routes','equipment_quantity':x.get('equipment_quantity'),'equipment_source':x.get('equipment_source')}
    continue
   occ=q*dwell_min/60 if q is not None else None;f=s['seated_fraction'];threshold=f*b['LOS_HOLDROOM_SEATED'][0]+(1-f)*b['LOS_HOLDROOM_STANDING'][0] if k=='holdroom' else b['LOS_'+los][0]
   upper=f*b['LOS_HOLDROOM_SEATED'][1]+(1-f)*b['LOS_HOLDROOM_STANDING'][1] if k=='holdroom' else b['LOS_'+los][1]
   area=x.get('net_usable_area_m2') if x else None;source=x.get('area_source','Model-derived net usable area') if x else 'Area not identified'
   if not number(area):
    area=x.get('area_m2') if x else None;area=area*s['usable_area_factor'] if number(area) else None;source='Standard usable-area factor' if area is not None else 'Area not identified'
   need=occ*threshold if occ is not None else None;score=min(100,100*area/need) if number(area) and need else None
   ratio=area/occ if number(area) and occ else None
   row={'space_id':sid,'name':x.get('name',sid) if x else k,'subsystem':k,'assigned_demand_pax_h':q,'demand_source':sources.get(sid,'Facility not identified' if not x else 'Node demand allocation required'),'occupancy':occ,'usable_area_m2':area,'required_area_m2':need,'area_source':source,'area_per_passenger_m2':ratio,'optimum_range_m2':[threshold,upper],'space_provision':None if ratio is None else ('Below target' if ratio<threshold else 'Above optimum range' if ratio>upper else 'Within target'),'score':score,'reason':'Facility not identified' if not x else 'Node demand allocation required' if q is None else 'Usable area required' if area is None else 'Reference occupancy comparison'};spatial.append(row)
   if sid:nodes[sid]=dict(row)
   if rate:
    count=x.get('equipment_quantity') if x else None;seconds=b['RATE_'+rate];cap=count*3600/seconds if number(count) and int(count)==count else None;score=min(100,100*cap/q) if cap is not None and q else None
    if x and x.get('automated_border_gate_quantity',0)>0:score=None # separate service-rate/demand input needed
    pr={'space_id':sid,'subsystem':k,'name':row['name'],'equipment_quantity':count,'required_quantity':math.ceil(q*seconds/3600) if q else None,'service_seconds':seconds,'capacity_pax_h':cap,'assigned_demand_pax_h':q,'score':score,'automated_border_gate_quantity':x.get('automated_border_gate_quantity') if x else None,'equipment_source':x.get('equipment_source','Equipment not identified') if x else 'Facility not identified','reason':'Facility not identified' if not x else 'Node demand allocation required' if q is None else 'Equipment quantity required' if cap is None else 'Reference throughput comparison'};processing.append(pr)
    if sid:nodes[sid].update({key:val for key,val in pr.items() if key not in ('score','reason')});nodes[sid]['capacity_score']=score
 def cat(key,name,rows,aggregate):
  vals=[x['score'] for x in rows if x['score'] is not None];complete=bool(rows) and len(vals)==len(rows)
  return {'key':key,'name':name,'score':round(aggregate(vals),2) if vals else None,'complete':complete,'eligible_count':len(vals),'total_count':len(rows),'status':('PASS' if min(vals)==100 else 'FAIL') if complete else 'WARNING','facilities':rows}
 def spatial_aggregate(vals):
  subs={x['subsystem'] for x in spatial if x['score'] is not None};return sum(min(x['score'] for x in spatial if x['subsystem']==k and x['score'] is not None) for k in subs)/len(subs)
 cats=[journey,cat('spatial_adequacy','Spatial Adequacy',spatial,spatial_aggregate),cat('processing_capacity','Processing Capacity',processing,min)]
 # Deterministic overload allowance; no time-stepped simulation or queue forecast.
 from .flow_analysis import calculate as corridor_calculate
 cfg=load('config/passenger_flow_scenario.json');flow=corridor_calculate({**data,'journeys':journeys},cfg)
 corridor={x['id']:x for x in flow.get('spaces',[])}; proc={x['space_id']:x for x in processing if x['space_id']}
 delay_factor=cfg['delay_factor_minutes_per_excess_capacity']; delays={};unknown=set()
 for sid,row in proc.items():
  q=row['assigned_demand_pax_h'];cap=row['capacity_pax_h']
  if q is None or cap is None or (q>0 and cap==0) or row.get('score') is None:unknown.add(sid);continue
  rho=q/cap if cap else 0;delay=delay_factor*max(0,rho-1);delays[sid]=delay
  corridor[sid]={'id':sid,'name':row['name'],'type':row['subsystem'],'assigned_flow_pax_h':q,'utilization':rho,'delay_min_per_traversal':delay,'risk':'HIGH' if rho>=1 else 'MODERATE' if rho>=.75 else 'LOW'}
 byjourney={j['id']:j for j in journeys};flow_routes=[]
 for row in journey['routes']:
  j=byjourney.get(row['journey_id'],{});path=j.get('path',[]);ids=set(path);base=row['walking_time_min']
  cd=sum(corridor[sid]['delay_min_per_traversal'] for sid in ids if sid in corridor and sid not in proc);service_ids=set(j.get('checkpoint_ids') or []) if j.get('checkpoint_ids') else ids
  pd=sum(delays.get(sid,0) for sid in service_ids)
  unresolved=bool(service_ids & unknown) or (data.get('source')=='IFC' and not path)
  partial_assignment=bool(path) and (not journey['complete'] or any('partial matrix' in sources.get(sid,'') for sid in service_ids))
  # On incomplete matrices show only a known-delay lower bound; never score it as a complete estimate.
  known_delay=round(cd+pd,3) if number(base) and row['score'] is not None else None
  adjusted=base+cd+pd if number(base) and not unresolved and row['score'] is not None else None
  row.update({'congestion_delay_min':round(cd+pd,3) if adjusted is not None else None,'adjusted_time_min':round(adjusted,3) if adjusted is not None else None,'base_score':row['score'],'known_delay_lower_bound_min':known_delay,'partial_assignment':partial_assignment,'adjusted_score':None})
  if row['score'] is not None and unresolved:row['adjustment_reason']='Congestion inputs required'
  elif adjusted is not None:row['adjusted_score']=min(100,100*b['E2G_TIME']/adjusted) if adjusted else 100
  flow_routes.append({'journey_id':row['journey_id'],'adjusted_time_min':row['adjusted_time_min'],'congestion_delay_min':row['congestion_delay_min'],'base_time_min':base,'known_delay_lower_bound_min':known_delay,'partial_assignment':partial_assignment,'exceeds_target':adjusted is not None and adjusted>b['E2G_TIME']})
 base=[x['base_score'] for x in journey['routes'] if x['base_score'] is not None]
 adjusted_scores=[x['adjusted_score'] for x in journey['routes'] if x['adjusted_score'] is not None]
 base_complete=bool(base) and len(base)==journey['total_count']
 adjusted_complete=base_complete and len(adjusted_scores)==journey['total_count']
 # Never mix adjusted and walking-only scores into one average.
 use_adjusted=bool(base) and len(adjusted_scores)==len(base)
 scores=adjusted_scores if use_adjusted else base
 for row in journey['routes']:row['score']=row['adjusted_score'] if use_adjusted else row['base_score']
 journey.update(score=round(sum(scores)/len(scores),2) if scores else None,eligible_count=len(scores),complete=adjusted_complete,walking_score=round(sum(base)/len(base),2) if base else None,walking_count=len(base),adjusted_score=round(sum(adjusted_scores)/len(adjusted_scores),2) if adjusted_scores else None,adjusted_count=len(adjusted_scores),score_basis='Congestion-adjusted' if use_adjusted else 'Walking only',reason='Separate walking and congestion-adjusted scores. Partial route assignment is a lower-bound demand scenario.')
 journey['status']=('PASS' if min(scores)==100 else 'FAIL') if journey['complete'] else 'WARNING'
 # Unassigned demand makes node allocations partial, even when every displayed node has a number.
 for c in cats[1:]:
  if any('partial matrix' in sources.get(f.get('space_id'),'') for f in c['facilities']):c['complete']=False;c['status']='WARNING'
 congestion={'spaces':list(corridor.values()),'journeys':flow_routes,'delay_factor':delay_factor,'unknown_nodes':sorted(unknown),'note':'Design-stage overload allowance, not observed delay or queue prediction. Partial route assignment gives a lower-bound demand estimate; missing equipment is not zero delay.'}
 methodology=load('knowledge_base/scoring_methodology_v2.json');weights=[methodology['categories'][x['key']]['weight'] for x in cats];complete=all(x['complete'] for x in cats);score=round(sum(x['score']*w for x,w in zip(cats,weights)),2) if complete else None
 available=[(c,w) for c,w in zip(cats,weights) if c['score'] is not None];available_weight=sum(w for c,w in available)
 partial_score=round(sum(c['score']*w for c,w in available)/available_weight,2) if available_weight else None
 return {'version':'2.0','available_category_score':partial_score,'available_category_weight':available_weight,'scenario_id':s['scenario_id'],'assumptions':s,'categories':cats,'composite_score':score,'node_attributes':nodes,'congestion':congestion,'note':'Research performance index under the standard design scenario. Missing inputs remain unavailable; this is not airport certification.','coverage':sum(w for x,w in zip(cats,weights) if x['complete'])}
