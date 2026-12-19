import json
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from evaluate_candidate import perform,load,ordered_subsequence

def fixtures():
    return [load(ROOT/p) for p in [
        'outputs/step3d/candidate_001_geometry_enriched_v1.json',
        'outputs/step3d/geometry_enrichment_report.json',
        'outputs/step3d/waypoint_navigation_graph.json',
        'knowledge_base/numerical_benchmark_register_v1.json']]

def run():
    c,g,w,b=fixtures()
    report=perform(c,g,w,b)
    assert len(report['journey_results'])==2
    assert len(report['benchmark_catalog_applicability'])==12
    assert len(report['numeric_benchmark_matches'])==0
    assert report['aggregate_numerical_score'] is None
    assert all(x['applicability']=='NOT_APPLICABLE_TO_CURRENT_CANDIDATE_INPUTS' for x in report['benchmark_catalog_applicability'])
    assert report['summary']['PASS']>=3
    assert report['summary']['FAIL']==0
    assert ordered_subsequence(['ENT','CHECK','SEC','PASS','GATE'],['ENT','CHECK','SEC','PASS','GATE'])
    assert not ordered_subsequence(['ENT','SEC','GATE'],['ENT','CHECK','SEC','GATE'])
    with_targets=perform(c,g,w,b,project_targets={'non_checkin':{'maximum_distance_m':120,'maximum_walking_time_min':1.0}})
    assert [x['result'] for x in with_targets['project_target_checks']]==['PASS','FAIL']
    # Gate-to-gate guidance must never be applied to entrance-to-gate.
    assert all(not x.get('included_in_score') for x in report['numeric_benchmark_matches'])
    # Geometry file fingerprint guard.
    bad=dict(w,ifc_sha256='wrong')
    try:perform(c,g,bad,b)
    except ValueError:pass
    else:raise AssertionError('IFC hash mismatch not rejected')
    print('7 evaluation assertions passed')
if __name__=='__main__':run()
