#!/usr/bin/python3 -I
# SPDX-License-Identifier: GPL-2.0-only
"""Load only the reviewed 7.3.6 module on the original Dell daily profile."""
import os
from pathlib import Path
import subprocess as sp
import sys
import time

SYS = Path('/sys')
PARAM = SYS/'module/xps_ec_feed/parameters'
DT = SYS/'firmware/devicetree/base'
BUS = '/soc@0/geniqup@bc0000/i2c@b94000'
ADC = '/soc@0/arbiter@c400000/spmi@c42d000/pmic@0/adc@9000'
SRC = 'AF4731C3AF4C07618B82FAA'
MODULE = Path('/usr/local/lib/xps9345/cooling/xps_ec_feed.ko')


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def count(field):
    return int((PARAM/field).read_text())


def baseline():
    require(os.uname().release == '7.3.6-47-omarchy' and
            'xps.daily=1' in Path('/proc/cmdline').read_text().split() and
            (DT/'model').read_bytes() == b'Dell XPS 13 9345\0', 'wrong platform')
    for symbol, expected in [('i2c5', BUS), ('pmk8550_vadc', ADC)]:
        require((DT/'__symbols__'/symbol).read_bytes() == expected.encode()+b'\0',
                'unexpected device tree')
    for cpu in [0,4,8]:
        freq = SYS/f'devices/system/cpu/cpufreq/policy{cpu}/scaling_max_freq'
        require(0 < int(freq.read_text()) <= 2515200, 'CPU protection required')
    require(sp.check_output(['/usr/bin/modinfo','-F','srcversion',MODULE],
                            text=True).strip() == SRC, 'wrong driver version')


def readings():
    ec, = (SYS/'bus/i2c/drivers/xps-ec-feed').glob('*-003b')
    require((ec/'of_node').resolve() == DT/BUS[1:]/'embedded-controller@3b', 'wrong EC')
    adc, = [p for p in (SYS/'bus/iio/devices').glob('iio:device*')
            if (p/'of_node').resolve() == DT/ADC[1:]]
    origin = count('samples')
    maximum = 0
    for _ in range(10):
        values = list(map(int,(ec/'temperatures').read_text().split()))
        require(len(values) == 7 and all(0 < v < 100000 for v in values), 'invalid EC inputs')
        raw = [int((adc/f'in_temp{i}_input').read_text()) for i in [330,331,324,325,326,327,328]]
        maximum = max(maximum, max(abs(a-b) for a,b in zip(values,raw)))
        time.sleep(.2)
    require(maximum < 2000 and count('samples')-origin >= 10, 'sensor validation failed')
    print(f'Seven channels verified. Maximum difference {maximum} mC.')


def start():
    baseline()
    if not PARAM.exists():
        require((DT/BUS[1:]/'status').read_bytes() == b'disabled\0', 'bus already active')
        sp.run(['/usr/bin/insmod',MODULE,'report=0'],check=True)
    require((PARAM.parent/'srcversion').read_text().strip() == SRC, 'wrong loaded module')
    for _ in range(60):
        if count('samples') >= 3:
            break
        time.sleep(.1)
    errors = count('errors')
    readings()
    require(count('errors') == errors,'errors sampling board thermistors')
    start = count('reports')
    newly_enabled = (PARAM/'report').read_text().strip() != 'Y'
    try:
        if newly_enabled:
            (PARAM/'report').write_text('Y\n')
        time.sleep(3)
        done = count('reports') - start
        require(done >= 15 and count('errors') == errors, 'reports failed')
        print(f'{done} complete reports in three seconds. Controller accepted all writes.')
    except BaseException:
        if newly_enabled:
            (PARAM/'report').write_text('N\n')
        raise


if __name__ == '__main__':
    if sys.argv[1:] == ['start']:
        start()
    elif sys.argv[1:] == ['stop']:
        if PARAM.exists():
            (PARAM/'report').write_text('N\n')
    else:
        sys.exit('Use start or stop')
