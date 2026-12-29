from datetime import datetime,timedelta,timezone
from unittest import TestCase
from unittest.mock import Mock
import hourly_outlook as o


class Outlook(TestCase):
    def setUp(self):
        self.now=datetime(2026,12,28,16,10,tzinfo=timezone(timedelta(hours=-8)))
        self.rows=[[self.now.replace(minute=0).timestamp()+3600*i,29,14] for i in range(12)]
        self.detail={'hours':dict(at=self.now.timestamp(),value=self.rows)}
        self.cache={'household_outlook':self.detail}

    def graph(self):
        return o.context(self.cache,self.now,False)

    def test_threshold_and_midnight(self):
        self.assertFalse(self.graph())
        self.rows[4][1]=30
        graph=self.graph()['hourly_graph']
        self.assertEqual(len(graph),12)
        self.assertEqual(graph[8]['label'],'12 AM')
        self.assertTrue(graph[8]['midnight'])
        self.rows[4][1]=0
        self.rows[-1][2]=15
        self.assertTrue(self.graph())
        self.assertFalse(o.context(self.cache,self.now,True))

    def test_gaps_and_age(self):
        self.rows[0][1]=90
        self.detail['hours']['at']-=6*3600+1
        self.assertFalse(self.graph())
        self.detail['hours']['at']=self.now.timestamp()
        self.rows.pop(7)
        self.assertFalse(self.graph())
        self.assertFalse(o.context({},self.now,False))

    def test_units(self):
        rows=[dict(datetime=self.now.isoformat(),precipitation_probability=88,wind_speed=32)]
        self.assertEqual(o.hours(rows,'km/h')[0][2],20)
        self.assertFalse(o.hours(rows,'unknown'))

    def test_gallery(self):
        text=o.narrative('Rain before noon. High near 65. South wind 10 to 15 mph.')
        self.assertEqual(text,'Rain before noon. South wind 10 to 15 mph.')
        self.detail['descriptions']=dict(at=self.now.timestamp(),value={'2026-12-29':text,'2026-12-28':'Today'})
        self.assertEqual(o.context(self.cache,self.now,True)['nws_summary'],text)

    def test_optional_service_failure(self):
        client=Mock()
        client.post.side_effect=TimeoutError
        cached={'weather':{'high':59}}
        o.collect(cached,self.now,client,'','forecast',{})
        self.assertFalse(o.context(cached,self.now,True))
        self.assertEqual(cached['weather']['high'],59)
