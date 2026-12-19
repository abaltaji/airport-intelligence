import math
from app.circulation_v093 import speed,flow_state,profile,segment_delay,MAX_FLOW,CRITICAL_DENSITY
from app.scenario_v090 import evaluate,defaults
from tests.test_v090_scenario import model

def test_speed_density_and_capacity():
    assert speed(0)==1.1 and speed(5.4)==0
    assert 0<speed(2)<speed(1)<speed(.5)<1.1
    for q in (0,600,2000,3500):
        rho,v,cap=flow_state(q,1.0)
        assert math.isclose(3600*rho*v,min(q,cap),abs_tol=1e-7)
    assert 1.6<CRITICAL_DENSITY<1.9
    assert 3500<MAX_FLOW*3600<3800

def test_bottleneck_queue_carryover_and_clearance():
    cap=flow_state(0,1)[2];bins=[cap/12*2,cap/12*2,0,0,0]
    a=profile(bins,1,5)
    assert a[0]['bottleneck_wait']>0
    assert a[1]['queue_start']>0
    assert a[2]['queue_start']>0
    assert a[4]['queue_start']==0
    assert a[4]['bottleneck_wait']==0
    assert a[0]['speed']==a[1]['speed']>0

def test_length_and_assistance():
    c=profile([250],1,1)[0];d,w=segment_delay(66,0,c)
    assert d>0 and w==0
    assert math.isclose(segment_delay(132,0,c)[0],2*d)
    assert segment_delay(66,1,c)[0]<d
    assert segment_delay(0,0,c)==(0,0)

def test_live_congestion_and_time_conservation():
    c=model();next(s for s in c['spaces'] if s['id']=='R')['clear_width_m']=.4
    p=defaults(c);p['peak']=1300
    out=evaluate(c,p);low=out['hours'][3]['routes'][0];high=out['hours'][8]['routes'][0];h=out['hours'][8]
    assert high['circulation_min']>low['circulation_min']
    assert high['effective_movement_min']>low['effective_movement_min']
    assert math.isclose(high['total_min'],sum(x['duration_min'] for x in high['segments']))
    assert math.isclose(high['total_min'],high['effective_movement_min']+high['processing_min']+high['queue_min'])
    assert math.isclose(h['average_movement'],high['effective_movement_min'])
    d=next(x for x in high['space_delays'] if x['id']=='R');assert d['distance_m']<=high['distance_m'] and d['speed']<1.1
    assert math.isclose(d['circulation_min'],d['slowdown_min']+d['bottleneck_wait_min'])
