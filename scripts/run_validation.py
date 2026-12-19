"""Run data validation and semantic review, then optional IFC/TopologicPy smoke test."""
import argparse, subprocess, sys, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def run(cmd):
    print('\n$', ' '.join(map(str,cmd)),flush=True)
    return subprocess.run([str(v) for v in cmd],cwd=ROOT).returncode
def main():
    a=argparse.ArgumentParser();a.add_argument('--with-libraries',action='store_true',help='Run IfcOpenShell + TopologicPy smoke test (requires pip installs)');opts=a.parse_args()
    status=[]
    status.append(('candidate_schema_and_references',run([sys.executable,'schemas/validate_candidate.py','data/candidates/candidate_001_ifc_review_v1.json'])))
    status.append(('space_semantics',run([sys.executable,'scripts/validate_semantics.py'])))
    if opts.with_libraries:
        status.append(('ifcopenshell_and_topologicpy',run([sys.executable,'scripts/validate_environment.py','data/inputs/departure_test.ifc'])))
    report={'checks':{label:'PASS' if code==0 else 'FAIL' for label,code in status},'limitations':['Passing schema validation does not certify geometric connectivity or passenger permissions.','Library smoke test does not verify collision-free walking routes, distances, widths, or accessibility.','Original v0.7.1 navigation script is provisional and separately executable.']}
    (ROOT/'reports/validation_summary.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print('\nSUMMARY:',report['checks'])
    return 1 if any(code for _,code in status) else 0
if __name__=='__main__':raise SystemExit(main())
