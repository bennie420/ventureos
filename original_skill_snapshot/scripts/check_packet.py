#!/usr/bin/env python3
"""Structural acceptance checker for a generated Venture Launch Packet.
This cannot verify truth, source quality, completeness of analysis or consistency.
Exit 0: structural pass; exit 1: blocking structural failures.
"""
import argparse
import json
import re
from pathlib import Path

FILES = [
 '00_README.md','01_Executive_Brief.md','02_Opportunity_and_Validation.md',
 '03_Business_Model.md','04_Business_Plan.md','05_Product_and_UX_Blueprint.md',
 '06_Technical_Build_Packet.md','07_Market_and_Competition.md',
 '08_Monetization_and_Financials.md','09_Go_to_Market.md','10_Pitch_Deck.md',
 '11_Fundraising_and_Grants.md','12_Partnership_and_Contact_Map.md',
 '13_Outreach_Materials.md','14_Risk_and_Compliance.md','15_Execution_Roadmap.md',
 '16_AI_Agent_Instructions.md','appendices/A_Assumptions_and_Evidence.md',
 'appendices/B_Research_Gaps.md','appendices/C_Financial_Assumptions.md',
 'appendices/D_Decision_Log.md']
# Lightweight proxies, not proof of full substantive coverage.
KEYWORDS = {
 '00_README.md':['manifest','source','version','unresolved','quality'],
 '01_Executive_Brief.md':['problem','solution','risk','readiness','decision'],
 '02_Opportunity_and_Validation.md':['hypothesis','threshold','interview','pricing','experiment'],
 '03_Business_Model.md':['canvas','revenue','cost','scalability','defensibility'],
 '04_Business_Plan.md':['operations','team','financial','funding','milestones'],
 '05_Product_and_UX_Blueprint.md':['mvp','accessibility','acceptance','activation','retention'],
 '06_Technical_Build_Packet.md':['architecture','security','testing','authentication','deployment'],
 '07_Market_and_Competition.md':['tam','sam','som','competitor','formula'],
 '08_Monetization_and_Financials.md':['conservative','base','optimistic','margin','break-even','financial reconciliation status'],
 '09_Go_to_Market.md':['channel','pilot','launch','retention','threshold'],
 '10_Pitch_Deck.md':['problem','solution','funding','investor','slide'],
 '11_Fundraising_and_Grants.md':['grant','eligibility','runway','diligence','funding'],
 '12_Partnership_and_Contact_Map.md':['organization','contact','priority','partnership','confidence'],
 '13_Outreach_Materials.md':['pilot','investor','advisor','discovery','follow-up'],
 '14_Risk_and_Compliance.md':['likelihood','severity','mitigation','privacy','security'],
 '15_Execution_Roadmap.md':['milestone','dependency','acceptance','pivot','metric'],
 '16_AI_Agent_Instructions.md':['approval','test','scope','deployment','review'],
 'appendices/A_Assumptions_and_Evidence.md':['claim','classification','source','confidence','validation'],
 'appendices/B_Research_Gaps.md':['missing','method','priority','decision','source'],
 'appendices/C_Financial_Assumptions.md':['formula','scenario','assumption','range','uncertainty','reconciliation','pass','fail','unknown'],
 'appendices/D_Decision_Log.md':['decision','date','options','owner','review']}
META = ['project name','version','preparation date','confidentiality']

def check(root):
    errors=[]; warnings=[]; details={}
    for rel in FILES:
        path=root/rel
        if not path.is_file():
            errors.append(f'{rel}: missing file');continue
        text=path.read_text(encoding='utf-8-sig')
        low=text.lower()
        if not re.search(r'^#\s+\S+',text,re.M):errors.append(f'{rel}: missing document title')
        for label in META:
            if not re.search(r'(?im)^\s*(?:[-*]\s*)?(?:\*\*)?'+re.escape(label)+r'(?:\*\*)?\s*:',text):
                errors.append(f'{rel}: missing metadata field {label}')
        if len(text.strip())<350: errors.append(f'{rel}: insufficient substantive content (<350 chars)')
        missing=[word for word in KEYWORDS[rel] if word not in low]
        if missing: errors.append(f'{rel}: missing coverage indicators: {", ".join(missing)}')
        if not re.search(r'(?i)(https?://|source id|source:|sources|assumption|unknown)',text):
            warnings.append(f'{rel}: no obvious source/assumption traceability')
        details[rel]={'bytes':len(text.encode()),'missing_indicators':missing}
    readme=root/'00_README.md'
    if readme.is_file():
        txt=readme.read_text(encoding='utf-8-sig')
        for rel in FILES[1:]:
            if rel not in txt:errors.append(f'00_README.md: manifest missing {rel}')
    executive=root/'01_Executive_Brief.md'
    if executive.is_file():
        txt=executive.read_text(encoding='utf-8-sig')
        if '# Founder Decision Dashboard' not in txt:errors.append('01_Executive_Brief.md: missing exact Founder Decision Dashboard heading')
        for term in ['overall readiness','problem confidence','solution confidence','market confidence','monetization confidence','technical readiness','go-to-market readiness','funding readiness']:
            if term not in txt.lower():errors.append(f'01_Executive_Brief.md: dashboard missing {term}')
    return {'status':'BLOCKED' if errors else 'STRUCTURAL_PASS_MANUAL_REVIEW_REQUIRED',
            'required_files':len(FILES),'files_present':sum((root/f).is_file() for f in FILES),
            'errors':errors,'warnings':warnings,'details':details,
            'disclaimer':'Mechanical checks do not validate facts, citations, research freshness, math, or meaningful completeness. Manual acceptance is mandatory.'}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('packet_dir',type=Path)
    ap.add_argument('--report',type=Path)
    args=ap.parse_args()
    result=check(args.packet_dir)
    output=json.dumps(result,indent=2)
    if args.report:
        args.report.parent.mkdir(parents=True,exist_ok=True)
        args.report.write_text(output+'\n',encoding='utf-8')
    print(f"{result['status']}: {result['files_present']}/{result['required_files']} files; {len(result['errors'])} errors; {len(result['warnings'])} warnings")
    for e in result['errors'][:30]:print('ERROR:',e)
    if len(result['errors'])>30:print('... more errors in JSON report')
    raise SystemExit(1 if result['errors'] else 0)

if __name__=='__main__':main()
