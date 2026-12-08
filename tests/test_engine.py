import json,hashlib,io,zipfile
from datetime import date
from xml.etree.ElementTree import fromstring
import pytest
from workbridge.fixtures import scenario
from workbridge.models import Mapping,Policy,Snapshot
from workbridge.engine import compare,evaluate,policy_decision,digest
from workbridge.evidence import artifacts,bundle

@pytest.mark.parametrize('name,counts,verdict',[('broken',(2,3,1,1),'BLOCKED'),('corrected',(5,0,1,1),'BLOCKED'),('clean',(5,0,0,0),'GO')])
def test_fixtures(name,counts,verdict):
    r=compare(*scenario(name)); assert tuple(r['counts'].values())==counts; assert r['policy']['verdict']==verdict; assert r['coverage']['cases']==192
    assert r['semantic_hash']==compare(*scenario(name))['semantic_hash']
def test_excess_access_and_boundary():
    r=compare(*scenario()); cases=[x for x in r['tests'] if x['rule_id']=='approval.purchase']
    assert any(x['roles']==['employee'] and x['expected']['decision']=='DENY' and x['actual']['decision']=='ALLOW' for x in cases)
    assert any(x['roles']==['manager'] and x['fields'].get('budget_cents')==1000000 and x['status']=='FAIL' for x in cases)
def test_unknown_and_three_valued():
    assert evaluate({'lt':{'field':'x','value':1}},[],{}) is None
    assert evaluate({'all':[{'role_in':['manager']},{'lt':{'field':'x','value':1}}]},[],{}) is False
    assert evaluate({'not':{'lt':{'field':'x','value':1}}},[],{}) is None
def test_unreviewed_and_extra_role_block():
    a,b,m=scenario('clean'); m.reviewed=False; assert compare(a,b,m)['policy']['verdict']=='BLOCKED'; m.reviewed=True; b.roles.append('admin'); assert compare(a,b,m)['policy']['verdict']=='BLOCKED'
def test_unknown_plugin_and_incomplete_metadata():
    a,b,m=scenario('clean'); a.complete=False; b.rules[0].guard={'groovy':'not executed'}; r=compare(a,b,m); assert r['counts']['UNSUPPORTED']==1 and r['counts']['UNKNOWN']>=1 and r['policy']['verdict']=='BLOCKED'
def test_effect_mismatch():
    a,b,m=scenario('clean'); b.rules[0].effects=[{'notify':'other'}]; r=compare(a,b,m); assert any(x['reason']=='Effect mismatch' for x in r['findings'])
def test_ambiguous_mapping_invalid():
    with pytest.raises(ValueError): Mapping(roles={'a':'b','c':'b'},reviewed=True)
def test_policy_exception_and_expiry():
    f={'id':'WB-a','critical':False,'status':'FAIL'}; p=Policy.model_validate({'exceptions':{'WB-a':{'approver':'Owner','justification':'Test','expires':'2027-01-01'}}})
    assert policy_decision([f],p,date(2026,12,1))['verdict']=='CONDITIONAL'; assert policy_decision([f],p,date(2027,2,1))['verdict']=='BLOCKED'; f['critical']=True; assert policy_decision([f],p,date(2026,12,1))['verdict']=='BLOCKED'
def test_manifest_and_junit():
    r=compare(*scenario()); files=artifacts(r); m=json.loads(files['manifest.json']); assert all(hashlib.sha256(files[k]).hexdigest()==v for k,v in m['files'].items()); root=fromstring(files['junit.xml']); assert root.attrib['failures']=='3' and root.attrib['skipped']=='2'; assert set(zipfile.ZipFile(io.BytesIO(bundle(r))).namelist())==set(files)
def test_report_escape():
    a,b,m=scenario('clean'); a.rules[0].title='<script>alert(1)</script>'; r=compare(a,b,m); assert b'<script>' not in artifacts(r)['report.html']
def test_structural_transition_and_target_only():
    a,b,m=scenario('clean'); b.rules[0].transition.to='declined'; extra=b.rules[1].model_copy(deep=True); extra.rule_id='other'; b.rules.append(extra); r=compare(a,b,m); assert r['counts']['FAIL']>=1 and r['counts']['UNKNOWN']>=1
