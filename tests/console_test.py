"""Rehearse the selection loop in a Linux PTY, using only fake hardware and data."""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from unittest.mock import patch
from contextlib import nullcontext, redirect_stderr
import io
import os
import pty
import select
import signal
import tempfile
import time
import chooser

assert __debug__
zone = ZoneInfo('Europe/Berlin')
built = datetime(2026,12,21,8,2,tzinfo=zone).timestamp()

def clock_test(keys, base, expected, message=None):
    with patch.object(chooser, 'controls', nullcontext), patch.object(chooser, 'key', side_effect=keys), \
         patch.object(time, 'time', return_value=0), patch.object(time, 'clock_settime') as setclock, \
         redirect_stderr(io.StringIO()) as display:
        assert chooser.clock(zone, base) == (expected is not None)
        if expected is None:
            setclock.assert_not_called()
        else:
            setclock.assert_called_once_with(time.CLOCK_REALTIME, expected)
        if message:
            assert message in display.getvalue()

clock_test(['enter'],built,built,'USB build time shown')
clock_test(['up','enter'],built,built+60)
clock_test(['right','down','enter','up','enter'],built,built,'too early')
clock_test(['esc'],built,None)
spring=datetime(2027,3,28,1,30,tzinfo=zone).timestamp()
clock_test(['left','up','enter','up','enter'],spring,spring+3600,'daylight saving')

def run(folder):
    # Only use the pre-authorization menu fragment. Never run the installer.
    code = Path('start').read_text()
    fragment = code[code.index('prepared=no'):code.index('phase="Running the Omarchy installer"')]
    assert '--setrw' not in fragment and '/dev/' not in fragment
    script = 'set -euo pipefail\n' + fragment + '\necho AUTHORIZED_SIMULATION\n'
    script = script.replace('python3 -B check.py ', 'python3 -B simulate.py ')
    script = script.replace('bash prepare', 'echo MOCK_PREFLIGHT').replace('bash rescue','exit 8')
    script = script.replace('systemctl --no-block reboot', 'exit 9').replace('sync;',':;')
    for name in ('check.py','chooser.py'):
        (folder/name).write_bytes(Path(name).read_bytes())
    (folder/'simulate.py').write_text("""
import check, time
from pathlib import Path
check.hardware=lambda: None
check.validate_config=lambda *a:'demo-unlock'
check.usb=Path('answers')
check.P=lambda p:Path(p.lstrip('/'))
time.time=lambda:0
time.clock_settime=lambda _,stamp: setattr(time,'time',lambda:stamp)
if 'confirm' in check.sys.argv:time.time=lambda:2000000000
check.main()
""")
    for name in ['answers','root','opt/xps','run']:
        (folder/name).mkdir(parents=True)
    (folder/'opt/xps/earliest').write_text(str(int(built)))
    (folder/'run/dell-ready').touch()
    (folder/'answers/user_configuration.json').write_text('{"timezone":"Europe/Berlin"}')
    (folder/'answers/user_credentials.json').write_text('{}')
    pid,fd=pty.fork()
    if pid==0:
        os.chdir(folder)
        os.execv('/bin/bash',['bash','-c',script])
    log=bytearray()
    def wait_for(needle):
        start=len(log)
        deadline=time.monotonic()+6
        while needle not in log[start:]:
            if time.monotonic()>deadline:
                raise TimeoutError(needle,log[-220:])
            if select.select([fd],[],[],0.1)[0]:
                log.extend(os.read(fd,16384))
    def send(chars,expected):
        os.write(fd,chars)
        wait_for(expected)
    def type_visible(data,next_prompt):
        # Assert terminal echo before Enter and removal before the next prompt.
        send(data,data)
        start=len(log)
        send(b'\r',next_prompt)
        transition=log[start:]
        assert transition.index(b'\x1b[2J\x1b[H\x1b[3J') < transition.index(next_prompt)
        assert data not in transition
    def verify():
        type_visible(b'demo-unlock',b'Repeat password    ')
        type_visible(b'demo-unlock',b'> Keep Windows')
    try:
        wait_for(b'Choose an action')
        send(b'\r',b'USB build time shown')
        send(b'\x1b',b'Set up Omarchy')
        send(b'\r',b'Local time')
        # Try the date from the photo. The picker ignores text and accepts arrows.
        send(b'2026-12-21 07:57\x1b[A',b'   03  ')
        send(b'\r',b'Disk password    ')
        send(b'\r',b'Resume setup')
        send(b'\r',b'Disk password    ')
        assert b'demo-unlock' not in log
        type_visible(b'demo-unlock',b'Repeat password    ')
        send(b'\r',b'Resume setup')
        send(b'\r',b'Disk password    ')
        type_visible(b'demo-unlock',b'Repeat password    ')
        type_visible(b'demo-unlocK',b'Disk password    ')
        assert b'The two entries differ' in log
        type_visible('other-Ã¤!'.encode(),b'Repeat password    ')
        type_visible('other-Ã¤!'.encode(),b'Disk password    ')
        assert b'does not match the USB' in log and b'> Keep Windows' not in log
        verify()
        send(b'\r',b'Resume setup')
        send(b'\r',b'Disk password    ')
        verify()
        send(b'\x1b[B',b'> Erase the entire')
        send(b'\x1b',b'Resume setup')
        send(b'\r',b'Disk password    ')
        verify()
        send(b'\x1bOB',b'> Erase the entire')
        send(b'\r',b'AUTHORIZED_SIMULATION')
        assert b'demo-unlock' not in log[log.rindex(b'> Keep Windows'):]
        assert log.count(b'MOCK_PREFLIGHT')==log.count(b'AUTHORIZED_SIMULATION')==1
        assert os.waitpid(pid,0)[1]==0
        pid=None
    finally:
        if pid:
            try:os.kill(pid,signal.SIGKILL)
            except ProcessLookupError:pass
            os.waitpid(pid,0)
        os.close(fd)

with tempfile.TemporaryDirectory() as t:
    run(Path(t))
print('PASS Linux PTY: date picker, DST, visible double entry, screen clearing, mismatches, back, default cancel, both arrow encodings and deliberate approval.')
