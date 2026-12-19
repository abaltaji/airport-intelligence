"""Rebuild dashboard/index.html from current JSON reports (no third-party packages)."""
from pathlib import Path
import json

ROOT=Path(__file__).resolve().parents[1]
HTML=ROOT/'dashboard'/'index.html'
DATA={
'actual':'outputs/scoring/candidate_001_scoring.json',
'demo':'outputs/scoring/candidate_001_demo_scoring.json',
'evaluation':'outputs/evaluation/candidate_001_evaluation.json',
'facility_actual':'outputs/evaluation/candidate_001_facility_evaluation.json',
'facility_demo':'outputs/evaluation/candidate_001_demo_facility_evaluation.json',
'graph':'outputs/step3d/waypoint_navigation_graph.json',
'connections':'reports/door_space_connections.json',
'benchmarks':'knowledge_base/numerical_benchmark_register_v1.json'}
START='const DATA='
END='; let mode='

def main():
    text=HTML.read_text(encoding='utf-8')
    begin=text.index(START)+len(START)
    end=text.index(END,begin)
    payload={key:json.loads((ROOT/path).read_text(encoding='utf-8')) for key,path in DATA.items()}
    encoded=json.dumps(payload,ensure_ascii=False,separators=(',',':')).replace('</','<\\/')
    HTML.write_text(text[:begin]+encoded+text[end:],encoding='utf-8')
    print('Dashboard updated:',HTML)

if __name__=='__main__':main()
