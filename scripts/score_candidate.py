#!/usr/bin/env python3
"""Compute transparent category coverage, benchmark-based index, and mandatory gate result.
Uses evaluation output; no geometry dependencies. Python standard library only.
"""
import argparse
import json
import math
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def write(path, obj):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')

def validate_policy(p):
    categories=p['categories']; weights=[c['weight'] for c in categories.values()]
    if any(not isinstance(w,(float,int)) or w<=0 for w in weights) or not math.isclose(sum(weights),1.0,abs_tol=1e-9):
        raise ValueError('Category weights must be positive and sum to 1')
    for k,c in categories.items():
        if not math.isclose(sum(c['metric_weights'].values()),1,abs_tol=1e-9): raise ValueError('Metric weights not normalized: '+k)
        if 'journey_weights' in c and not math.isclose(sum(c['journey_weights'].values()),1,abs_tol=1e-9):raise ValueError('Journey weights not normalized: '+k)

def normalize(value,limit,operator):
    if isinstance(value,bool) or isinstance(limit,bool) or not isinstance(value,(int,float)) or not isinstance(limit,(int,float)) or not math.isfinite(value) or not math.isfinite(limit) or value<0 or limit<=0:
        raise ValueError('Invalid numeric comparison')
    if operator=='<=': return min(100.0,100.0*limit/value) if value>0 else 100.0
    if operator=='>=': return min(100.0,100.0*value/limit)
    raise ValueError('Unsupported operator '+str(operator))

