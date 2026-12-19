#!/usr/bin/env python3
"""Evaluate explicit facility metrics; no gross-to-net area substitution."""
import argparse,json,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def number(o,k,allow_zero=False):
 v=o.get(k)
 if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or (v<0 if allow_zero else v<=0):raise ValueError(f'{k} must be a finite {"nonnegative" if allow_zero else "positive"} number')
 return float(v)
def evaluate(candidate,inputs,register):
 spaces={s['space_id']:s for s in candidate['spaces']}
 bk={b['benchmark_id']:b for b in register['benchmarks']}
 assessments=[];seen=set()
 for f in inputs.get('holdrooms',[]):
  fid=f['facility_id'];sid=f['space_id']
  if fid in seen:raise ValueError('duplicate facility id: '+fid)
  seen.add(fid)
  if sid not in spaces:raise ValueError('Unknown IFC space '+sid)
  if f.get('facility_type')!='holdroom':raise ValueError('Holdroom must be explicitly categorized as holdroom')
  area=number(f,'net_usable_area_m2'); seated=number(f,'seated_passengers',True);standing=number(f,'standing_passengers',True)
  if seated+standing<=0:raise ValueError('Holdroom requires passengers')
  los=f['level_of_service']; suffix={'A':'A','B/C':'BC'}.get(los)
  if not suffix:raise ValueError('LOS must be A or B/C')
  ba=bk['HOLDROOM_SEATED_'+suffix];bb=bk['HOLDROOM_STANDING_'+suffix]
  required=seated*ba['value']+standing*bb['value']
  assessments.append({'facility_id':fid,'space_id':sid,'category':'spatial_adequacy','metric':'usable_area_per_passenger_m2','result':'PASS' if area+1e-9>=required else 'FAIL','measured_value':area,'threshold':required,'operator':'>=','unit':'m2','required_area_m2':round(required,4),'net_usable_area_m2':area,'seated_passengers':seated,'standing_passengers':standing,'level_of_service':los,'source_type':'PUBLISHED_BENCHMARK','source_id':ba['source_id'],'benchmark_ids':[ba['benchmark_id'],bb['benchmark_id']],'input_source':f.get('input_source','USER_DECLARED'),'explanation':'Net usable holdroom area compared with ACRP level-of-service seated and standing area allowances.'})
 for f in inputs.get('processing_facilities',[]):
  fid=f['facility_id'];sid=f['space_id']
  if fid in seen:raise ValueError('duplicate facility id: '+fid)
  seen.add(fid)
  if sid not in spaces:raise ValueError('Unknown IFC space '+sid)
  if f.get('facility_type') not in ('checkin','security_screening','immigration') :raise ValueError('Unsupported processing facility')
  demand=number(f,'peak_demand_passengers_per_hour');capacity=number(f,'service_capacity_passengers_per_hour')
  src=f.get('target_source_id')
  if not src:raise ValueError('Processing capacity comparison requires target_source_id')
  assessments.append({'facility_id':fid,'space_id':sid,'category':'processing_capacity','metric':'processing_capacity_passengers_per_hour','result':'PASS' if capacity>=demand else 'FAIL','measured_value':capacity,'threshold':demand,'operator':'>=','unit':'passengers/hour','utilization_fraction':round(demand/capacity,4),'peak_demand_passengers_per_hour':demand,'service_capacity_passengers_per_hour':capacity,'source_type':'PROJECT_TARGET','source_id':src,'input_source':f.get('input_source','USER_DECLARED'),'explanation':'Declared peak-hour processing capacity compared with declared peak-hour passenger demand; excludes stochastic queue simulation.'})
 return {'version':'1.0','candidate_id':candidate['candidate_id'],'source_ifc':'CANDIDATE_SPACE_IDS','scenario_label':inputs.get('scenario_label','CURRENT_CANDIDATE'),'assessments':assessments,'counts':{k:sum(x['result']==k for x in assessments) for k in ('PASS','FAIL','WARNING')},'notes':['Holdroom inputs use explicit net usable area, not IFC gross area.','Processing capacities and peak demands are project-supplied; no invented publication rates.']}
def main():
 p=argparse.ArgumentParser();p.add_argument('--candidate',type=Path,default=ROOT/'outputs/step3d/candidate_001_geometry_enriched_v1.json');p.add_argument('--inputs',type=Path,default=ROOT/'config/facility_inputs.json');p.add_argument('--register',type=Path,default=ROOT/'knowledge_base/numerical_benchmark_register_v1.json');p.add_argument('--output',type=Path,default=ROOT/'outputs/evaluation/candidate_001_facility_evaluation.json');a=p.parse_args()
 r=evaluate(load(a.candidate),load(a.inputs),load(a.register));a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(r,indent=2)+'\n');print('Facility comparisons:',len(r['assessments']),'->',a.output)
if __name__=='__main__':main()
