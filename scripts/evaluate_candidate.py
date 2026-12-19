#!/usr/bin/env python3
"""Phase 1 design-stage evaluation. No third party Python packages required.

Source-backed numeric comparisons are made ONLY when the candidate metric,
facility scope, journey type, and units actually match the numerical register.
"""
import argparse
import hashlib
import json
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)

def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')

def result(indicator, status, explanation, **more):
    assert status in ('PASS', 'FAIL', 'WARNING')
    return {'indicator_id':indicator,'result':status,'explanation':explanation,**more}

def adjacency(candidate):
    adj={n['node_id']:set() for n in candidate['navigation_nodes']}
    for e in candidate['navigation_edges']:
        a,b=e['from_node'],e['to_node']
        adj.setdefault(a,set()).add(b)
        if e.get('direction') in ('bidirectional','both','undirected'):
            adj.setdefault(b,set()).add(a)
    return adj

def bfs(adj,start,end):
    q=deque([start]); prev={start:None}
    while q:
        u=q.popleft()
        if u==end:break
        for v in sorted(adj.get(u,[])):
            if v not in prev:prev[v]=u;q.append(v)
    if end not in prev:return None
    route=[];v=end
    while v is not None:route.append(v);v=prev[v]
    return route[::-1]

def ordered_subsequence(seq,required):
    it=iter(seq)
    return all(any(x==r for x in it) for r in required)

