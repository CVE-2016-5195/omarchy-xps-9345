#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
import runpy
import tempfile
from pathlib import Path
import unittest

m = runpy.run_path(str(Path(__file__).with_name('limit.py')))
step = m['step']


class Tests(unittest.TestCase):
    def test_hot(self):
        for value, tier in [(50000,0),(66999,0),(67000,1),(69500,2),(71200,3),(73000,4),(76000,5),(115000,5),(None,5)]:
            self.assertEqual(step(0,0,value),(tier,0))
        self.assertEqual(step(5,17,70000),(5,0))
        self.assertEqual(step(5,19,50000),(4,0))
        self.assertEqual(step(2,19,66500),(1,0))
        self.assertEqual(step(2,17,78000),(5,0))

    def test_sensors(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for i, name in enumerate(sorted(m['SENSORS'])):
                z = root/f'thermal_zone{i}'
                z.mkdir()
                (z/'type').write_text(name)
                (z/'temp').write_text(str(39000+i))
            paths = m['gauges'](root)
            self.assertEqual(len(paths),42)
            self.assertEqual(m['hottest'](paths)[0],39041)
            paths['cpu1-3-btm-thermal'].write_text('79500')
            self.assertEqual(m['hottest'](paths),(79500,'cpu1-3-btm-thermal'))
            for v in ['0','150001','error']:
                (z/'temp').write_text(v)
                self.assertRaises(ValueError,m['hottest'],paths)
            (z/'type').write_text('other')
            self.assertRaises(ValueError,m['gauges'],root)

    def test_policies(self):
        with tempfile.TemporaryDirectory() as d:
            policies = []
            for cpu in (0,4,8):
                p = Path(d)/f'policy{cpu}'
                p.mkdir()
                (p/'scaling_driver').write_text('scmi')
                (p/'cpuinfo_max_freq').write_text('3417600')
                (p/'scaling_max_freq').write_text('3417600')
                (p/'scaling_available_frequencies').write_text('710400 1190400 1670400 1920000 2188800 2515200 3417600')
                policies.append(m['Policy'](p))
            for _, _, cap in m['STEPS']:
                m['apply'](policies,cap)
                self.assertTrue(all(int(p.path.read_text()) == cap for p in policies))
            m['apply'](policies,2515200)
            policies[1].path.write_text('1190400')
            m['apply'](policies,2515200)
            self.assertEqual(policies[1].last,1190400)
            policies[0].path.write_text('fault')
            self.assertRaises(OSError,m['apply'],policies,710400)
            self.assertEqual(policies[2].last,710400)


if __name__ == '__main__':
    unittest.main()