def calculate(evaluation,policy,facility_evaluation=None):
    if facility_evaluation is None: facility_evaluation={"assessments":[]}
    validate_policy(policy)
    gate_cfg=policy['hard_gates']; prefixes=tuple(gate_cfg['prefixes'])
    gate_checks=[c for c in evaluation['functional_checks'] if c['indicator_id'].startswith(prefixes)]
    gate_counts={k:sum(c['result']==k for c in gate_checks) for k in ('PASS','FAIL','WARNING')}
    gate_status='FAIL' if gate_counts['FAIL'] else ('WARNING' if gate_counts['WARNING'] or not gate_checks else 'PASS')
    by_journey={j['journey_id']:j for j in evaluation['journey_results']}
    # Only comparisons with provenance and matching journey/metric may contribute.
    numeric={}
    for r in evaluation.get('project_target_checks',[])+evaluation.get('numeric_benchmark_matches',[]):
        if r.get('result') not in ('PASS','FAIL'):continue
        if r.get('source_type') not in ('PROJECT_TARGET','PUBLISHED_BENCHMARK'):continue
        if not r.get('source_id'):continue
        if r.get('result')=='WARNING':continue
        metric=r.get('metric'); journey_id=r.get('journey_id')
        # Legacy project checks use an indicator name; locate only exact known tokens.
        if not metric:
            name=r['indicator_id']
            metric= 'walking_time_min' if name.endswith('_WALKING_TIME_MIN') else ('distance_m' if name.endswith('_DISTANCE_M') else None)
        if not journey_id:
            name=r['indicator_id']
            journey_id='checkin_required' if 'CHECKIN_REQUIRED' in name else ('non_checkin' if 'NON_CHECKIN' in name else None)
        if journey_id not in by_journey or metric not in ('distance_m','walking_time_min'):continue
        expected=by_journey[journey_id].get(metric)
        if expected is None or r.get('measured_value') is None or not math.isclose(expected,r['measured_value'],rel_tol=1e-9,abs_tol=1e-6):
            continue
        ident=(journey_id,metric)
        if ident in numeric:raise ValueError('Duplicate numeric comparison for '+repr(ident))
        numeric[ident]=r
    category_reports={}; contribution_sum=0.; overall_coverage=0.
    for name, cfg in policy['categories'].items():
        entries=[]; coverage=0.; weighted_points=0.
        if name=='journey_efficiency':
            for jid,jweight in cfg['journey_weights'].items():
                for metric,mweight in cfg['metric_weights'].items():
                    slot=jweight*mweight
                    r=numeric.get((jid,metric))
                    if r:
                        score=normalize(r['measured_value'],r['threshold'],r['operator'])
                        coverage+=slot; weighted_points+=slot*score
                        entries.append({'journey_id':jid,'metric':metric,'weight_in_category':slot,'result':r['result'],'value':r['measured_value'],'target':r['threshold'],'unit':r['unit'],'operator':r['operator'],'source_type':r['source_type'],'source_id':r['source_id'],'index':round(score,2)})
                    else:
                        entries.append({'journey_id':jid,'metric':metric,'weight_in_category':slot,'result':'WARNING','reason':'NO_APPLICABLE_NUMERIC_COMPARISON','index':None})
        else:
            for metric,mweight in cfg['metric_weights'].items():
                matched=[x for x in facility_evaluation.get('assessments',[]) if x['category']==name and x['metric']==metric and x['result'] in ('PASS','FAIL') and x.get('source_id')]
                if matched:
                    # Equal weight across explicitly supplied facilities for this metric; never infer missing facilities.
                    for x in matched:
                        slot=mweight/len(matched)
                        score=normalize(x['measured_value'],x['threshold'],x['operator'])
                        coverage+=slot;weighted_points+=slot*score
                        entries.append({'facility_id':x['facility_id'],'space_id':x['space_id'],'metric':metric,'weight_in_category':slot,'result':x['result'],'value':x['measured_value'],'target':x['threshold'],'unit':x['unit'],'operator':x['operator'],'source_type':x['source_type'],'source_id':x['source_id'],'index':round(score,2)})
                else:
                    entries.append({'metric':metric,'weight_in_category':mweight,'result':'WARNING','reason':'REQUIRED_FACILITY_MEASUREMENT_OR_MATCHED_BENCHMARK_MISSING','index':None})
        # Partial index is named explicitly and is never silently treated as full-category result.
        partial=round(weighted_points/coverage,2) if coverage>0 else None
        completed=math.isclose(coverage,1.0,abs_tol=1e-9)
        cat_score=partial if completed else None
        category_reports[name]={'label':cfg['label'],'weight':cfg['weight'],'coverage_fraction':round(coverage,6),'score':cat_score,'partial_index':partial if not completed else None,'result':'PASS' if completed and all(e['result']=='PASS' for e in entries) else ('FAIL' if completed else 'WARNING'),'indicators':entries}
        overall_coverage+=cfg['weight']*coverage
        contribution_sum+=cfg['weight']*weighted_points
    completed=all(c['score'] is not None for c in category_reports.values())
    possible=completed and overall_coverage>=policy['overall_score_policy']['minimum_category_coverage_fraction']-1e-9
    numeric_score=round(contribution_sum,2) if possible else None
    final_score=numeric_score if possible and gate_status=='PASS' else None
    visible='FAIL' if gate_status=='FAIL' or any(c['result']=='FAIL' for c in category_reports.values()) else ('PASS' if final_score is not None and all(c['result']=='PASS' for c in category_reports.values()) else 'WARNING')
    return {'scoring_version':policy['version'],'candidate_id':evaluation['candidate_id'],'evaluation_scope':evaluation['evaluation_scope'],'status':visible,'mandatory_gates':{'result':gate_status,'counts':gate_counts,'tested_checks':len(gate_checks),'note':'Only present checks evaluated; untested bypass/security permissions are not certified.'},'categories':category_reports,'numeric_coverage_fraction':round(overall_coverage,6),'numeric_score':numeric_score,'overall_score':final_score,'score_state':'COMPLETE' if final_score is not None else 'INCOMPLETE_COMPARABLE_COVERAGE_OR_GATE','reportable_metrics':{'journeys':evaluation['journey_results'],'functional_checks':evaluation['functional_checks']},'scoring_method':'Threshold-attainment index; researcher-defined category weights and normalized comparison indices.','assumptions':'Approved design-stage IFC-derived geometric proxies retained without automatic warning.','published_vs_project':'Published benchmarks applied only to matching journey/facility. Project targets are distinctly sourced.'}

def main():
    p=argparse.ArgumentParser();p.add_argument('--evaluation',type=Path,default=ROOT/'outputs/evaluation/candidate_001_evaluation.json');p.add_argument('--policy',type=Path,default=ROOT/'knowledge_base/scoring_methodology_v1.json');p.add_argument('--output',type=Path,default=ROOT/'outputs/scoring/candidate_001_scoring.json');p.add_argument('--facility-evaluation',type=Path,default=ROOT/'outputs/evaluation/candidate_001_facility_evaluation.json');args=p.parse_args()
    r=calculate(read(args.evaluation),read(args.policy),read(args.facility_evaluation) if args.facility_evaluation.exists() else None);write(args.output,r)
    print('Wrote',args.output)
    print('Mandatory gates:',r['mandatory_gates']['result'],'| comparable score coverage:',f"{r['numeric_coverage_fraction']:.1%}")
    print('Overall score:',r['overall_score'] if r['overall_score'] is not None else 'not calculated; see category coverage')
if __name__=='__main__':main()
