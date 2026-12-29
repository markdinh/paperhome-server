from datetime import datetime,timedelta
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import httpx
import coastal_tides as c


class Tides(TestCase):
    def setUp(self):
        self.now=datetime(2026,12,28,9,tzinfo=c.TZ)
        self.rows=[[(self.now+timedelta(hours=h)).timestamp(),k,v] for h,k,v in
                   [(1,'H',5),(6,'L',.7),(12,'H',4),(17,'L',-.5),(24,'H',5),(28,'L',.2)]]

    def test_best_within_stay(self):
        result=c.outlook(self.rows,self.now)
        self.assertEqual(result['visit'],'Tomorrow 1:00 PM')
        self.assertEqual(result['events'][0]['kind'],'High')
        self.assertEqual(c.outlook(self.rows,self.now,self.now.date())['visit'],'Today 3:00 PM')

    def test_exclude_night_and_high_lows(self):
        self.rows[1][2]=1.01
        self.rows[-1][2]=2
        self.assertIsNone(c.outlook(self.rows,self.now)['visit'])
        self.assertIsNone(c.outlook(self.rows,self.now+timedelta(days=2)))

    def test_cache_and_failure(self):
        items=[dict(t=(self.now.replace(hour=0)+timedelta(hours=6*i)).strftime('%Y-%m-%d %H:%M'),
                    type='H' if i%2 else 'L',v='1.1') for i in range(56)]
        with TemporaryDirectory() as folder,patch.object(c.httpx,'get') as get:
            get.return_value.json.return_value={'predictions':items}
            a=c.predictions(self.now,Path(folder))
            self.assertEqual(len(a),56)
            self.assertEqual(c.predictions(self.now,Path(folder)),a)
            get.assert_called_once()
            get.side_effect=httpx.ConnectTimeout('offline')
            self.assertEqual(c.predictions(self.now+c.DAY,Path(folder)),a)
            self.assertIsNone(c.outlook(a,self.now+16*c.DAY))

    def test_wind(self):
        record=dict(at=self.now.timestamp(),value=[[self.now.timestamp()+3600*i,0,8+i] for i in range(6)])
        data={'household_outlook':{'hours':record}}
        self.assertIn('13 mph',c.conditions(self.now,data))
        self.assertIn('Sunset',c.conditions(self.now,data))
        self.assertNotIn('mph',c.conditions(self.now+c.DAY,data))
        self.assertIn('Sunrise',c.conditions(self.now.replace(hour=21),{}))
