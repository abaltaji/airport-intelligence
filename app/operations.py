"""Declared typical-busy checkpoint queue and service time model (M/M/c)."""
import math
from .engine import processing_stage

def erlang_c(arrival_per_h, server_count, service_seconds):
    if server_count<1 or service_seconds<=0 or arrival_per_h<0:
        return {'status':'INVALID_INPUT','wait_min':None}
    mu=3600/service_seconds
    if arrival_per_h==0:return {'status':'OK','wait_min':0.,'utilization':0.}
    load=arrival_per_h/mu;rho=load/server_count
    if rho>=1:return {'status':'OVER_CAPACITY','wait_min':None,'utilization':round(rho,3)}
    # Stable recurrence to calculate P(wait), avoiding factorial overflow.
    term=1.;series=1.
    for k in range(1,server_count):
        term*=load/k;series+=term
    term*=load/server_count
    tail=term/(1-rho)
    p_wait=tail/(series+tail)
    wait_hours=p_wait/(server_count*mu-arrival_per_h)
    return {'status':'OK','wait_min':round(60*wait_hours,3),'utilization':round(rho,3),'probability_wait':round(p_wait,3)}

def enrich_journeys(spaces,journeys,settings):
    """Apply a declared provisional queue model to the actual visited checkpoints.

    Room-specific operational data are optional and each journey can select a
    different checkpoint. This is not a measured or certified terminal time.
    """
    byname={s['name']:s for s in spaces}
    common=settings.get('arrival_rate_passengers_per_hour')
    cache={}
    def checkpoint(sp,typ):
        key=(sp['id'],typ)
        if key not in cache:
            cfg=dict(settings.get('checkpoints',{}).get(typ,{}))
            overrides=settings.get('space_overrides',{})
            cfg.update(overrides.get(sp.get('name'),{}))
            cfg.update(overrides.get(sp.get('ifc_guid'),{}))
            count=cfg.get('installed_service_positions')
            seconds=cfg.get('mean_service_time_seconds')
            arrival=cfg.get('arrival_rate_passengers_per_hour',common)
            if not isinstance(count,int) or not isinstance(seconds,(int,float)) or not isinstance(arrival,(int,float)):
                result={'status':'MISSING_INPUT','wait_min':None,'utilization':None}
            else:result=erlang_c(arrival,count,seconds)
            cache[key]={'space_id':sp['id'],'space_name':sp['name'],'processing_type':typ,
                'installed_positions':count,'active_positions':count,
                'arrival_rate_passengers_per_hour':arrival,'mean_service_time_seconds':seconds,
                'service_min':round(seconds/60,3) if isinstance(seconds,(int,float)) and seconds>0 else None,
                'queue':result,'evidence_type':'PROVISIONAL_TYPICAL_BUSY'}
        return dict(cache[key])
    for j in journeys:
        stages=tuple(j.get('checkpoint_stages') or ('checkin','security','passport'))
        actual=[byname.get(name) for name in j.get('checkpoints',[])]
        details=[checkpoint(sp,typ) for sp,typ in zip(actual,stages) if sp and processing_stage(sp['type'])==typ]
        # Project-defined 1.5 minute screening+queue allowance, per VISITED
        # security screening. It replaces, rather than adds to, its Erlang-C
        # queue and service estimates. Not an airport-industry benchmark.
        allowance=float(settings.get('screening_queue_allowance_min',1.5))
        for c in details:
            if c['processing_type']=='security':
                c['queue']={'status':'OK','wait_min':0.0,'utilization':c['queue'].get('utilization'),'method':'REPLACED_BY_PROJECT_ALLOWANCE'}
                c['service_min']=allowance
                c['allowance_applied']=True
        total_queue=sum(c['queue']['wait_min'] for c in details if c['queue'].get('wait_min') is not None)
        total_service=sum(c['service_min'] for c in details if c['service_min'] is not None)
        complete=(j.get('time_min') is not None and len(details)==len(stages) and
            all(c['queue']['status']=='OK' and c['service_min'] is not None for c in details))
        j['screening_queue_allowance_min']=round(allowance*sum(c.get('allowance_applied',False) for c in details),2)
        j['operational_checkpoints']=details
        j['visited_queue_time_min']=round(total_queue,2)
        j['visited_processing_time_min']=round(total_service,2)
        j['visited_route_subtotal_min']=round(j['time_min']+total_queue+total_service,2) if j.get('time_min') is not None else None
        j['queue_time_min']=round(total_queue,2) if complete else None
        j['processing_time_min']=round(total_service,2) if complete else None
        j['total_journey_time_min']=round(j['time_min']+total_queue+total_service,2) if complete else None
        j['operational_status']='PROVISIONAL_TYPICAL_BUSY' if complete else 'INSUFFICIENT_OR_OVERLOADED'
    return journeys
