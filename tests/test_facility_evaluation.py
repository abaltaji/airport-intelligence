"""Standard-library regression coverage for spatial/capacity benchmark scoring."""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from evaluate_facilities import evaluate
from score_candidate import calculate
candidate=json.loads((ROOT/'outputs/step3d/candidate_001_geometry_enriched_v1.json').read_text())
register=json.loads((ROOT/'knowledge_base/numerical_benchmark_register_v1.json').read_text())
actual=json.loads((ROOT/'outputs/evaluation/candidate_001_evaluation.json').read_text())
policy=json.loads((ROOT/'knowledge_base/scoring_methodology_v1.json').read_text())
def check_invalid(inp):
 try:evaluate(candidate,inp,register)
 except ValueError:return
 raise AssertionError('Expected a ValueError')
empty=evaluate(candidate,{'holdrooms':[],'processing_facilities':[]},register)
assert not empty['assessments']
base=calculate(actual,policy,empty)
assert base['overall_score'] is None and base['numeric_coverage_fraction']==0
example=json.loads((ROOT/'config/facility_inputs.demo.json').read_text())
res=evaluate(candidate,example,register)
assert len(res['assessments'])==2
assert all(r['result']=='FAIL' for r in res['assessments'])
assert res['assessments'][0]['source_type']=='PUBLISHED_BENCHMARK'
assert res['assessments'][1]['source_type']=='PROJECT_TARGET'
# correct capacity and area -> both pass; no numeric fabrication
example['holdrooms'][0]['net_usable_area_m2']=250
example['processing_facilities'][0]['service_capacity_passengers_per_hour']=900
ok=evaluate(candidate,example,register)
assert all(r['result']=='PASS' for r in ok['assessments'])
example['holdrooms'][0]['net_usable_area_m2']=candidate['spaces'][0].get('gross_area_m2',400)
del example['holdrooms'][0]['net_usable_area_m2']
check_invalid(example)
example=json.loads((ROOT/'config/facility_inputs.demo.json').read_text())
example['holdrooms'][0]['space_id']='S_MISSING';check_invalid(example)
example=json.loads((ROOT/'config/facility_inputs.demo.json').read_text())
example['processing_facilities'][0]['target_source_id']='';check_invalid(example)
example=json.loads((ROOT/'config/facility_inputs.demo.json').read_text())
example['holdrooms'][0]['net_usable_area_m2']=-5;check_invalid(example)
print('Facility evaluation tests passed (8 assertions/scenarios)')
