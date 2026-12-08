import json, os, sys
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4
import typer, yaml
from rich.console import Console
from rich.table import Table
from pydantic import ValidationError
from . import __version__
from .models import Snapshot, Mapping, Policy
from .engine import compare as evaluate_pair, repair_plan, policy_decision
from .fixtures import scenario, fixture
from .evidence import artifacts, json_bytes
app=typer.Typer(no_args_is_help=True,help='WorkBridge | Local migration behaviour assurance')
map_app=typer.Typer(); repair_app=typer.Typer(); app.add_typer(map_app,name='map'); app.add_typer(repair_app,name='repair')
console=Console(stderr=True)

def read(path):
    p=Path(path)
    if p.stat().st_size>5_000_000: raise ValueError('Input exceeds 5 MB')
    return json.loads(p.read_text(encoding='utf-8'))
def write(path,obj):
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(json_bytes(obj))
def conf(path):
    p=Path(path)
    if p.stat().st_size>100_000: raise ValueError('Config exceeds 100 KB')
    c=yaml.safe_load(p.read_text());
    if not isinstance(c,dict): raise ValueError('Config must be a mapping')
    return c

def pair(source,target,mapping):
    return Snapshot.model_validate(read(source)),Snapshot.model_validate(read(target)),Mapping.model_validate(read(mapping))
def report_run(s,t,m,p=None):
    return {**evaluate_pair(s,t,m,p),'run_id':str(uuid4()),'created_at':datetime.now(timezone.utc).isoformat()}
def display(r,as_json=False):
    if as_json: typer.echo(json.dumps(r,ensure_ascii=False)); return
    table=Table(title='WorkBridge • OFFLINE MODEL',show_lines=False); table.add_column('Status'); table.add_column('Rule'); table.add_column('Finding')
    colors={'PASS':'green','FAIL':'red','UNKNOWN':'yellow','UNSUPPORTED':'magenta'}
    for f in r['findings']: table.add_row(f'[{colors[f["status"]]}]{f["status"]}[/]',f['title'],f['reason'])
    console.print(table); c=r['coverage']; console.print(f"Evaluated {c['evaluated']}/{c['total']} findings • {c['cases']} scenarios • {r['policy']['verdict']}",markup=False); console.print('Not live evidence. Human cutover review required.')
def export(r,out,formats='html,json,junit'):
    out=Path(out); out.mkdir(parents=True,exist_ok=True); requested=set(formats.split(',')); allowed={'html','json','junit','csv','all'}
    if not requested<=allowed: raise ValueError('Supported formats: html,json,junit,csv,all')
    # Always export the complete evidence package so the manifest covers every file.
    for name,data in artifacts(r).items(): (out/name).write_bytes(data)
@app.callback(invoke_without_command=True)
def root(version:bool=typer.Option(False,'--version',is_eager=True)):
    if version: typer.echo(f'WorkBridge {__version__}'); raise typer.Exit()
@app.command()
def init(source:str='jira-dc',target:str='openproject',out:Path=Path('workbridge.yml')):
    if (source,target)!=('jira-dc','openproject'): raise ValueError('Only Jira DC → OpenProject is in scope')
    if out.exists(): raise ValueError('Config already exists')
    base=out.parent
    for n in ('source','broken','mapping'):
        p=base/(n+'.wb.json')
        if p.exists(): raise ValueError(f'Input already exists: {p}')
    for n in ('source','broken','mapping'): write(base/(n+'.wb.json'),fixture(n))
    out.write_text(yaml.safe_dump({'source':str(base/'source.wb.json'),'target':str(base/'broken.wb.json'),'mapping':str(base/'mapping.wb.json'),'evidence':'evidence'})); typer.echo(f'Created {out} and synthetic snapshots.')
@app.command()
def doctor():
    typer.echo(f'WorkBridge {__version__}\nPython {sys.version.split()[0]}\nOffline fixture adapter: ready\nLive platform observations: not implemented\nTelemetry: off\nDistribution: public CLI candidate; workspace not included')
