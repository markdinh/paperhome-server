import unittest,json,tempfile
from unittest.mock import patch,Mock
from datetime import datetime,timedelta
from pathlib import Path
import httpx
import ha_sync_v111 as ha
import reliability as r

class Reliable(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)/'ha.json'
        self.now=datetime.now(ha.TZ)
        self.enterContext(patch.object(ha,'CACHE',self.path))
        self.enterContext(patch.object(ha,'load_settings',return_value=dict(ha_url='http://example.invalid',ha_token='fake',weather_entity='weather.test',grocery_entities=['todo.test'])))
        self.seen=[]
        self.bad=set()
        self.client=httpx.Client(transport=httpx.MockTransport(self.handle))
        self.enterContext(patch.object(ha.httpx,'Client',return_value=self.client))

    def handle(self,request):
        if request.method=='GET':
            self.assertTrue(request.url.path.endswith('weather.test'))
            return httpx.Response(200,json=dict(state='unknown',attributes=dict(supported_features=6)))
        kind=json.loads(request.content)['type']
        self.seen.append(kind)
        if kind in self.bad:
            return httpx.Response(503)
        rows=[dict(datetime=(self.now+timedelta(days=i)).isoformat(),condition='rainy',temperature=55,is_daytime=True) for i in (0,1)]
        return httpx.Response(200,json={'service_response':{'weather.test':{'forecast':rows}}})

    def test_unknown(self):
        self.path.write_text(json.dumps({'errors':{'todo.test':'Error'},'grocery_lists':{'todo.test':{'name':'test','items':[]}}}))
        cache=ha.sync('weather')
        self.assertEqual(self.seen,['twice_daily'])
        self.assertEqual(cache['weather']['condition'],'Rainy')
        self.assertEqual(cache['errors'],{'todo.test':'Error'})

    def test_hourly(self):
        self.bad={'twice_daily'}
        self.assertEqual(ha.sync('weather')['weather']['forecast_type'],'hourly')
        self.assertEqual(self.seen,['twice_daily','hourly'])

    def test_fallback(self):
        self.bad={'twice_daily','hourly'}
        then=(self.now-timedelta(days=1)).isoformat()
        self.path.write_text(json.dumps(dict(weather_updated=then,weather=dict(high=78,forecast=[dict(date=self.now.date().isoformat(),high=60)]))))
        cache=ha.sync('weather')
        self.assertEqual(cache['weather_updated'],then)
        self.assertEqual(cache['weather']['high'],60)
        self.assertIn('weather',cache['errors'])

    def test_notify(self):
        active={}
        post=Mock()
        post.side_effect=TimeoutError
        r.notify(active,{'weather':'test'},post)
        self.assertEqual(active,{})
        post.side_effect=None
        for wanted in ({'weather':'test'},{'weather':'test'},{}):
            r.notify(active,wanted,post)
        self.assertEqual([x.args[0] for x in post.call_args_list],['create','create','dismiss'])
        self.assertEqual(active,{})

    def test_retry(self):
        jobs={}
        info={'calendar':(None,True,self.now),'weather':(self.now,False,self.now)}
        for minutes,expected in [(4,[]),(5,['calendar']),(20,['calendar']),(30,[])]:
            self.assertEqual(list(r.retries(jobs,info,self.now+timedelta(minutes=minutes))),expected)

    def test_thresholds_and_clear(self):
        now=self.now
        state={}
        snap=dict(overdue=True,samples=[dict(pct=19,source='On battery')])
        with patch('manual_refresh.DISPLAYS',['sample']),patch('display_monitor.snapshot',return_value=snap),patch.object(r,'photo_day',return_value=now.date()),patch.object(r,'sources') as src:
            src.return_value={'weather':(now-timedelta(hours=7), True, now),'calendar':(now-timedelta(hours=8),False,now)}
            self.assertEqual(set(r.alerts(Path('.'),state,now)),{'weather','wake1','battery1'})
            src.return_value={'weather':(now,False,now)}
            snap.update(overdue=False,samples=[dict(pct=21,source='On battery')])
            self.assertFalse(r.alerts(Path('.'),state,now))

    def test_retry_only_failed_list_and_keep_forecast_error(self):
        self.path.write_text(json.dumps({'errors':{'weather':'Timeout','todo.test':'Timeout'},
                                       'weather':{'high':50},'grocery_lists':{}}))
        with patch.object(ha.httpx,'Client') as factory:
            client=factory.return_value.__enter__.return_value
            client.get.return_value.json.return_value={'attributes':{'friendly_name':'Test'}}
            client.post.return_value.json.return_value={'service_response':{'todo.test':{'items':[]}}}
            cache=ha.sync('shopping')
            self.assertEqual(cache['errors'],{'weather':'Timeout'})
            self.assertEqual(cache['weather'],{'high':50})
            self.assertEqual(client.get.call_count,1)
            self.assertIn('todo.test',client.get.call_args.args[0])
            self.assertEqual(client.post.call_count,1)

    def test_authoritative_trigger_is_source_not_passage_of_time(self):
        now=self.now
        info={'weather':(now-timedelta(days=1),False,now),'calendar':(now,False,now)}
        self.assertEqual(list(r.retries({},info,now)),[])

    def test_failed_notifications_get_another_attempt(self):
        active={'weather':'outdated'}
        failed=Mock(side_effect=TimeoutError)
        r.notify(active,{},failed)
        self.assertEqual(active,{'weather':'outdated'})
        ok=Mock()
        r.notify(active,{},ok)
        ok.assert_called_once_with('dismiss',{'notification_id':'paperhome_weather'})
        self.assertFalse(active)

    def test_photo_delay(self):
        now=self.now
        state={}
        with patch('manual_refresh.DISPLAYS',[]), patch.object(r,'photo_day',return_value=None),patch.object(r,'sources',return_value={}):
            self.assertFalse(r.alerts(Path('.'),state,now))
            self.assertFalse(r.alerts(Path('.'),state,now+timedelta(hours=23)))
            self.assertIn('photo',r.alerts(Path('.'),state,now+timedelta(hours=24)))
