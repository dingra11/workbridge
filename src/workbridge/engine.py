"""Deterministic bounded comparison. No plugins or external code are executed."""
import hashlib, itertools, json, math
from datetime import date
from .models import Snapshot, Mapping, Policy
from . import __version__
MAX_CASES = 384
MAX_RUN_CASES = 30000
MISSING = object()

def canonical(obj):
    if hasattr(obj,'model_dump'): obj = obj.model_dump(by_alias=True)
    return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)

def digest(obj): return hashlib.sha256(canonical(obj).encode()).hexdigest()
def stable(*parts): return digest(parts)[:16]
def scalar(x): return x is None or type(x) in (bool,str,int,float) and (not isinstance(x,float) or math.isfinite(x))
def equal(a,b): return type(a)==type(b) and a==b

def inspect_expr(expr, depth=0):
    """Return predicate validity and boundary inputs. Unknown primitives fail closed."""
    if depth>12 or not isinstance(expr,dict) or len(expr)!=1: raise ValueError('Unsupported predicate shape')
    op,v=next(iter(expr.items()))
    if op in ('all','any'):
        if not isinstance(v,list) or len(v)>20: raise ValueError('Invalid boolean operands')
        return [item for child in v for item in inspect_expr(child,depth+1)]
    if op=='not': return inspect_expr(v,depth+1)
    if op=='role_in':
        if not isinstance(v,list) or not v or len(v)>64 or not all(isinstance(x,str) for x in v): raise ValueError('Invalid roles')
        return [('role',x,None) for x in v]
    if op=='type_is':
        if not isinstance(v,dict) or set(v)!={'field','value'} or not isinstance(v['field'],str) or v['value'] not in ('integer','string','boolean','number'): raise ValueError('Invalid type constraint')
        return [('field',v['field'],{'integer':0,'string':'sample','boolean':True,'number':0.5}[v['value']]),('field',v['field'],None)]
    if op=='required':
        if not isinstance(v,str) or not v: raise ValueError('Invalid required field')
        return [('field',v,'sample'),('field',v,None)]
    if op not in ('eq','in','lt','le','gt','ge') or not isinstance(v,dict) or set(v)!={'field','value'} or not isinstance(v['field'],str) or not v['field']: raise ValueError('Unsupported predicate: '+str(op)[:60])
    field,x=v['field'],v['value']
    if op=='in':
        if not isinstance(x,list) or len(x)>30 or not all(scalar(i) for i in x): raise ValueError('Invalid membership')
        return [('field',field,i) for i in x]+[('field',field,'__other__')]
    if not scalar(x): raise ValueError('Invalid comparison value')
    if op in ('lt','le','gt','ge'):
        if type(x) not in (int,float) or abs(x)>10**15: raise ValueError('Numeric bound out of range')
        return [('field',field,i) for i in (x-1,x,x+1)]
    other=not x if type(x) is bool else (x+1 if type(x) in (int,float) else '__other__')
    if equal(other,x): other='__different__'
    return [('field',field,x),('field',field,other)]

def evaluate(expr,roles,fields):
    op,v=next(iter(expr.items()))
    if op in ('all','any'):
        vals=[evaluate(c,roles,fields) for c in v]
        if op=='all': return False if False in vals else None if None in vals else True
        return True if True in vals else None if None in vals else False
    if op=='not':
        x=evaluate(v,roles,fields); return None if x is None else not x
    if op=='role_in': return bool(set(v)&set(roles))
    if op=='type_is':
        a=fields.get(v['field'],MISSING); return type(a) in {'integer':(int,),'string':(str,),'boolean':(bool,),'number':(int,float)}[v['value']]
    if op=='required': return v in fields and fields[v] is not None and fields[v]!=''
    a=fields.get(v['field'],MISSING); b=v['value']
    if a is MISSING: return None
    if op=='eq': return equal(a,b)
    if op=='in': return any(equal(a,x) for x in b)
    if type(a) not in (int,float): return None
    return {'lt':lambda:a<b,'le':lambda:a<=b,'gt':lambda:a>b,'ge':lambda:a>=b}[op]()

def outcome(rule,roles,fields):
    g=evaluate(rule.guard,roles,fields)
    if g is None: return {'decision':'UNKNOWN','effects':[]}
    if not g: return {'decision':'DENY','effects':[]}
    if rule.validator is not None:
        v=evaluate(rule.validator,roles,fields)
        if v is None: return {'decision':'UNKNOWN','effects':[]}
        if not v: return {'decision':'DENY','effects':[]}
    return {'decision':'ALLOW','effects':rule.effects}

def rule_inputs(rule,known_roles):
    if rule.guard is None: raise ValueError('Guard metadata missing')
    inputs=inspect_expr(rule.guard)
    if rule.validator is not None: inputs+=inspect_expr(rule.validator)
    if any(v not in known_roles for kind,v,_ in inputs if kind=='role'): raise ValueError('Referenced role missing from inventory')
    for e in rule.effects:
        if len(e)!=1: raise ValueError('Unsupported effect')
        if 'notify' in e and isinstance(e['notify'],str): continue
        if 'set_field' in e and isinstance(e['set_field'],dict) and set(e['set_field'])=={'field','value'} and isinstance(e['set_field']['field'],str) and scalar(e['set_field']['value']): continue
        raise ValueError('Unsupported effect')
    return inputs