@app.command()
def demo(scenario_name:str=typer.Option('broken','--scenario'),out:Path=Path('evidence'),as_json:bool=typer.Option(False,'--json'),gate:bool=typer.Option(False,'--gate')):
    name='broken' if scenario_name=='purchase-approval' else scenario_name
    r=report_run(*scenario(name)); export(r,out); display(r,as_json)
    if gate and r['policy']['verdict']=='BLOCKED': raise typer.Exit(2)
@app.command()
def scan(side:str=typer.Option(...),input_file:Path|None=typer.Option(None,'--input'),out:Path=typer.Option(...),config:Path=Path('workbridge.yml')):
    if side not in ('source','target'): raise ValueError('side must be source or target')
    data=Snapshot.model_validate(read(input_file or conf(config)[side])); expected='jira-dc' if side=='source' else 'openproject'
    if data.platform!=expected: raise ValueError('Wrong snapshot platform')
    write(out,data.model_dump(by_alias=True)); typer.echo(f'Validated local {data.provenance} snapshot; no network scan: {out}')
@map_app.command('import')
def map_import(file:Path,out:Path=Path('mapping.wb.json')):
    m=Mapping.model_validate(read(file)); write(out,m.model_dump()); typer.echo(f'Validated mapping: {out}; reviewed={m.reviewed}')
@app.command('compare')
def compare_cmd(source:Path=typer.Option(...),target:Path=typer.Option(...),mapping:Path=Path('mapping.wb.json'),out:Path=Path('evidence'),as_json:bool=typer.Option(False,'--json')):
    r=report_run(*pair(source,target,mapping)); export(r,out); display(r,as_json)
@app.command('test')
def test_cmd(mode:str='offline',config:Path=Path('workbridge.yml'),confirm_sandbox:bool=False,as_json:bool=typer.Option(False,'--json')):
    if mode!='offline': console.print('Live staging probes not implemented. No network or mutation performed.'); raise typer.Exit(4)
    c=conf(config); r=report_run(*pair(c['source'],c['target'],c['mapping'])); export(r,c.get('evidence','evidence')); display(r,as_json)
@repair_app.command('plan')
def repair(report:Path=Path('evidence/report.json'),dry_run:bool=typer.Option(True,'--dry-run'),out:Path=Path('evidence/repair-plan.json')):
    if not dry_run: raise ValueError('Only dry-run remediation is supported')
    write(out,repair_plan(read(report))); typer.echo(f'Review-only plan: {out}')
@app.command()
def verify(config:Path=Path('workbridge.yml'),policy:Path|None=None,as_json:bool=typer.Option(False,'--json')):
    c=conf(config); p=Policy.model_validate(conf(policy)) if policy else Policy(); r=report_run(*pair(c['source'],c['target'],c['mapping']),p); export(r,c.get('evidence','evidence')); display(r,as_json)
    if r['policy']['verdict']=='BLOCKED': raise typer.Exit(2)
@app.command()
def report(format:str='html,json,junit',out:Path=Path('evidence'),input_file:Path=typer.Option(Path('evidence/report.json'),'--input')):
    export(read(input_file),out,format); typer.echo(f'Evidence bundle written: {out}')
def main():
    try:
        result=app(standalone_mode=False)
        if isinstance(result,int): raise SystemExit(result)
    except typer.Exit as e: raise SystemExit(e.exit_code)
    except (ValueError, KeyError, ValidationError, yaml.YAMLError, FileNotFoundError, RecursionError) as e: console.print('Invalid configuration or input: '+type(e).__name__,markup=False); raise SystemExit(3)
    except OSError: console.print('Local runtime / I/O failure'); raise SystemExit(4)
    except Exception as e:
        if hasattr(e,"show") and hasattr(e,"exit_code"): e.show(); raise SystemExit(3)
        raise
if __name__=='__main__': main()
