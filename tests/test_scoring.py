import copy
import json
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from score_candidate import calculate,normalize,read
from evaluate_candidate import perform

def run():
    p=read(ROOT/'knowledge_base/scoring_methodology_v1.json')
    e=read(ROOT/'outputs/evaluation/candidate_001_evaluation.json')
    r=calculate(e,p)
    assert r['mandatory_gates']['result']=='PASS'
    assert r['overall_score'] is None and r['numeric_coverage_fraction']==0
    assert all(c['result']=='WARNING' and c['score'] is None for c in r['categories'].values())
    assert normalize(118.825,150,'<=')==100
    assert round(normalize(200,150,'<='),2)==75
    assert normalize(2,4,'>=')==50
    assert normalize(0,150,'<=')==100
    for k in ['outputs/step3d/candidate_001_geometry_enriched_v1.json','outputs/step3d/geometry_enrichment_report.json','outputs/step3d/waypoint_navigation_graph.json','knowledge_base/numerical_benchmark_register_v1.json']:
        assert (ROOT/k).exists()
    c=read(ROOT/'outputs/step3d/candidate_001_geometry_enriched_v1.json')
    g=read(ROOT/'outputs/step3d/geometry_enrichment_report.json')
    w=read(ROOT/'outputs/step3d/waypoint_navigation_graph.json')
    b=read(ROOT/'knowledge_base/numerical_benchmark_register_v1.json')
    demo=read(ROOT/'config/project_targets.scoring_demo.json')
    evaluated=perform(c,g,w,b,project_targets=demo)
    d=calculate(evaluated,p)
    assert d['categories']['journey_efficiency']['score']==100.0
    assert d['categories']['journey_efficiency']['coverage_fraction']==1.0
    assert d['numeric_coverage_fraction']==0.45
    assert d['overall_score'] is None
    # Failing gate prevents overall score even with complete hypothetically available category scores
    bad=copy.deepcopy(evaluated);bad['functional_checks'][0]['result']='FAIL'
    assert calculate(bad,p)['mandatory_gates']['result']=='FAIL'
    # Changing published scope must not import irrelevant benchmark measurements
    assert not e['numeric_benchmark_matches']
    # Partial target coverage never becomes a full score
    limited=perform(c,g,w,b,project_targets={'non_checkin':{'maximum_distance_m':130,'source_id':'TEST'}})
    z=calculate(limited,p)
    assert z['categories']['journey_efficiency']['partial_index']==100.0
    assert z['categories']['journey_efficiency']['score'] is None
    # Different target makes explicit fail with proportionally lower index
    exceeded=perform(c,g,w,b,project_targets={'non_checkin':{'maximum_distance_m':100,'source_id':'TEST'}})
    x=calculate(exceeded,p)
    assert x['categories']['journey_efficiency']['indicators'][0]['result']=='FAIL'
    # Unsourced comparison should not count
    unsourced=copy.deepcopy(evaluated);unsourced['project_target_checks'][0]['source_id']=''
    assert calculate(unsourced,p)['categories']['journey_efficiency']['coverage_fraction']==0.75
    print('12 scoring tests passed')
if __name__=='__main__':run()