def cases_for(a,b,roles):
    values={}
    for k,f,v in a+b:
        if k=='field': values.setdefault(f,{})[canonical(v)]=v
    names=sorted(values)
    domains=[[MISSING]+[v for _,v in sorted(values[f].items())] for f in names]
    # Exhaustive role subsets for small inventories. Larger inventories are bounded and explicitly incomplete.
    roles=sorted(roles)
    combinations=[tuple()] + [(r,) for r in roles]
    complete=len(roles)<=8
    if complete: combinations=[x for n in range(len(roles)+1) for x in itertools.combinations(roles,n)]
    else: combinations+=list(itertools.islice(itertools.combinations(roles,2),MAX_CASES))
    total=len(combinations)*math.prod(len(x) for x in domains)
    complete=complete and total<=MAX_CASES
    # Interleave roles within each field tuple to preserve negative authorization cases.
    cases=[]
    for row in itertools.product(*domains):
        fields={k:v for k,v in zip(names,row) if v is not MISSING}
        for rs in combinations:
            cases.append((list(rs),fields))
            if len(cases)>=MAX_CASES: return cases,complete,total
    return cases,complete,total

def policy_decision(findings,policy=None,today=None):
    policy=policy or Policy(); today=today or date.today()
    blocking=[]; accepted=[]
    for f in findings:
        if f['status']=='PASS': continue
        exc=policy.exceptions.get(f['id'])
        valid=False
        if exc and not f['critical']:
            try: valid=date.fromisoformat(exc.expires)>=today and bool(exc.approver.strip() and exc.justification.strip())
            except ValueError: pass
        (accepted if valid else blocking).append(f['id'])
    return {'verdict':'BLOCKED' if blocking else 'CONDITIONAL' if accepted else 'GO','blocking':blocking,'accepted':accepted,'evaluated_on':today.isoformat(),'exceptions':policy.model_dump()['exceptions']}

