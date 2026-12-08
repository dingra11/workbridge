import csv, hashlib, html, io, json, zipfile
from xml.etree.ElementTree import Element, SubElement, tostring
from .engine import repair_plan, canonical

def json_bytes(obj): return (json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def junit(report):
    findings=report['findings']; suite=Element('testsuite',name='workbridge-offline',tests=str(len(findings)),failures=str(sum(f['status']=='FAIL' for f in findings)),skipped=str(sum(f['status'] in ('UNKNOWN','UNSUPPORTED') for f in findings)))
    for f in findings:
        t=SubElement(suite,'testcase',name=f['rule_id'],classname='offline-model')
        if f['status']=='FAIL': SubElement(t,'failure',message=f['reason']).text=canonical(f['counterexample'])
        elif f['status']!='PASS': SubElement(t,'skipped',message=f['status']+': '+f['reason'])
    return tostring(suite,encoding='utf-8',xml_declaration=True)
def html_report(report):
    e=lambda x:html.escape(str(x if x is not None else '—'))
    rows=''.join(f'<tr><td>{e(f["id"])}</td><td>{e(f["title"])}</td><td>{e(f["status"])}</td><td>{e(f["reason"])}</td><td><pre>{e(json.dumps(f["counterexample"],indent=2)) if f["counterexample"] else "—"}</pre></td></tr>' for f in report['findings'])
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>WorkBridge evidence</title><style>body{{font:15px system-ui;margin:40px;color:#191d28;background:#f8f6f0;line-height:1.55;max-width:1440px;margin:36px auto;padding:0 28px}}table{{border-collapse:collapse;width:100%}}th,td{{padding:12px;border-bottom:1px solid #d8d7d1;text-align:left;vertical-align:top}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}}code{{overflow-wrap:anywhere}}h1{{font-size:36px}}.note{{background:#e7ebff;border-left:3px solid #244edb;padding:16px}}th{{background:#e7ebff;color:#172a68;font-size:12px;text-transform:uppercase;letter-spacing:.06em}}table{{background:white;border:1px solid #d8d7d1}}h1{{letter-spacing:-.055em;color:#191d28}}.brand{{color:#244edb;font-weight:750;font-size:12px;letter-spacing:.09em;text-transform:uppercase}}.wrap{{overflow:auto}}@media(max-width:700px){{body{{padding:0 12px;margin:20px auto}}table{{min-width:700px}}}}</style><div class="brand">WORKBRIDGE / OFFLINE ASSURANCE</div><h1>Migration evidence</h1><p>Scope: {e(report['scope'])} · <strong>{e(report['policy']['verdict'])}</strong></p><p class="note">Offline model results only. Not live evidence or a certification. {e(report['method'])}</p><p>Evaluated {report['coverage']['evaluated']} of {report['coverage']['total']} findings; {report['coverage']['cases']} generated cases.</p><p>Semantic hash: <code>{e(report['semantic_hash'])}</code></p><div class="wrap"><table><thead><tr><th>ID</th><th>Rule</th><th>Status</th><th>Reason</th><th>Counterexample</th></tr></thead><tbody>{rows}</tbody></table></div></html>'''.encode()
def csv_findings(report):
    buf=io.StringIO(); w=csv.writer(buf); w.writerow(['ID','Rule','Status','Critical','Reason','Source reference','Target reference'])
    def safe(x):
        x=str(x or ''); return "'"+x if x.lstrip().startswith(('=','+','-','@')) else x
    for f in report['findings']: w.writerow([safe(f[k]) for k in ('id','title','status','critical','reason','source_ref','target_ref')])
    return buf.getvalue().encode()
def artifacts(report):
    files={'report.json':json_bytes(report),'report.html':html_report(report),'junit.xml':junit(report),'findings.csv':csv_findings(report),'repair-plan.json':json_bytes(repair_plan(report))}
    files['manifest.json']=json_bytes({'schema_version':'1.0','engine_version':report['engine_version'],'evidence_kind':'offline-model','semantic_hash':report['semantic_hash'],'source_hash':report['source_hash'],'target_hash':report['target_hash'],'mapping_hash':report['mapping_hash'],'run_id':report.get('run_id'),'created_at':report.get('created_at'),'files':{n:hashlib.sha256(b).hexdigest() for n,b in files.items()},'notice':'Local evidence; inspect for confidential values before sharing. Checksums are not signatures.'})
    return files
def bundle(report):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        for name,data in artifacts(report).items(): z.writestr(name,data)
    return b.getvalue()
