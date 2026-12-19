"""Provisional design-hour passenger-flow assignment and corridor delay estimates.

Centrality is diagnostic context, not a passenger-count prediction. Only
checkpoint-compliant measured routes receive assigned demand. All operational
inputs must be declared. No claim of observed congestion.
"""
from __future__ import annotations
from collections import defaultdict

DEFAULT={'design_hour_departing_passengers':600,'assumed_corridor_clear_width_m':2.0,
 'assumed_flow_capacity_passengers_per_hour_per_m':250,'risk_utilization_warning':0.75,
 'risk_utilization_high':1.0,'delay_factor_minutes_per_excess_capacity':2.0}

def calculate(candidate,assumptions=None):
 cfg={**DEFAULT,**(assumptions or {})}
 spaces={s['id']:s for s in candidate.get('spaces',[])}
 routes=candidate.get('journeys',[])
 usable=[j for j in routes if j.get('checkpoint_valid') is True and j.get('distance_method')=='IFC_WALL_SLICE_POLYGON_PORTAL' and j.get('distance_m') is not None and j.get('path')]
 demand=float(cfg['design_hour_departing_passengers']);count=len(routes)
 # All routes equally weighted, not a calibrated passenger OD demand matrix.
 if not count or not usable:return {'status':'INSUFFICIENT_EVIDENCE','assumptions':cfg,'routed_count':0,'expected_count':count,'spaces':[],'journeys':[], 'reason':'No checkpoint-compliant, measured routes to support demand assignment.'}
 per=demand/count;loads=defaultdict(float);route_spaces={}
 for j in usable:
  seen=[]
  for sid in j.get('path',[]):
   if sid in spaces and sid not in seen and spaces[sid].get('type') not in ('restricted','gate','entrance'):seen.append(sid)
  route_spaces[j['id']]=seen
  for sid in seen:loads[sid]+=per
 out=[];delay={}
 width=float(cfg['assumed_corridor_clear_width_m']);cap_rate=float(cfg['assumed_flow_capacity_passengers_per_hour_per_m'])
 if width<=0 or cap_rate<=0:raise ValueError('Flow capacity and corridor widths must be positive')
 cap=width*cap_rate
 for sid,flow in loads.items():
  s=spaces[sid];typ=s.get('type')
  # Model corridor flow separately; screening queues already handled in operations.py.
  if typ not in ('circulation','presecurity','postsecurity','waiting','lounge','amenity'):continue
  rho=flow/cap
  delay_min=round(max(0,rho-1.0)*float(cfg['delay_factor_minutes_per_excess_capacity']),3)
  delay[sid]=delay_min
  out.append({'id':sid,'name':s.get('name',sid),'type':typ,'assigned_flow_pax_h':round(flow,2),
   'assumed_capacity_pax_h':round(cap,2),'utilization':round(rho,3),'delay_min_per_traversal':delay_min,
   'risk':'HIGH' if rho>=float(cfg['risk_utilization_high']) else 'MODERATE' if rho>=float(cfg['risk_utilization_warning']) else 'LOW'})
 travel=[]
 for j in usable:
  minutes=round(sum(delay.get(sid,0) for sid in route_spaces[j['id']]),3)
  travel.append({'journey_id':j['id'],'additional_corridor_delay_min':minutes,'estimated_total_with_congestion_min':round(j['total_journey_time_min']+minutes,3) if j.get('total_journey_time_min') is not None else None})
 return {'status':'PROVISIONAL_SCENARIO','assumptions':cfg,'routed_count':len(usable),'expected_count':count,'spaces':sorted(out,key=lambda x:x['utilization'],reverse=True),'journeys':travel,
  'reason':'Equal assignment across all entrance-to-gate combinations. Capacity and demand are explicit hypothetical design-hour inputs. Additional delay is only assigned for assumed corridor overload; checkpoint queues are separate.'}
