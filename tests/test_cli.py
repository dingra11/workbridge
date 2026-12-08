import subprocess,sys
from pathlib import Path

def call(*args,cwd=None): return subprocess.run([sys.executable,'-m','workbridge.cli',*args],cwd=cwd,capture_output=True,text=True)
def test_cli_gate(tmp_path):
    assert call('--version').returncode==0
    assert call('demo','--scenario','broken','--gate','--out',str(tmp_path/'broken')).returncode==2
    assert call('demo','--scenario','clean','--gate','--out',str(tmp_path/'clean')).returncode==0
    assert call('demo','--scenario','not-real','--out',str(tmp_path/'invalid')).returncode==3
    assert call('test','--mode','staging').returncode==4
    assert call('init',cwd=tmp_path).returncode==0
    assert call('verify',cwd=tmp_path).returncode==2
    assert call('scan','--side','source','--out','checked.json',cwd=tmp_path).returncode==0
    assert (tmp_path/'checked.json').exists()