def compare(source:Snapshot,target:Snapshot,mapping:Mapping|None=None,policy:Policy|None=None):
    mapping=mapping or Mapping(); findings=[]; tests=[]
    sr={r.rule_id:r for r in source.rules}; tr={r.rule_id:r for r in target.rules}
    def finding(key,title,status,reason,critical=True,a=None,b=None,case=None):
        f={'id':'WB-'+stable(source.scope,key),'rule_id':key,'title':title,'status':status,'critical':critical,'reason':reason,'source_ref':a.source_ref if a else None,'target_ref':b.source_ref if b else None,'counterexample':case,'evidence_kind':'offline-model'}
        f['remediation']= {'PASS':'No change needed for evaluated cases.','FAIL':'Review target configuration against the source rule. Apply approved corrections outside WorkBridge and retest.','UNKNOWN':'Obtain missing metadata or confirm mapping; rerun before cutover.','UNSUPPORTED':'Review the unsupported primitive with a platform specialist; do not approximate security controls.'}[status]
        findings.append(f); return f
    if source.platform!='jira-dc' or target.platform!='openproject': raise ValueError('Expected Jira DC source and OpenProject target')
    if source.scope!=target.scope: finding('@scope','Scope mismatch','UNKNOWN','Source and target scope differ.')
    if not source.complete or not target.complete or 'inventory-only' in (source.provenance,target.provenance): finding('@coverage','Incomplete snapshot','UNKNOWN','Required workflow/permission metadata has not been declared complete.')
    if not sr: finding('@empty','No baseline rules','UNKNOWN','No source business rules available.')
    if not mapping.reviewed: finding('@mapping','Mapping not reviewed','UNKNOWN','Confirm logical identity mapping before cutover.')
    def resolve(old,new,explicit,kind):
        result={a:explicit.get(a,a) for a in old if explicit.get(a,a) in new}
        bad=set(explicit)-set(old) or set(explicit.values())-set(new) or len(set(result.values()))!=len(result)
        if bad or set(old)-set(result) or set(new)-set(result.values()):
            finding('@'+kind,kind.capitalize()+' mapping gaps','UNKNOWN','Unmapped, extra, invalid or ambiguous IDs; explicit one-to-one review required.')
        return result,not bad and set(old)==set(result) and set(new)==set(result.values())
    rolemap,roles_ok=resolve(source.roles,target.roles,mapping.roles,'roles')
    statemap,states_ok=resolve(source.states,target.states,mapping.states,'states')
    rulemap={k:mapping.rules.get(k,k) for k in sr}
    if set(mapping.rules)-set(sr) or set(mapping.rules.values())-set(tr) or len(set(rulemap.values()))!=len(rulemap):
        finding('@rules','Rule mapping invalid','UNKNOWN','Rule mapping contains missing or ambiguous IDs.')
        rulemap={}
    used=set()
    for key,a in sorted(sr.items()):
        b=tr.get(rulemap.get(key)); critical=a.critical or (b.critical if b else False)
        if b: used.add(b.rule_id)
        if a.support=='unsupported' or (b and b.support=='unsupported'):
            finding(key,a.title,'UNSUPPORTED',a.reason or (b.reason if b else '') or 'Opaque or unsupported semantics.',critical,a,b); continue
        if a.support=='unknown' or (b and b.support=='unknown') or not b or not roles_ok or not mapping.reviewed:
            finding(key,a.title,'UNKNOWN', 'Required metadata or confirmed target mapping is missing.',critical,a,b); continue
        if a.kind!=b.kind or a.action!=b.action or a.resource!=b.resource:
            finding(key,a.title,'FAIL','Rule kind, action or logical resource differs.',critical,a,b); continue
        if a.kind=='transition' or a.transition or b.transition:
            if not states_ok or not a.transition or not b.transition or a.transition.from_state not in statemap or a.transition.to not in statemap:
                finding(key,a.title,'UNKNOWN','Transition metadata or state mapping missing.',critical,a,b); continue
            if (statemap[a.transition.from_state],statemap[a.transition.to])!=(b.transition.from_state,b.transition.to):
                finding(key,a.title,'FAIL','Mapped transition endpoints differ.',critical,a,b); continue
        if a.kind=='plugin' or b.kind=='plugin':
            finding(key,a.title,'UNSUPPORTED','Plugin semantics are not interpreted.',critical,a,b); continue
        if a.guard is None or b.guard is None:
            finding(key,a.title,'UNKNOWN','Guard metadata missing.',critical,a,b); continue
        try: ai=rule_inputs(a,source.roles); bi=rule_inputs(b,target.roles)
        except ValueError as e:
            finding(key,a.title,'UNSUPPORTED',str(e),critical,a,b); continue
        if len(tests)+MAX_CASES>MAX_RUN_CASES:
            finding(key,a.title,"UNKNOWN","Run scenario budget exhausted; narrow the declared scope.",critical,a,b); continue
        cases,complete,total=cases_for(ai,bi,source.roles)
        bad=None; unknown=None
        for roles,fields in cases:
            x=outcome(a,roles,fields); y=outcome(b,[rolemap[r] for r in roles],fields)
            status='UNKNOWN' if 'UNKNOWN' in (x['decision'],y['decision']) else 'PASS' if canonical(x)==canonical(y) else 'FAIL'
            reason='Equivalent sampled outcome' if status=='PASS' else 'Missing value or unresolved predicate' if status=='UNKNOWN' else 'Excess access' if x['decision']=='DENY' and y['decision']=='ALLOW' else 'Lost access' if x['decision']=='ALLOW' and y['decision']=='DENY' else 'Effect mismatch'
            case={'id':'TC-'+stable(key,roles,fields),'rule_id':key,'roles':roles,'fields':fields,'expected':x,'actual':y,'status':status,'reason':reason,'evidence_kind':'offline-model'}
            tests.append(case)
            if status=='FAIL' and bad is None: bad=case
            if status=='UNKNOWN' and unknown is None: unknown=case
        if bad: finding(key,a.title,'FAIL',bad['reason'],critical,a,b,bad)
        elif unknown or not complete: finding(key,a.title,'UNKNOWN','Unresolved sampled case or scenario budget exceeded.',critical,a,b,unknown)
        else: finding(key,a.title,'PASS',f'{len(cases)} bounded cases matched (not live proof).',critical,a,b)
    for key,b in sorted(tr.items()):
        if key not in used: finding('@target:'+key,b.title,'UNKNOWN','Unmapped target-only rule; review for unintended access.',True,None,b)
    counts={s:sum(f['status']==s for f in findings) for s in ('PASS','FAIL','UNKNOWN','UNSUPPORTED')}
    semantic={'schema_version':'1.0','engine_version':__version__,'evidence_kind':'offline-model','scope':source.scope,'source_hash':digest(source),'target_hash':digest(target),'mapping_hash':digest(mapping),'provenance':[source.provenance,target.provenance],'findings':findings,'tests':tests,'counts':counts,'coverage':{'evaluated':counts['PASS']+counts['FAIL'],'total':len(findings),'cases':len(tests)},'method':f'Deterministic role subsets and predicate boundary samples; maximum {MAX_CASES} cases per rule; no live observation or equivalence proof.'}
    return {**semantic,'semantic_hash':digest(semantic),'policy':policy_decision(findings,policy)}

def repair_plan(report):
    return {'dry_run':True,'apply_supported':False,'preconditions':{k:report[k] for k in ('source_hash','target_hash','mapping_hash','semantic_hash')},'changes':[{'finding_id':f['id'],'rule_id':f['rule_id'],'priority':'critical' if f['critical'] else 'normal','source_ref':f['source_ref'],'target_ref':f['target_ref'],'instruction':f['remediation'],'counterexample':f['counterexample'],'requires':'Authorized target administrator; staging validation; manual review'} for f in report['findings'] if f['status']!='PASS']}
