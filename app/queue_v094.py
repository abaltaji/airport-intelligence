"""v0.9.4 design-stage event queue model. Time in minutes, flow in pax/hour.
No pedestrian agents or observed airport calibration. Integer passenger samples
from expected fractional demand; FIFO shared facility queues, screening pipelines.
"""
from collections import defaultdict
from heapq import heappush, heappop, heapify, heapreplace
from math import sqrt, ceil, floor
from random import Random
from statistics import mean
from functools import lru_cache

FREE=1.1
B=FREE*.5475/1.4698
CRITICAL_DENSITY=FREE/(2*B)
MAX_FLOW=FREE**2/(4*B) # persons/m/s
DURATIONS={'entry_screening':2.,'checkin':8.75,'security':2.,'passport':3.}
THROUGHPUT={'entry_screening':60.,'checkin':60/8.75,'security':120.,'passport':20.}
TARGETS={'entry_screening':5.,'checkin':15.,'security':7.5,'passport':7.5}
DAY=1440; BIN=5; N=288

def role(s):
    from .benchmark_v2 import kind
    k=kind(s)
    return 'entry_screening' if k=='security' and s.get('checkpoint_role')=='entry_screening' else k

def flow_state(q,width):
    if width<=0 or q<0: raise ValueError('Invalid circulation flow/width')
    capacity=3600*width*MAX_FLOW
    specific=min(q,capacity)/(3600*width)
    speed=(FREE+sqrt(max(0.,FREE**2-4*B*specific)))/2
    return specific/speed, speed, capacity

def p95(xs):
    return sorted(xs)[ceil(.95*len(xs))-1] if xs else None

def fifo(arrivals, units, rate, duration):
    """Exact FIFO admission; service completion independent of next admission."""
    if units<=0: return []
    slots=[float('-inf')]*units;heapify(slots);out=[]
    for a in sorted(arrivals):
        s=max(a,slots[0]);heapreplace(slots,s+60/rate);out.append((a,s,s+duration))
    return out

def cohorts(routes, seed):
    """Systematic stochastic rounding per route/day preserves expected demand.
    Within each 5-min bin independent uniform conditional arrival times.
    Identical daily profile for warm-up, target, following day; independently sampled.
    """
    rng=Random(seed);out=[]
    for r in sorted(routes,key=lambda x:x['id']):
        for day in range(3):
            cumulative=rng.random();prior=floor(cumulative)
            for t,v in enumerate(r['demand']):
                cumulative+=v;now=floor(cumulative);count=now-prior;prior=now
                for _ in range(count):out.append((day*DAY+t*BIN+rng.random()*BIN,r['id']))
    return sorted(out)

def ideal_arrivals(routes, samples, roles):
    out=defaultdict(list);rm={r['id']:r for r in routes}
    for a,rid in samples:
        r=rm[rid];clock=a
        for k,sid in enumerate(r['checkpoints']):
            clock+=r['leg_min'][k];out[sid].append(clock);clock+=DURATIONS[roles[sid]]
    return out

