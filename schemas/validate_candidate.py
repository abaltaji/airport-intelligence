"""JSON Schema + semantic cross-reference and evidence validation.
Usage: python validate_candidate.py examples/candidate_valid.json
Requires: pip install jsonschema>=4.18
Exit code 0 = structurally valid (warnings possible), 1 = errors.
"""
import argparse, json, sys
from pathlib import Path
from jsonschema import Draft202012Validator

ROOT=Path(__file__).resolve().parent

def validate(candidate):
    schema=json.loads((ROOT/'candidate.schema.json').read_text())
    errors=[]; warnings=[]
    for e in Draft202012Validator(schema).iter_errors(candidate):
        errors.append('SCHEMA '+'.'.join(map(str,e.absolute_path))+': '+e.message)
    if errors:return errors,warnings
    def unique(records,key):
        seen=set()
        for r in records:
            if r[key] in seen:errors.append(f'DUPLICATE {key}: {r[key]}')
            seen.add(r[key])
        return seen
    levels=unique(candidate['levels'],'level_id')
    spaces=unique(candidate['spaces'],'space_id')
    nodes=unique(candidate['navigation_nodes'],'node_id')
    unique(candidate['navigation_edges'],'edge_id')
    unique(candidate['journey_scenarios'],'scenario_id')
    sources=unique(candidate['sources'],'source_id')
    node_by_id={n['node_id']:n for n in candidate['navigation_nodes']}
    for sp in candidate['spaces']:
        sid=sp['space_id']
        if sp['level_id'] not in levels:errors.append(f'SPACE {sid}: unknown level')
        if (sp.get('gross_area_m2') is not None and sp.get('usable_area_m2') is not None and sp['usable_area_m2']>sp['gross_area_m2']):errors.append(f'SPACE {sid}: usable area greater than gross area')
        classification=sp['classification']
        if classification['status'] in ('PROPOSED','NEEDS_REVIEW','UNKNOWN'):
            warnings.append(f'SPACE {sid}: functional classification {classification["status"]}; review before critical scoring')
        for k in ('gross_area_m2','usable_area_m2','seating_count'):
            if sp.get(k) is not None and k not in sp.get('measurements',{}):warnings.append(f'SPACE {sid}: evidence missing for {k}')
        check_evidence(sp,f'SPACE {sid}',sources,errors,warnings)
    for n in candidate['navigation_nodes']:
        if n['level_id'] not in levels:errors.append(f'NODE {n["node_id"]}: unknown level')
        if n['space_id'] is None and n['node_type']!='external':warnings.append(f'NODE {n["node_id"]}: no containing space')
        if n['space_id'] is not None and n['space_id'] not in spaces:errors.append(f'NODE {n["node_id"]}: unknown space {n["space_id"]}')
        if n['node_type']=='external' and n['space_id'] is not None:warnings.append(f'NODE {n["node_id"]}: external node has containing space')
        if n['geometry_status']=='MEASURED' and not n.get('coordinates_m'):warnings.append(f'NODE {n["node_id"]}: measured geometry lacks coordinates')
    for edge in candidate['navigation_edges']:
        eid=edge['edge_id']
        for field in ('from_node','to_node'):
            if edge[field] not in nodes:errors.append(f'EDGE {eid}: {field} references missing node {edge[field]}')
        if edge['from_node']==edge['to_node']:errors.append(f'EDGE {eid}: self-loop unsupported in v1.0')
        policy=edge['access_policy']; allowed=set(policy['allowed_profiles']);denied=set(policy.get('explicitly_denied_profiles',[]))
        if allowed & denied:errors.append(f'EDGE {eid}: same profiles simultaneously allowed and denied')
        if policy['permission_status']=='UNKNOWN':warnings.append(f'EDGE {eid}: access permission not verified')
        if edge.get('length_m') is None:warnings.append(f'EDGE {eid}: route distance not evaluable')
        if edge.get('effective_width_m') is None:warnings.append(f'EDGE {eid}: corridor capacity not evaluable')
        for field in ('length_m','effective_width_m','vertical_change_m'):
            if edge.get(field) is not None and field not in edge.get('measurements',{}):warnings.append(f'EDGE {eid}: evidence missing for {field}')
        modes={'moving_walkway':'moving_walkway','escalator':'escalator','elevator':'elevator','stairs':'stairs','ramp':'ramp','apm_ride':'apm','shuttle_ride':'shuttle'}
        expected=modes.get(edge['connection_type'])
        if expected and edge['movement_mode']!=expected:errors.append(f'EDGE {eid}: movement mode {edge["movement_mode"]} inconsistent with connection type')
        if edge['movement_mode'] in ('apm','shuttle') and not edge.get('conveyance'):warnings.append(f'EDGE {eid}: assisted movement time not evaluable without conveyance data')
        check_evidence(edge,f'EDGE {eid}',sources,errors,warnings)
    checkpoint_types={n.get('checkpoint_type') for n in candidate['navigation_nodes'] if n.get('checkpoint_type')}
    for sc in candidate['journey_scenarios']:
        sid=sc['scenario_id']
        for field in ('origin_node','destination_node'):
            if sc[field] not in nodes:errors.append(f'SCENARIO {sid}: missing {field} {sc[field]}')
        for step in sc['required_process_sequence']:
            if step not in checkpoint_types:warnings.append(f'SCENARIO {sid}: no checkpoint node tagged {step}; cannot validate checkpoint order')
        if sc.get('peak_demand_pax_per_hour') is None:warnings.append(f'SCENARIO {sid}: demand not available; demand-based capacity not evaluable')
    vis=candidate['visibility']
    if vis['status']=='NOT_VERIFIED' and vis.get('graph_ref'):errors.append('VISIBILITY: not verified but graph_ref is supplied')
    if vis['status']=='VERIFIED' and not vis.get('graph_ref'):errors.append('VISIBILITY: verified without graph_ref')
    if vis['wayfinding_assumption']!='NONE' and not vis.get('assumption_note'):errors.append('VISIBILITY: declared assumption requires explanation')
    return errors,warnings

def check_evidence(obj,label,sources,errors,warnings):
    for metric,evidence in obj.get('measurements',{}).items():
        status=evidence['status']; source=evidence.get('source_id')
        if source and source not in sources:errors.append(f'{label}: evidence {metric} unknown source {source}')
        if status in ('MEASURED','DOCUMENTED') and not source:warnings.append(f'{label}: {metric} claims {status} without source')
        if status in ('ESTIMATED','ASSUMED') and not evidence.get('method'):warnings.append(f'{label}: {metric} lacks estimation/assumption method')
        if status=='EXAMPLE_ONLY':warnings.append(f'{label}: {metric} is example-only; not eligible for scoring')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('candidate',type=Path);args=parser.parse_args()
    try:candidate=json.loads(args.candidate.read_text())
    except Exception as e:print('Unable to load JSON:',e);sys.exit(1)
    errors,warnings=validate(candidate)
    print(f'{args.candidate}: {len(errors)} error(s), {len(warnings)} warning(s)')
    for message in errors:print('ERROR:',message)
    for message in warnings:print('WARN:',message)
    sys.exit(1 if errors else 0)
