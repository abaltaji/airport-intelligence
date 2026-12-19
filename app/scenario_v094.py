"""Operational calculation orchestration and shared route/hour summaries."""
from collections import defaultdict
from math import ceil, isfinite
from statistics import mean
from .queue_v094 import *
from .benchmark_v2 import kind


def average(xs):return mean(xs) if xs else None

def prepare_parts(r,byid):
    """Preserve measured leg lengths; proportional belt split where local overlap absent."""
    r['movement_parts']=[];fraction=r['assisted_m']/r['distance_m'] if r['distance_m'] else 0.
    r['service_durations']=[DURATIONS[role(byid[i])] for i in r['checkpoints']]
    r['processing_min']=sum(r['service_durations']);r['halls']=[i for i in dict.fromkeys(r['path']) if kind(byid[i])=='hall']
    for k,group in enumerate(r['corridor_lengths']):
        local=r.get('local_assistance',[])
        if local:
            length,assisted,by_space=local[k]
        else:
            length=r['leg_min'][k]/((1-fraction)/66+fraction/96)
            assisted=length*fraction;by_space={sid:l*fraction for sid,l in group.items()}
        parts=[];rest=max(0.,length-sum(group.values()))
        # Keep assistance within the measured leg and corridor; no double credit.
        remaining=assisted;allocated={}
        for sid,l in group.items():
            allocated[sid]=min(l,remaining,by_space.get(sid,0.));remaining-=allocated[sid]
        rest_assisted=min(rest,remaining)
        def part(sid,l,a):return (sid,l,a,(l-a)/66+a/96)
        if rest>0:parts.append(part(None,rest/2,rest_assisted/2))
        for sid,l in group.items():
            if l>0:parts.append(part(sid,l,allocated[sid]))
        if rest>0:parts.append(part(None,rest/2,rest_assisted/2))
        if not parts:parts=[(None,0.,0.,r['leg_min'][k])]
        r['movement_parts'].append(parts)


def spillover(sims,byid,widths):
    """Only declared queue geometry and explicit encroachment mapping may reduce width.
    Mapping is optional IFC/sidecar evidence: queue_area_m2, queue_spillover_segments
    [{'id': corridor space id, 'length_m': affected length}]. No invented spatial overlap.
    """
    out=defaultdict(lambda:defaultdict(float));uncertain=[]
    for sid,s in byid.items():
        if role(s) not in DURATIONS:continue
        recs=[sim.service.get(sid,[]) for sim in sims]
        area=s.get('queue_area_m2');links=s.get('queue_spillover_segments',[]);allowance=1.3 if role(s)=='checkin' else 1.
        if not isinstance(area,(int,float)) or area<0 or not links:
            if any(any(start is None or start-a>1e-6 for a,start,_ in rows) for rows in recs):uncertain.append(sid)
            continue
        # Occupancy at bin midpoint, not total arrivals. Width deduction is distributed
        # over explicitly associated lengths, provisional rectangular approximation.
        lens={x['id']:x['length_m'] for x in links if x.get('id') in widths and isinstance(x.get('length_m'),(int,float)) and x['length_m']>0}
        if not lens:uncertain.append(sid);continue
        for i in range(3*N):
            t=i*BIN+BIN/2
            waiting=mean(sum(a<=t and (start is None or t<start) for a,start,_ in rows) for rows in recs)
            excess=max(0.,waiting*allowance-area)
            for seg in lens:out[seg][i]+=excess/sum(lens.values())
    return out,uncertain


def run_network(ready,byid,counts,widths,samples,flow=None,passes=2):
    flow=initial_flow(ready) if flow is None else flow;enc={};history=[];uncertain=[]
    for _ in range(passes):
        sims=[Simulation(ready,byid,counts,widths,flow,enc).run(s) for s in samples]
        observed=mean_flow(sims);newenc,uncertain=spillover(sims,byid,widths)
        diff=sum(abs(v-flow.get(sid,{}).get(i,0)) for sid,bins in observed.items() for i,v in bins.items())+sum(v for sid,bins in flow.items() for i,v in bins.items() if i not in observed.get(sid,{}))
        denom=sum(sum(b.values()) for b in observed.values());history.append(diff/max(1,denom));same_enc=enc==newenc;flow=observed;enc=newenc
        if history[-1]<.001 and same_enc:break
    return sims,flow,history,uncertain