def recommendation(arrivals, intended, role_name, floor_units=0):
    """Find minimum meeting reference p95 across target design day for fixed arrivals.
    Use intended unthrottled demand as capacity floor; no downstream masking.
    """
    rate=THROUGHPUT[role_name];dur=DURATIONS[role_name];target=TARGETS[role_name]
    counts=defaultdict(int)
    for a in intended:
        if DAY<=a<2*DAY:counts[int((a-DAY)//60)]+=1
    minimum=ceil(max(counts.values(),default=0)/rate)
    if not arrivals:return minimum,None,None
    arr=sorted(arrivals)
    # Criterion per local hour, not just full-day mean. Include all observed busy hours.
    def check(n):
        hours=defaultdict(list)
        for a,s,d in fifo(arr,n,rate,dur):
            if DAY<=a<2*DAY:hours[int((a-DAY)//60)].append(s-a)
        return max((p95(x) for x in hours.values()),default=0.)
    lo=max(1,minimum,floor_units);hi=lo
    while check(hi)>target and hi<10000:hi=min(10000,max(hi+1,hi*2))
    while lo<hi:
        mid=(lo+hi)//2
        if check(mid)<=target:hi=mid
        else:lo=mid+1
    return minimum,lo,check(lo)

class Simulation:
    def __init__(self,routes,byid,counts,widths,flow,encroachment=None):
        self.routes={r['id']:r for r in routes};self.byid=byid;self.counts=counts;self.widths=widths;self.flow=flow;self.encroachment=encroachment or {}
        self.roles={sid:role(byid[sid]) for r in routes for sid in r['checkpoints']}
        self.slots={sid:[float('-inf')]*counts.get(sid,0) for sid in self.roles};self.corridor_next=defaultdict(lambda:float('-inf'))
        self.corridor_admissions=defaultdict(list);self.local=defaultdict(lambda:defaultdict(int));self.service=defaultdict(list);self.hall=defaultdict(list);self.gate=defaultdict(list);self.finished=defaultdict(list);self.blocked=defaultdict(int);self.blocked_by_hour=defaultdict(int);self.total=0;self.done=0
    def condition(self,sid,t):
        i=int(t//BIN);width,source=self.widths[sid];width=max(0.,width-self.encroachment.get(sid,{}).get(i,0.));q=self.flow.get(sid,{}).get(i,0.)*12
        if width<=0:return None
        rho,v,c=flow_state(q,width)
        return {'density':rho,'speed':v,'capacity':c,'demand':q,'width':width,'width_source':source}
    def run(self,samples):
        # Each event represents arrival to next physical or processing segment.
        # Keep time order even when a passenger takes a very long queue.
        events=[];seq=0
        def push(t,rid,leg,part,entry,detail):
            nonlocal seq
            seq+=1;heappush(events,(t,seq,rid,leg,part,entry,detail))
        for entry,rid in samples:
            detail={'legs':[],'cp':[],'spaces':[]} if DAY<=entry<2*DAY else None
            push(entry,rid,0,0,entry,detail);self.total+=1
            r=self.routes[rid]
            for sid in r.get('halls',[])[:1]:self.hall[sid].append(entry)
        while events:
            t,_,rid,k,j,entry,d=heappop(events);r=self.routes[rid];parts=r['movement_parts'][k]
            if j<len(parts):
                sid,length,assisted,base=parts[j];slow=wait=0.
                if sid is not None and length>0:
                    self.local[sid][int(t//BIN)]+=1;cond=self.condition(sid,t)
                    if cond is None:
                        self.blocked[(rid,'circulation closed')]+=1
                        if DAY<=entry<2*DAY:self.blocked_by_hour[rid,int((entry-DAY)//60)]+=1
                        continue
                    # Corridor admissions are FIFO at modeled maximum throughput.
                    start=max(t,self.corridor_next[sid]);wait=start-t
                    self.corridor_next[sid]=start+60/cond['capacity'];self.corridor_admissions[sid].append((t,start,60/cond['capacity']))
                    v=cond['speed'];slow=((length-assisted)/v+assisted/(v+.5))/60-base
                    if d is not None:d['spaces'].append({'id':sid,'name':self.byid[sid]['name'],'leg':k,'distance_m':length,'length_source':r['corridor_length_sources'][sid],**cond,'slowdown_min':max(0.,slow),'bottleneck_wait_min':wait,'circulation_min':max(0.,slow)+wait})
                if d is not None:
                    if j==0:d['legs'].append({'movement_min':0.,'circulation_min':0.})
                    d['legs'][-1]['movement_min']+=base;d['legs'][-1]['circulation_min']+=max(0.,slow)+wait
                push(t+base+max(0.,slow)+wait,rid,k,j+1,entry,d);continue
            if k<len(r['checkpoints']):
                sid=r['checkpoints'][k];slots=self.slots[sid];rn=self.roles[sid]
                if not slots:
                    self.service[sid].append((t,None,None));self.blocked[(rid,sid)]+=1
                    if DAY<=entry<2*DAY:self.blocked_by_hour[rid,int((entry-DAY)//60)]+=1
                    continue
                start=max(t,slots[0]);end=start+DURATIONS[rn];heapreplace(slots,start+60/THROUGHPUT[rn]);self.service[sid].append((t,start,end))
                if d is not None:d['cp'].append({'id':sid,'arrival_min':t-entry,'elapsed_min':end-entry,'wait_min':start-t,'service_min':DURATIONS[rn]})
                push(end,rid,k+1,0,entry,d)
            else:
                self.done+=1;room=r.get('room')
                if room:self.gate[room].append(t)
                if d is not None:
                    d['total_min']=t-entry;self.finished[rid,int((entry-DAY)//60)].append(d)
        assert self.total==self.done+sum(self.blocked.values())
        return self

def mean_flow(sims):
    out=defaultdict(dict)
    for sid in set().union(*(x.local for x in sims)):
        bins=set().union(*(x.local.get(sid,{}) for x in sims))
        out[sid]={i:sum(x.local.get(sid,{}).get(i,0) for x in sims)/len(sims) for i in bins}
    return out

def initial_flow(routes):
    out=defaultdict(lambda:defaultdict(float))
    for r in routes:
        offset=0.
        for k,parts in enumerate(r['movement_parts']):
            for sid,length,assisted,base in parts:
                if sid is not None:
                    for day in range(3):
                        for i,v in enumerate(r['demand']):out[sid][day*N+i+int(offset//BIN)]+=v
                offset+=base
            # reference initial conditions; subsequent pass uses actual local arrival bins
            if k<len(r['checkpoints']):offset+=r['service_durations'][k]
    return out
