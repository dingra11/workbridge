import json
from importlib.resources import files
from .models import Snapshot, Mapping

def fixture(name):
    if name not in ('source','broken','corrected','clean_source','clean_target','mapping'): raise ValueError('Unknown fixture')
    return json.loads(files('workbridge').joinpath('fixtures',name+'.json').read_text())
def scenario(name='broken'):
    if name not in ('broken','corrected','clean'): raise ValueError('Unknown demo scenario')
    return Snapshot.model_validate(fixture('clean_source' if name=='clean' else 'source')), Snapshot.model_validate(fixture('clean_target' if name=='clean' else name)), Mapping.model_validate(fixture('mapping'))
