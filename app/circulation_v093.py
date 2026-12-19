"""Design-stage macroscopic circulation estimates (not calibrated simulation).
Weidmann speed-density shape, free speed adapted to project reference 1.1 m/s.
Flow uses entrance-hour assigned passenger cohorts as a proxy for local arrivals.
"""
from math import exp, expm1, isfinite
from functools import lru_cache
FREE=1.1
JAM=5.4
GAMMA=1.913

def speed(rho):
    if rho<=0:return FREE
    if rho>=JAM:return 0.
    return FREE*(-expm1(-GAMMA*(1/rho-1/JAM)))

def specific_flow(rho):return rho*speed(rho)

def critical():
    lo,hi=0.,JAM
    for _ in range(80):
        a=(2*lo+hi)/3;b=(lo+2*hi)/3
        if specific_flow(a)<specific_flow(b):lo=a
        else:hi=b
    rho=(lo+hi)/2
    return rho,specific_flow(rho)
CRITICAL_DENSITY,MAX_FLOW=critical()

@lru_cache(maxsize=16384)
def flow_state(pax_h,width):
    """Invert the ascending (uncongested/stable) branch. Overload joins a FIFO backlog."""
    if not isfinite(pax_h) or pax_h<0 or not isfinite(width) or width<=0:raise ValueError('Invalid corridor flow or width')
    capacity=MAX_FLOW*3600*width
    target=min(pax_h/capacity,1.)*MAX_FLOW
    lo,hi=0.,CRITICAL_DENSITY
    for _ in range(55):
        mid=(lo+hi)/2
        if specific_flow(mid)<target:lo=mid
        else:hi=mid
    density=(lo+hi)/2 if target else 0.
    return density,speed(density),capacity

def profile(bins,width,horizon):
    """Five-minute aggregate corridor queue; one day warm-up, no arbitrary cap."""
    base=[flow_state(float(q)*12,float(width)) for q in bins]
    backlog=0.;out=[]
    for t in range(horizon):
        n=bins[t%len(bins)];rho,v,cap=base[t%len(bins)];service=cap/12
        out.append({'density':rho,'speed':v,'capacity':cap,'demand':n*12,'queue_start':backlog,'bottleneck_wait':max(0.,backlog+(n-service)/2)/cap*60})
        backlog=max(0.,backlog+n-service)
    return out

def segment_delay(length,assisted_fraction,condition):
    """Speed reduction + separate bottleneck wait. Assisted walking adds belt speed."""
    f=max(0.,min(1.,assisted_fraction));v=condition['speed']
    slow=length*((1-f)*(1/v-1/FREE)+f*(1/(v+.5)-1/(FREE+.5)))/60
    wait=condition['bottleneck_wait'] if length>0 else 0.
    return max(0.,slow),wait
