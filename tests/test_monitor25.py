import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from monitor_overview import summarize,trend,overview
from display_monitor import snapshot
from reliability import observe
from deploy.panel_host import events
from deploy.diagnostics import decode
import json

class Release(unittest.TestCase):
    def test_curve(self):
        t=datetime.now(timezone.utc)
        samples=[dict(at=t+timedelta(hours=i*12),pct=p,source='On battery') for i,p in enumerate([100,100,99,97,95])]
        self.assertEqual(trend(samples,t),4)
        samples[-1]['source']='AC connected'
        self.assertIsNone(trend(samples,t))
    def test_observed(self):
        state={}
        now=datetime.now(timezone.utc)
        for active in ({'battery1':'low'},{}):
            observe(state,now,{'weather':(now,False,now)},state.get('alerts',{}),active)
            state['alerts']=active
        self.assertEqual(len(state['transitions']),2)
        self.assertEqual(len(state['observations']['weather']),1)
    def test_batch(self):
        line='2026-12-28T21:00:00Z v0.4.19 CACHE PAINT'
        self.assertEqual(events(json.dumps([line])),[line])
        for bad in ([],[line]*25,['arbitrary']):
            with self.assertRaises(ValueError):events(json.dumps(bad))
    def test_cached(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'sample'
            t=datetime.now(timezone.utc)
            p.write_text(''.join(t.isoformat().replace('+00:00','Z')+' v0.4.19 '+m+'\n' for m in
                        ['APPLICATION START','CACHE PAINT','CYCLE OUTCOME {"result":"cached"}']))
            data=snapshot(p,t)
            card=summarize(data,p.parent,dict(preview='/display/1.png',layout='main-portrait'),'a',7)
            self.assertEqual(card['cached'],1)
            self.assertEqual(card['updates'],0)
