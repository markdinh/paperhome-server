import gzip
import tempfile
import unittest
from pathlib import Path
from datetime import datetime,timedelta,timezone
from display_monitor import snapshot,TZ


class MonitorTest(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.log=Path(td.name)/'log'
        self.now=datetime(2026,12,18,22,tzinfo=TZ)

    def test_empty(self):
        self.assertIsNone(snapshot(self.log,self.now)['latest'])

    def test_rollover(self):
        row='2026-12-18T15:20:18.000Z v0.4.15 '
        with gzip.open(str(self.log)+'.2.gz','wt') as f:
            f.write(row+'APPLICATION START #1\n'+row+'Dashboard updated successfully\n')
        ms=int((self.now+timedelta(hours=1)).timestamp()*1000)
        self.log.write_text(''.join(row+s+'\n' for s in [
            'DASHBOARD PAINT','BATTERY CHECK {bad','APP CONTROL: secret',
            'BATTERY CHECK {"percent":100,"powerSource":"NO_CHARGER"}',
            'WARNING: Image cache failed: QuotaExceededError',
            'DRIFT {"offsetMs":236572,"errorMs":2589}',
            'Verified future wake pairs: 1','CYCLE {"scheduled":true,"next":['+str(ms)+']}']))
        data=snapshot(self.log,self.now)
        self.assertEqual(data['last']['paint'].hour,datetime(2026,12,18,15,20,tzinfo=timezone.utc).astimezone(TZ).hour)
        self.assertTrue(data['verified'] and data['cache_issue'])
        self.assertEqual(data['plan'][0].hour,23)
        self.assertEqual(data['last']['error'],'2.59s')
        self.assertNotIn('secret',str(data))
        self.assertTrue(snapshot(self.log,self.now+timedelta(hours=2))['overdue'])

    def test_charge_reset_and_failed_start(self):
        self.log.write_text(''.join(f'2026-12-{day}T12:00:00Z v0.4.15 BATTERY CHECK {{"percent":{pct},"powerSource":"NO_CHARGER"}}\n'
                                    for day,pct in [(15,47),(16,100),(17,98),(18,96)]))
        data=snapshot(self.log,self.now)
        self.assertEqual(data['rate'],2)
        self.assertEqual(len(data['charges']),1)
        self.assertIsNone(data['last'])

    def test_interleaved_panels(self):
        from deploy.diagnostics import decode
        from urllib.parse import quote
        ips = ['192.0.2.11', '192.0.2.12']
        rows = []
        for day in (17, 18):
            for ip, pct in zip(ips, (100-day, 45)):
                source = 'NO_CHARGER' if ip == ips[0] else 'USB_CHARGER'
                msg = f'2026-12-{day}T12:00:00Z v0.4.18 BATTERY CHECK {{"percent":{pct},"powerSource":"{source}"}}'
                rows.append(f'{ip} - - [date] "GET /diagnostic?event={quote(msg)}&t=0 HTTP/1.1" 404 -')
        for ip in ips:
            self.log.write_text('\n'.join(filter(None, (decode(row, ip) for row in rows))))
            data = snapshot(self.log, self.now)
            self.assertEqual(len(data['events']), 2)
            self.assertEqual([s['pct'] for s in data['samples']], [83,82] if ip == ips[0] else [45,45])
            self.assertEqual(data['rate'], 1 if ip == ips[0] else None)
