import math
from copy import deepcopy
from app.queue_v094 import fifo,flow_state,DURATIONS,THROUGHPUT,B,CRITICAL_DENSITY
from app.scenario_v090 import evaluate,defaults
from tests.test_v090_scenario import model

def test_linear_speed_capacity():
    for q in (0,60,600,2500,5000,9000):
        rho,v,cap=flow_state(q,2)
        assert math.isclose(3600*2*rho*v,min(q,cap),abs_tol=1e-7)
        assert math.isclose(v,1.1-B*rho,abs_tol=1e-10)
        assert 0<=rho<=CRITICAL_DENSITY+1e-8
    assert flow_state(600,1)[1]<flow_state(600,2)[1]<1.1

def test_exact_fifo_burst_and_screening_pipeline():
    x=fifo([0]*10,4,20,3)
    assert [s-a for a,s,e in x]==[0]*4+[3]*4+[6]*2
    assert sum(s-a for a,s,e in x)/10==2.4
    x=fifo([0]*5,1,120,2)
    assert [s for a,s,e in x]==[0,.5,1,1.5,2]
    assert all(e-s==2 for a,s,e in x)
    assert fifo([0],0,20,3)==[]

def test_capacity_and_wait_monotonic_for_identical_arrivals():
    arrivals=[i/3 for i in range(180)]
    a=fifo(arrivals,20,THROUGHPUT['checkin'],8.75);b=fifo(arrivals,30,THROUGHPUT['checkin'],8.75)
    assert sum(s-t for t,s,e in a)>sum(s-t for t,s,e in b)
    assert sum(DURATIONS.values())==15.75
    x=fifo([1438,1439,1440],1,20,3);assert x[-1][1]==1444

def full_model():
    c=model();entry=deepcopy(c['spaces'][3]);entry.update(id='ENTRYSEC',name='ENTRYSEC',checkpoint_role='entry_screening',equipment_quantity=2)
    c['spaces'].append(entry);r=c['journeys'][0];r['path'].insert(1,'ENTRYSEC');r['checkpoint_ids'].insert(0,'ENTRYSEC');r['checkpoint_stages'].insert(0,'security');return c

def test_full_international_and_recommended_default():
    c=full_model();p=defaults(c);p['peak']=80;p['equipment'].pop('C');out=evaluate(c,p);r=out['hours'][8]['routes'][0]
    assert r['processing_min']==15.75
    assert math.isclose(r['total_min'],r['movement_min']+r['processing_min']+r['queue_min']+r['slowdown_min']+r['bottleneck_wait_min'])
    assert math.isclose(r['total_min'],sum(x['duration_min'] for x in r['segments']))
    assert r['sample_count']>0
    for x in r['breakdown']:assert math.isclose(x['elapsed_min'],x['arrival_min']+x['service_min']+x['wait_min'])
    a=out['equipment_assessment']['C'];assert a['running']==a['recommended'] and a['recommended']>=a['minimum'] and a['source'].startswith('Recommended')
    sim=out['simulation'];assert all(t==d+b for t,d,b in zip(sim['sampled_passengers'],sim['completed_passengers'],sim['blocked_passengers']))
    h=out['hours'][8]
    assert h['status']=='PROVISIONAL' and math.isclose(h['overall'],.6*h['journey_score']+.4*h['comfort_score'])
    assert 'Recommended equipment assumed' in h['assumption_notes']
    assert evaluate(c,p)['hours'][8]['average_time']==out['hours'][8]['average_time']

def test_required_counts_do_not_mask_downstream_demand():
    c=full_model();p=defaults(c);p['peak']=120;p['equipment']['C']=1;a=evaluate(c,p)
    assert a['equipment_assessment']['P']['minimum']>=6
    assert a['hours'][8]['routes'][0]['queue_min']>30
    p['equipment']['C']=a['equipment_assessment']['C']['recommended'];b=evaluate(c,p)
    assert b['hours'][8]['routes'][0]['queue_min']<a['hours'][8]['routes'][0]['queue_min']
