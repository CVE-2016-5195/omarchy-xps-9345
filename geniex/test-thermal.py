# SPDX-License-Identifier: GPL-2.0-only
"""Non-heating tests. All elevated temperatures are simulated."""
import contextlib,io,os,runpy,subprocess as sp,tempfile
from pathlib import Path
from unittest.mock import patch,Mock
base=Path(__file__).resolve().parent
th=runpy.run_path(str(base/'thermal.py'))
g=th['monitor'].__globals__
def reject(fn,*args):
    try:fn(*args)
    except (RuntimeError,ValueError,OSError):return
    raise AssertionError('Expected refusal')
with tempfile.TemporaryDirectory() as t:
    root=Path(t)
    for i,name in enumerate(sorted(th['SENSORS'])):
        z=root/('thermal_zone'+str(i))
        z.mkdir()
        (z/'type').write_text(name)
        (z/'temp').write_text('39000')
    paths=th['find_sensors'](root)
    assert len(paths)==42
    hot=paths['cpu1-3-btm-thermal']
    with patch.dict(g,find_sensors=lambda:paths):
        assert th['cool_enough']()==39000
        for temp in ('60000','115000','-1','0','nan'):
            hot.write_text(temp)
            reject(th['cool_enough'])
        hot.unlink()
        reject(th['cool_enough'])
    hot.with_name('type').write_text('missing')
    reject(th['find_sensors'],root)
    for v in ('max 20000','37000 20000','20000 50000'):
        (root/'cpu.max').write_text(v)
        reject(th['quota_ok'],root,180)
    (root/'cpu.max').write_text('36000 20000')
    th['quota_ok'](root,180)
print('Cold startup, 42 sensors, hot startup, missing/invalid sensors and CPU limits passed.')
target=th['target']
assert [target(180,x) for x in (39000,67999,68000,77999,78000)]==[180,180,60,60,20]
assert [target(60,x) for x in (58000,58001,69000,78000)]==[180,60,60,20]
assert target(20,30000)==20
def simulate(samples,expected,closed):
    child=Mock()
    child.poll.side_effect=[None]*len(samples)+[0]
    child.wait.return_value=0
    events=[]
    readings=[(x,'cpu1-3-btm-thermal') if type(x)==int else x for x in samples]
    with patch.dict(g,hottest=Mock(side_effect=readings),change=lambda grp,v:events.append(v),quota_ok=lambda *a:None),patch.object(g['select'],'select',return_value=([],[],[])),patch.object(g['time'],'sleep',return_value=None),contextlib.redirect_stderr(io.StringIO()):
        assert th['monitor'](child,'server',None,None)==0
    assert events==expected and child.stdin.close.call_count==closed
    child.terminate.assert_not_called()
    child.kill.assert_not_called()
simulate([35000,69000,61000,57000],[60,180],0)
simulate([68000,78100,78000,30000],[60,20],1)
simulate([40000,OSError('Unavailable'),40000],[20],1)
print('Hysteresis, emergency reduction, missing sensor and single graceful shutdown passed. No worker killed.')

for kind in ('terminal','server'):
    cmd=th['wrap'](['/usr/bin/bwrap','--unshare-net'],kind)
    assert '--property=CPUQuota=180%' in cmd
    assert '--property=CPUQuotaPeriodSec=20ms' in cmd
    assert '--scope' in cmd and '--user' in cmd
    assert cmd[-2:]==['/usr/bin/bwrap','--unshare-net']
reject(th['wrap'],['/usr/bin/false'],'server')
print('Workload scope configuration passed. No device or model access.')
