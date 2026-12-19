"""Check current canonical labels against the v1 vocabulary and contextual-review rules."""
import json, unicodedata, re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def normalize(v):
    return re.sub(r"[\s_\-]+", "", unicodedata.normalize("NFKC",v).casefold())
def run():
    candidate=json.loads((ROOT/'data/candidates/candidate_001_ifc_review_v1.json').read_text(encoding='utf8'))
    knowledge=json.loads((ROOT/'data/knowledge/space_vocabulary.json').read_text(encoding='utf8'))
    rows=[];warnings=[]
    aliases={normalize(a):canonical for canonical,vals in knowledge['aliases'].items() for a in vals}
    for sp in candidate['spaces']:
        classification=sp.get('classification',{})
        original=sp.get('original_name','')
        canonical=classification.get('canonical_space_type')
        alias_hit=aliases.get(normalize(original))
        row={'space_id':sp['space_id'],'original_name':original,'stored_type':canonical,'alias_dictionary_type':alias_hit,'status':classification.get('status')}
        if alias_hit and alias_hit!=canonical:
            warnings.append(f"{sp['space_id']}: dictionary maps {original!r} to {alias_hit}, stored as {canonical}")
        if classification.get('status')!='CONFIRMED':
            warnings.append(f"{sp['space_id']}: classification not independently confirmed")
        rows.append(row)
    report={'candidate_id':candidate['candidate_id'],'spaces_checked':len(rows),'dictionary_match_count':sum(bool(r['alias_dictionary_type']) for r in rows),'classification_warnings':warnings,'results':rows,'note':'Known aliases tested only; this does not establish general natural-language semantic accuracy or passenger permissions.'}
    output=ROOT/'reports/semantic_validation_report.json';output.parent.mkdir(exist_ok=True,parents=True)
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(f"Semantic audit: {len(rows)} spaces; {report['dictionary_match_count']} direct vocabulary hits; {len(warnings)} review warnings")
    print('Saved',output)
    return 0
if __name__=='__main__':raise SystemExit(run())
