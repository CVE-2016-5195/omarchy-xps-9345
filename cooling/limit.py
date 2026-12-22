#!/usr/bin/python3 -I
# SPDX-License-Identifier: GPL-2.0-only
"""XPS 9345 daily profile. Only change the three CPUFreq maximums."""
import signal
import socket
import os
import json
import time
from pathlib import Path

CPU = Path('/sys/devices/system/cpu/cpufreq')
THERMAL = Path('/sys/class/thermal')
SENSORS = ({f'cpu{i}-{j}-{end}-thermal' for i in range(3)
            for j in range(4) for end in ('top', 'btm')}
           | {f'cpuss{i}-{end}-thermal' for i in range(3) for end in ('top', 'btm')}
           | {f'gpuss-{i}-thermal' for i in range(8)}
           | {f'nsp{i}-thermal' for i in range(4)})
# Entry temperature, release temperature in mC, limit in kHz.
STEPS = [(0, 0, 2515200), (67000, 63000, 2188800), (69500, 66500, 1920000),
         (71200, 67500, 1670400), (73000, 68000, 1190400), (76000, 69000, 710400)]
COLD_SAMPLES = 20  # 5 seconds continuously cool to release ONE step


def gauges(root):
    paths = {}
    for d in root.glob('thermal_zone*'):
        name = (d/'type').read_text().strip()
        if name in SENSORS:
            if name in paths:
                raise ValueError('duplicate sensor ' + name)
            paths[name] = d/'temp'
    if set(paths) != SENSORS:
        raise ValueError('missing sensors ' + str(sorted(SENSORS - set(paths))))
    return paths


def hottest(paths):
    t, name = -1, ''
    for key, path in paths.items():
        value = int(path.read_text())
        if not 0 < value <= 150000:
            raise ValueError('invalid reading ' + key)
        if value > t:
            t, name = value, key
    return t, name


def step(tier, count, value):
    if value is None:
        return len(STEPS)-1, 0
    needed = max(i for i, (entry, _, _) in enumerate(STEPS) if value >= entry)
    if needed > tier:
        return needed, 0
    if tier and value <= STEPS[tier][1]:
        count += 1
        if count >= COLD_SAMPLES:
            return tier-1, 0
        return tier, count
    return tier, 0


class Policy:
    def __init__(self, path):
        self.path = path/'scaling_max_freq'
        if (path/'scaling_driver').read_text().strip() != 'scmi':
            raise ValueError('unexpected CPUFreq driver')
        freqs = set(map(int, (path/'scaling_available_frequencies').read_text().split()))
        if not all(f in freqs for _, _, f in STEPS):
            raise ValueError('unexpected CPU frequencies')
        self.original = self.last = int(self.path.read_text())
        if not 0 < self.original <= int((path/'cpuinfo_max_freq').read_text()):
            raise ValueError('invalid initial maximum')

    def limit(self, cap):
        actual = int(self.path.read_text())
        if actual != self.last:
            # Preserve a tighter setting installed independently.
            self.original = min(self.original, actual)
        wanted = min(self.original, cap)
        if actual != wanted:
            self.path.write_text(str(wanted)+'\n')
            # CPUFreq updates the policy on a separate kernel workqueue.
            deadline = time.monotonic() + .06
            while True:
                actual = int(self.path.read_text())
                if actual == wanted or time.monotonic() >= deadline:
                    break
                time.sleep(.002)
        if actual > wanted:
            raise OSError('CPU limit not applied on ' + str(self.path.parent))
        self.last = actual


def apply(policies, cap):
    errors = []
    for policy in policies:
        try:
            policy.limit(cap)
        except (ValueError, OSError) as exc:
            errors.append(str(exc))
    if errors:
        raise OSError(', '.join(errors))


def notify(text):
    if 'NOTIFY_SOCKET' in os.environ:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            address = os.environ['NOTIFY_SOCKET']
            sock.sendto(text.encode(), '\0'+address[1:] if address.startswith('@') else address)


def run():
    if (Path('/proc/device-tree/model').read_bytes() != b'Dell XPS 13 9345\0' or
            'xps.daily=1' not in Path('/proc/cmdline').read_text().split()):
        raise RuntimeError('requires Dell XPS 9345 daily profile')
    policies = [Policy(CPU/f'policy{cpu}') for cpu in (0, 4, 8)]
    # Keep the original bounds through watchdog restarts. A fresh service
    # start has an empty root-only runtime directory.
    state = Path('/run/xps-thermal/limits')
    if state.exists():
        bounds = json.loads(state.read_text())
        for policy, (original, last) in zip(policies, bounds, strict=True):
            if policy.last in (last, STEPS[-1][2]):
                policy.original = original
    saved = None
    stopping = False

    def stop(*unused):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    tier, count, last, paths, peak, ticks = 0, 0, None, None, 0, 0
    try:
        while not stopping:
            try:
                paths = paths or gauges(THERMAL)
                value, name = hottest(paths)
                peak = max(value, peak)
                desc = f'{name} {value/1000:.1f} C'
            except (OSError, ValueError) as exc:
                paths, value, desc = None, None, f'sensor fault {exc}'
            tier, count = step(tier, count, value)
            limit = STEPS[tier][2]
            apply(policies, limit)
            current = [(p.original, p.last) for p in policies]
            if current != saved:
                temp = state.with_suffix('.tmp')
                temp.write_text(json.dumps(current))
                temp.replace(state)
                saved = current
            status = f'{desc}, peak {peak/1000:.1f} C, CPU caps ' + ','.join(str(p.last) for p in policies)
            if (tier, value is None) != last:
                print(status, flush=True)
                last = tier, value is None
            if ticks % 4 == 0:
                notify(('READY=1\n' if not ticks else '')+'WATCHDOG=1\nSTATUS='+status)
            ticks += 1
            time.sleep(.25)
    except BaseException:
        apply(policies, STEPS[-1][2])
        raise
    # Clean operator stop only. Do not lift the cap during a hot or failed read.
    if paths and hottest(paths)[0] < STEPS[1][0]:
        apply(policies, 2**31-1)


if __name__ == '__main__':
    run()