def recommend(ready,byid,widths,samples):
    roles={i:role(byid[i]) for r in ready for i in r['checkpoints']};intended=defaultdict(list)
    for sample in samples:
        for sid,rows in ideal_arrivals(ready,sample,roles).items():intended[sid].append(rows)
    expected=defaultdict(lambda:[0.]*24)
    for r in ready:
        offset=0.
        for k,sid in enumerate(r['checkpoints']):
            offset+=r['leg_min'][k]
            for i,v in enumerate(r['demand']):
                t=i*BIN+offset;hour=int(t//60)%24;left=60-(t%60);f=min(1.,left/BIN)
                expected[sid][hour]+=v*f;expected[sid][(hour+1)%24]+=v*(1-f)
            offset+=DURATIONS[roles[sid]]
    # Each replication assessed separately, never pool duplicate days as simultaneous passengers.
    recommendations={};counts={}
    for sid,rn in roles.items():
        hourly_min=[ceil(max(0,v-1e-9)/THROUGHPUT[rn]) for v in expected[sid]];minimum=max(hourly_min,default=0)
        per=[recommendation(a,a,rn,minimum) for a in intended[sid]];n=max(minimum,max((x[1] or 0 for x in per),default=0));counts[sid]=n
        recommendations[sid]={'minimum':minimum,'hourly_minimum':hourly_min,'intended_demand_by_hour':expected[sid],'recommended':n or None,'status':'PROVISIONAL','target_min':TARGETS[rn],'rate':THROUGHPUT[rn],'processing_min':DURATIONS[rn],'p95_wait':None}
    # Validate network jointly; increase only failing nodes. Bounded passes, expose unresolved.
    for iteration in range(3):
        sims,_,_,_=run_network(ready,byid,counts,widths,samples,passes=2);changed=False
        for sid,rn in roles.items():
            vals=[];need=counts[sid]
            for j,sim in enumerate(sims):
                rec=sim.service.get(sid,[]);hourly=defaultdict(list)
                for a,st,_ in rec:
                    if DAY<=a<2*DAY and st is not None:hourly[int((a-DAY)//60)].append(st-a)
                vals.append(max((p95(v) for v in hourly.values()),default=None))
                if any(v is not None and v>TARGETS[rn]+1e-8 for v in vals):
                    arr=[a for a,_,_ in rec];ideal=intended[sid][j] if j<len(intended[sid]) else []
                    _,n,_=recommendation(arr,ideal,rn,counts[sid]);need=max(need,n or 0)
            actual=max((v for v in vals if v is not None),default=None);row=recommendations[sid];row['p95_wait']=actual
            row['status']='TARGET_MET_IN_SAMPLES' if actual is not None and actual<=TARGETS[rn]+1e-8 else 'NOT_VERIFIED'
            if need>counts[sid] and iteration<2:counts[sid]=need;row['recommended']=need;changed=True
        if not changed:break
    return recommendations


def evaluate_prepared(c,p,rs,ready,byid,placements,all_demand,missing,area_fn,width_fn,area_targets):
    if sum(all_demand)>30000:raise ValueError('Design-day demand exceeds the current event-model limit of 30,000 passengers; reduce the scenario or use a separately validated large-model workflow.')
    for r in ready:prepare_parts(r,byid)
    adjacent=defaultdict(list)
    for edge in c.get('connections',[]):adjacent[edge['a']].append(edge['b']);adjacent[edge['b']].append(edge['a'])
    for r in ready:
        rooms=[i for i in r['path'] if kind(byid[i])=='holdroom'];candidates=[i for i in adjacent[r['destination_id']] if i in byid and kind(byid[i])=='holdroom'];r['room']=rooms[-1] if rooms else candidates[0] if len(candidates)==1 else None
    widths={i:width_fn(byid[i]) for r in ready for group in r['corridor_lengths'] for i in group}
    samples=[cohorts(ready,seed) for seed in (9401,9402,9403)]
    # Cache recommendations by route/demand/geometry fingerprint, not running equipment.
    import hashlib,pickle
    fingerprint=hashlib.sha256(pickle.dumps(([(r['id'],r['demand'],r['movement_parts'],r['checkpoints']) for r in ready],widths,[(i,role(s),s.get('queue_area_m2'),s.get('queue_spillover_segments')) for i,s in byid.items()]))).hexdigest()
    if fingerprint not in _REC_CACHE:
        if len(_REC_CACHE)>=8:_REC_CACHE.pop(next(iter(_REC_CACHE)))
        _REC_CACHE[fingerprint]=recommend(ready,byid,widths,samples)
    recs=_REC_CACHE[fingerprint]
    actual=dict(p['equipment']);sources={};counts={}
    for sid,row in recs.items():
        if sid in actual:counts[sid]=actual[sid];sources[sid]='IFC quantity / declared running equipment' if actual[sid]==byid[sid].get('equipment_quantity') else 'User-declared running equipment'
        elif row['recommended'] is not None:counts[sid]=row['recommended'];sources[sid]='Recommended quantity assumed; not verified installed'
        else:sources[sid]='Unknown; no recommendation established'
    sims,flows,convergence,uncertain=run_network(ready,byid,counts,widths,samples,passes=3)
    equipment_assessment={sid:{**rec,'installed':byid[sid].get('equipment_quantity'),'running':counts.get(sid),'source':sources[sid],'exceeds_installed':byid[sid].get('equipment_quantity') is not None and counts.get(sid,0)>byid[sid]['equipment_quantity']} for sid,rec in recs.items()}
    # For a route with no sampled passenger in an hour, estimate a non-mutating probe using
    # precise historical admission slots. Never report a sampled wait as zero by omission.
    def probe(r,h,sim):
        entry=DAY+h*60+30;clock=entry;d={'legs':[],'cp':[],'spaces':[]}
        for k,parts in enumerate(r['movement_parts']):
            leg={'movement_min':0.,'circulation_min':0.}
            for sid,length,assisted,base in parts:
                slow=wait=0.
                if sid is not None and length>0:
                    cond=sim.condition(sid,clock)
                    if cond is None:return None
                    v=cond['speed'];slow=max(0.,((length-assisted)/v+assisted/(v+.5))/60-base)
                    # A probe has no sampled corridor arrival history for this route; use local
                    # FIFO backlog estimated from prior actual admissions (recorded below).
                    hist=sim.corridor_admissions.get(sid,[])
                    prev=[start+head for a,start,head in hist if a<=clock]
                    wait=max(0.,max(prev,default=clock)-clock)
                    d['spaces'].append({'id':sid,'name':byid[sid]['name'],'leg':k,'distance_m':length,'length_source':r['corridor_length_sources'][sid],**cond,'slowdown_min':slow,'bottleneck_wait_min':wait,'circulation_min':slow+wait})
                leg['movement_min']+=base;leg['circulation_min']+=slow+wait;clock+=base+slow+wait
            d['legs'].append(leg)
            if k<len(r['checkpoints']):
                sid=r['checkpoints'][k];n=counts.get(sid,0);rn=role(byid[sid]);rate=THROUGHPUT[rn];dur=DURATIONS[rn]
                if not n:return None
                import heapq
                slots=[float('-inf')]*n
                for a,start,end in sim.service[sid]:
                    if a>clock:break
                    if start is not None:heapq.heapreplace(slots,start+60/rate)
                start=max(clock,slots[0]);d['cp'].append({'id':sid,'arrival_min':clock-entry,'elapsed_min':start+dur-entry,'wait_min':start-clock,'service_min':dur});clock=start+dur
        d['total_min']=clock-entry;return d
    def facility_stats(sid,h):
        t=DAY+h*60+30;lo=t-30;hi=t+30
        rec=[sim.service.get(sid,[]) for sim in sims];allr=[x for rows in rec for x in rows if lo<=x[0]<hi];waits=[st-a for a,st,_ in allr if st is not None];queue=mean(sum(a<=t and (st is None or t<st) for a,st,_ in rows) for rows in rec);occ=mean(sum(a<=t and (end is None or t<end) for a,_,end in rows) for rows in rec)
        startq=mean(sum(a<lo and (st is None or lo<st) for a,st,_ in rows) for rows in rec);warm=mean(sum(a<DAY and (st is None or DAY<st) for a,st,_ in rows) for rows in rec)
        return len(allr)/len(sims),average(waits),p95(waits),queue,occ,startq,warm
    hours=[]
    for hour in range(24):
        demand=sum(all_demand[hour*12:(hour+1)*12]);unassigned=sum(missing[hour*12:(hour+1)*12]);rows=[];fac=[];loads=[];stats={sid:facility_stats(sid,hour) for sid in recs}
        for r in rs:
            row={k:r.get(k) for k in ('id','origin_id','destination_id','terminal','name','distance_m','valid','assisted_m','movement_min','leg_timing_source','explanation','checkpoint_stages','checkpoint_ids')};weight=sum(r['demand'][hour*12:(hour+1)*12]);row.update(demand=weight,score=None,total_min=None,breakdown=[],timeline=[],segments=[],space_delays=[])
            if not r['valid']:rows.append(row);continue
            ds=[d for sim in sims for d in sim.finished.get((r['id'],hour),[])];sample_count=len(ds);mode='Sampled passenger mean'
            if not ds and all(counts.get(i,0)>0 for i in r['checkpoints']):ds=[d for sim in sims if (d:=probe(r,hour,sim)) is not None];mode='Hypothetical midpoint probe; no sampled arrival'
            row['processing_min']=r['processing_min'];row['sample_count']=sample_count;row['unserved_sample_count']=sum(sim.blocked_by_hour.get((r['id'],hour),0) for sim in sims);row['estimate_source']=mode if ds else 'Unavailable';row['leg_timing_source']=r['leg_timing_source']+'; base leg split around modeled spaces, assisted overlap proportional; checkpoint internal movement not independently delineated'
            if not ds:
                row['explanation']='Mandatory processing or circulation unavailable; no complete route result.';row['timeline']=[{'id':r['origin_id'],'elapsed_min':0.,'stage':'entrance'},{'id':next((i for i in r['checkpoints'] if not counts.get(i)),r['destination_id']),'elapsed_min':None,'stage':'checkpoint'}];rows.append(row);continue
            row['timeline']=[{'id':r['origin_id'],'name':byid[r['origin_id']]['name'],'elapsed_min':0.,'stage':'entrance'}];previous=r['origin_id']
            for k,sid in enumerate(r['checkpoints']):
                v={x:mean(d['cp'][k][x] for d in ds) for x in ('arrival_min','elapsed_min','wait_min','service_min')};q,w,percentile,bq,occ,startq,warm=stats[sid];rn=role(byid[sid]);v.update(id=sid,name=byid[sid]['name'],movement_leg_min=r['leg_min'][k],capacity=counts[sid]*THROUGHPUT[rn],equipment=counts[sid],queue_target_min=TARGETS[rn],queue_start=startq,arrivals_bin=q/12,p95_wait_min=percentile,recommended_equipment=recs[sid]['recommended']);row['breakdown'].append(v);row['timeline'].append({'id':sid,'name':byid[sid]['name'],'arrival_min':v['arrival_min'],'elapsed_min':v['elapsed_min'],'stage':'checkpoint'})
            for k,sid in enumerate([*r['checkpoints'],r['destination_id']]):
                m=mean(d['legs'][k]['movement_min'] for d in ds);delay=mean(d['legs'][k]['circulation_min'] for d in ds);v=row['breakdown'][k] if k<len(row['breakdown']) else {'service_min':0.,'wait_min':0.};row['segments'].append({'from_id':previous,'to_id':sid,'movement_min':m,'circulation_min':delay,'service_min':v['service_min'],'wait_min':v['wait_min'],'duration_min':m+delay+v['service_min']+v['wait_min']});previous=sid
            # A route can revisit a space: preserve separate leg entries.
            for j,space in enumerate(ds[0]['spaces']):
                vals=[d['spaces'][j] for d in ds];row['space_delays'].append({**space,**{k:mean(v[k] for v in vals) for k in ('density','speed','capacity','demand','width','slowdown_min','bottleneck_wait_min','circulation_min')}})
            total=sum(x['duration_min'] for x in row['segments']);cd=sum(x['circulation_min'] for x in row['segments']);wait=sum(x['wait_min'] for x in row['segments']);row.update(total_min=total,circulation_min=cd,slowdown_min=sum(x['slowdown_min'] for x in row['space_delays']),bottleneck_wait_min=sum(x['bottleneck_wait_min'] for x in row['space_delays']),effective_movement_min=r['movement_min']+cd,queue_min=wait,score=(min(100,4500/total) if total else 100.) if not row['unserved_sample_count'] else None,p95_total_min=p95([d['total_min'] for d in ds]) if sample_count else None,within_target_fraction=sum(d['total_min']<=45 for d in ds)/len(ds) if sample_count else None);row['timeline'].append({'id':r['destination_id'],'name':byid[r['destination_id']]['name'],'elapsed_min':total,'stage':'gate'});rows.append(row)
        t=DAY+hour*60+30
        for sid,s in byid.items():
            k=kind(s);occ=q=None;source='';seats=s.get('seat_quantity')
            if sid in stats:
                q,w,pct,bq,occ,startq,warm=stats[sid];rn=role(s);capacity=counts[sid]*THROUGHPUT[rn] if sid in counts else None
                source='Event queue + active service occupancy at local hour midpoint';loads.append({'id':sid,'name':s['name'],'demand':q,'capacity':capacity,'usage':q/capacity*100 if capacity else None,'queue':bq,'queue_start':startq,'warmup_backlog':warm,'wait':w,'p95_wait':pct,'equipment':counts.get(sid),'recommended_equipment':recs[sid]['recommended']})
            elif k in ('hall','holdroom'):
                dur=10 if k=='hall' else 45;data=[(sim.hall if k=='hall' else sim.gate).get(sid,[]) for sim in sims];occ=mean(sum(t-dur<a<=t for a in xs) for xs in data);q=mean(sum(t-30<=a<t+30 for a in xs) for xs in data);source='Rolling sampled arrivals; fixed dwell, excluded from journey'
            if k in area_targets and (q or occ):
                area,area_source=area_fn(s);need=occ*area_targets[k] if occ is not None else None;score=(min(100,100*area/need) if need else 100.) if area is not None and occ is not None else None;fac.append({'id':sid,'name':s['name'],'type':k,'occupancy':occ,'demand':q,'area':area,'required_area':need,'area_source':area_source,'occupancy_source':source,'score':score,'seats':seats,'required_seats':ceil(occ*.7) if k=='holdroom' and occ is not None else None})
            if sid in widths:
                conditions=[sim.condition(sid,t) for sim in sims];conditions=[x for x in conditions if x is not None];q=sum(flows.get(sid,{}).get(i,0) for i in range(int((t-30)//5),int((t+30)//5)));capacity=average([x['capacity'] for x in conditions]);loads.append({'id':sid,'name':s['name'],'demand':q,'capacity':capacity,'usage':q/capacity*100 if capacity else None,'width':average([x['width'] for x in conditions]),'width_source':widths[sid][1],'density':average([x['density'] for x in conditions]),'speed':average([x['speed'] for x in conditions]),'bottleneck_wait':None})
        good=[r for r in rows if r['score'] is not None];weighted=[r for r in good if r['demand']>0 and r['sample_count']>0];weight=sum(r['demand'] for r in weighted);j=average([r['score'] for r in good]);groups={k:[x['score'] for x in fac if x['type']==k and x['score'] is not None] for k in area_targets};sc=average([min(v) for v in groups.values() if v]);missing_groups=[k for k in ('hall','holdroom') if not groups[k]]
        if any(not r.get('room') and sum(r['demand'][hour*12:(hour+1)*12])>1e-6 for r in ready) and 'holdroom assignment' not in missing_groups:missing_groups.append('holdroom assignment')
        missing_reasons=[]
        if unassigned>1e-6:missing_reasons.append('Unassigned passenger demand')
        if len(good)!=len(rows):missing_reasons.append('Incomplete journey coverage')
        if any(x['score'] is None for x in fac):missing_reasons.append('Missing facility area or occupancy')
        if missing_groups:missing_reasons.append('Missing spatial groups: '+', '.join(missing_groups))
        if any(x.blocked for x in sims):missing_reasons.append('Unserved simulated passengers')
        incomplete=bool(missing_reasons)
        assumption_notes=[]
        if any(sources[i].startswith('Recommended') for i in sources):assumption_notes.append('Recommended equipment assumed')
        if any(a['exceeds_installed'] for a in equipment_assessment.values()):assumption_notes.append('Running count exceeds installed equipment')
        if any(r['demand']>0 and not r.get('sample_count') for r in rows):assumption_notes.append('Some route estimates use midpoint probes')
        if convergence and convergence[-1]>.05:assumption_notes.append('Congestion iteration not converged')
        partial=.6*j+.4*sc if j is not None and sc is not None and demand else None
        hours.append({'hour':hour,'demand':demand,'unassigned':unassigned,'coverage':[len(good),len(rows)],'geometry_coverage':[len(ready),len(rows)],'journey_score':j if demand else None,'weighted_journey_score':sum(r['score']*r['demand'] for r in weighted)/weight if weight else None,'comfort_score':sc if demand else None,'overall':partial if not incomplete else None,'partial_overall':partial,'missing_reasons':missing_reasons,'assumption_notes':assumption_notes,'status':'NOT_APPLICABLE' if not demand else 'PROVISIONAL_PARTIAL' if incomplete else 'PROVISIONAL','average_time':average([r['total_min'] for r in good]),'average_movement':average([r['effective_movement_min'] for r in good]),'average_base_movement':average([r['movement_min'] for r in good]),'average_circulation':average([r['circulation_min'] for r in good]),'average_processing':average([r['processing_min'] for r in good]),'average_distance':average([r['distance_m'] for r in rows if r['valid']]),'average_wait':average([r['queue_min'] for r in good]),'gates_exceeding':len({r['destination_id'] for r in good if r['total_min']>45}),'gate_count':len({r['destination_id'] for r in rows}),'routes':rows,'facilities':fac,'loads':loads,'missing_spatial_groups':missing_groups})
    return {'version':'0.9.7','route_geometry':{r['id']:{k:r.get(k) for k in ('path','route_polyline_xy_m','placements','valid','distance_method','explanation')} for r in rs},'parameters':p,'equipment_assessment':equipment_assessment,'travelator_placements':placements,'hours':hours,'daily_demand':sum(all_demand),'peak':max((h['demand'] for h in hours),default=0),'target':45.,'weights':{'journey':60,'comfort':40},'simulation':{'seeds':[9401,9402,9403],'replications':len(sims),'congestion_pass_relative_changes':convergence,'sampled_passengers':[x.total for x in sims],'completed_passengers':[x.done for x in sims],'blocked_passengers':[sum(x.blocked.values()) for x in sims],'unverified_spillover_nodes':uncertain,'daily_overload_nodes':[sid for sid in counts if sum(recs[sid]['intended_demand_by_hour'])>counts[sid]*recs[sid]['rate']*24+1e-6],'convergence_confirmed':convergence[-1]<.001 if convergence else False},'notes':['FIFO discrete-event admission and completion; three reproducible sampled design days (warm-up, assessed day, following day), then drain. Expected fractional demand rounded stochastically per route; report sample counts.','Airport-adapted linear v=1.1−0.40975ρ; stable branch, shared corridor FIFO admissions. Local flow iteratively estimated from actual segment arrival bins; convergence not guaranteed.','Queue spillover affects widths only with declared mapped queue geometry; otherwise uncertain. No full physical pedestrian simulation.','Fixed process durations 2/8.75/2/3 min, screening pipelines with 60/120 pax/h. Equipment defaults are recommendations where no actual quantity available.','No distance benchmark; 45 min journey target, 60/40 score. Internal process boundary and local width fallbacks are provisional.']}

_REC_CACHE={}