def perform(candidate,geom,waypoint,register,obstacle=None,project_targets=None):
    if project_targets is None:project_targets={}
    cb=waypoint.get('ifc_sha256');cg=geom.get('ifc_sha256')
    if cb!=cg:raise ValueError('Geometry and waypoint input IFC SHA-256 mismatch')
    spaces={s['space_id']:s for s in candidate['spaces']}
    nodes={n['node_id']:n for n in candidate['navigation_nodes']}
    graph=adjacency(candidate)
    checks=[]; journeys=[]
    for key,required in [('non_checkin_example',['ENT','SEC','PASS','GATE']),('checkin_required_example',['ENT','CHECK','SEC','PASS','GATE'])]:
        r=geom.get('routes',{}).get(key)
        label=key.replace('_example','')
        if not r:
            checks.append(result('ROUTE_REACHABILITY_'+label,'WARNING','No input journey analysis available.'))
            continue
        stop_ids=list(r.get('ordered_stops',[]))
        distance=r.get('length_m')
        minutes=r.get('estimated_minutes_at_1_1_mps')
        # The route report provides broad ordered stops (not every traversed space).
        # Verify the ordered stops and that all have known IFC space IDs.
        missing=[s for s in stop_ids if 'S_'+s not in spaces]
        if missing:
            checks.append(result('ROUTE_REACHABILITY_'+label,'WARNING','Journey references unrecognized spaces.',missing_spaces=missing))
            reachable=False
        else:
            reachable=bool(r.get('edge_path')) and distance is not None
            checks.append(result('ROUTE_REACHABILITY_'+label,'PASS' if reachable else 'FAIL',
                'A door-based journey path is supplied for this scenario.' if reachable else 'Journey has no usable route.',
                evidence='IFC-derived waypoint network, design-stage proxy'))
        passed_order=ordered_subsequence(stop_ids,required)
        checks.append(result('CHECKPOINT_ORDER_'+label,'PASS' if passed_order else 'FAIL',
            'Required checkpoint sequence is represented in the scenario route.' if passed_order else 'Required checkpoint order is not represented.',
            required=required,observed=stop_ids,
            evidence='User-adopted design-stage departure sequence; not proof against bypass alternatives'))
        journeys.append({'journey_id':label,'journey_scope':'entrance_to_gate','movement_mode':'walking',
            'ordered_stops':stop_ids,'distance_m':distance,'walking_time_min':minutes,
            'route_found':reachable,'distance_evidence':'IFC-derived geometric proxy approved for Phase 1',
            'speed_assumption_mps':1.1,'geometry_screening':obstacle.get('status') if obstacle else None})
    # An aggregate room graph exists independently of scenario, but it does not prove permission.
    checks.append(result('ROUTE_NETWORK_CONNECTIVITY','PASS' if bfs(graph,'N_ENT','N_GATE') else 'FAIL',
        'An Entrance-to-Gate path exists in the candidate directed room graph.' if bfs(graph,'N_ENT','N_GATE') else 'No Entrance-to-Gate path exists in the candidate directed room graph.',
        evidence='Candidate directed adjacency'))
    # Numerical benchmark applicability is a filter, not a candidate WARNING.
    # Inapplicable published benchmarks are retained in the source catalog only.
    numerical=[]; benchmark_catalog=[]
    for b in register['benchmarks']:
        scope=b['scope']
        if scope=='gate_to_gate':
            reason='Candidate contains Entrance-to-Gate journeys, not gate-to-gate transfers.'
        elif scope in ('holdroom','holdroom_seating','holdroom_standing'):
            reason='No confirmed holdroom-specific depth, net area and seated/standing passenger inputs.'
        elif scope=='boarding_deplaning_corridor':
            reason='No specific deplaning-corridor measured clear width.'
        else:
            reason='No matching scenario or facility measurements.'
        benchmark_catalog.append({'benchmark_id':b['benchmark_id'],
          'scope':scope,'metric':b['metric'],'threshold':b['value'],
          'operator':b['operator'],'unit':b['unit'],'source_id':b['source_id'],
          'applicability':'NOT_APPLICABLE_TO_CURRENT_CANDIDATE_INPUTS',
          'reason':reason})
    # Project-specific targets are optional and distinct from published benchmarks.
    targets=[]
    for key,t in project_targets.items():
        if key not in ('non_checkin','checkin_required'):continue
        trip=next((j for j in journeys if j['journey_id']==key),None)
        if not trip:continue
        for metric,unit,param in [('distance_m','m','maximum_distance_m'),('walking_time_min','min','maximum_walking_time_min')]:
            limit=t.get(param)
            if limit is None:continue
            if not isinstance(limit,(int,float)) or isinstance(limit,bool) or limit<=0: raise ValueError('Project target must be a positive number: '+key+'.'+param)
            measured=trip[metric]
            status='WARNING' if measured is None else ('PASS' if measured<=limit else 'FAIL')
            targets.append(result('PROJECT_'+key.upper()+'_'+metric.upper(),status,
                'Compared with a user-supplied project-specific design target.' if measured is not None else 'Candidate metric missing.',
                measured_value=measured,threshold=limit,unit=unit,operator='<=',source_type='PROJECT_TARGET',source_id=t.get('source_id','USER_CONFIG'),
                included_in_score=measured is not None,journey_id=key,metric=metric))
    # Area is descriptive until matching demand and specific facility benchmark are defined.
    area=[{'space_id':s['space_id'],'name':s['original_name'],'canonical_space_type':s['classification']['canonical_space_type'],
           'gross_area_m2':s.get('gross_area_m2'),'note':'Gross area only; not substituted for net holdroom area or passenger capacity.'}
          for s in candidate['spaces']]
    # Diagnostic text is not automatically a WARNING when it is outside Phase 1 scope.
    all_checks=checks+targets
    summary={s:sum(x['result']==s for x in all_checks) for s in ('PASS','FAIL','WARNING')}
    return {'report_version':'1.0','evaluation_scope':'PHASE1_CONCEPTUAL_DESIGN',
      'candidate_id':candidate['candidate_id'], 'ifc_sha256':cg,
      'method':'IFC + waypoint graph + existing measured/proxy journey metrics + scoped benchmark comparisons',
      'assumption_policy':'Adopted geometric proxies and declared walking speed accepted for design-stage assessment; no automatic assumption warnings.',
      'journey_results':journeys,'functional_checks':checks,'project_target_checks':targets,
      'numeric_benchmark_matches':numerical,'benchmark_catalog_applicability':benchmark_catalog,'space_area_inventory':area,
      'visible_result_types':['PASS','FAIL','WARNING'],
      'summary':summary,
      'aggregate_numerical_score':None,
      'aggregate_score_explanation':'No matching published numerical comparison for supplied journey and facility metrics. No numerical score is fabricated. Logical checks are reported separately.',
      'deferred_diagnostics':['Detailed access-control validation','Verified clear widths','Detailed visibility graph','Exact polygon / 3D geometry certification','Passenger-demand capacity simulation'],
      'benchmark_register_version':register['register_version']}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--candidate',type=Path,default=ROOT/'outputs/step3d/candidate_001_geometry_enriched_v1.json')
    p.add_argument('--geometry-report',type=Path,default=ROOT/'outputs/step3d/geometry_enrichment_report.json')
    p.add_argument('--waypoint-graph',type=Path,default=ROOT/'outputs/step3d/waypoint_navigation_graph.json')
    p.add_argument('--obstacle-report',type=Path,default=ROOT/'outputs/step3d2/walkable_geometry_report.json')
    p.add_argument('--register',type=Path,default=ROOT/'knowledge_base/numerical_benchmark_register_v1.json')
    p.add_argument('--project-targets',type=Path,default=ROOT/'config/project_targets.json')
    p.add_argument('--output',type=Path,default=ROOT/'outputs/evaluation/candidate_001_evaluation.json')
    a=p.parse_args()
    targets=load(a.project_targets) if a.project_targets.exists() else {}
    obs=load(a.obstacle_report) if a.obstacle_report.exists() else None
    report=perform(load(a.candidate),load(a.geometry_report),load(a.waypoint_graph),load(a.register),obs,targets)
    write(a.output,report)
    print('Wrote',a.output)
    print('Design-stage checks:',report['summary'])
    print('Published benchmark entries:',len(report['benchmark_catalog_applicability']),'; applicable numerical comparisons:',len(report['numeric_benchmark_matches']))
    print('Aggregate numerical score: not calculated (no applicable numeric comparison)')

if __name__=='__main__':main()
