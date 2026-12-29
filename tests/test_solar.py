from datetime import datetime, date, timedelta
import unittest
import solar_plan as s


class ScheduleTest(unittest.TestCase):
    trial=dict(mode='solar',times=s.DEFAULT['times'],until='2026-12-24')
    day=date(2026,12,17)

    def test_lead(self):
        rise,setting=s.boundaries(self.day)
        for t,light in [(rise,True),(setting,False)]:
            self.assertTrue(s.due(t-s.LEAD,self.trial))
            self.assertEqual(s.artwork_clock(t-s.LEAD,self.trial),light)
            self.assertEqual(s.artwork_clock(t-s.LEAD-timedelta(seconds=1),self.trial),not light)
            self.assertEqual(s.artwork_clock(t,self.trial),light)

    def test_trial(self):
        for i in range(7):
            self.assertEqual(len(s.targets(self.trial,self.day+i*s.DAY)),2)
        self.assertEqual(s.targets(self.trial,self.day+7*s.DAY),s.targets(s.DEFAULT,self.day+7*s.DAY))
        self.assertEqual(s.targets(dict(mode='midday'),self.day)[1].hour,12)
        rise,setting=s.boundaries(self.day)
        self.assertTrue(s.artwork_clock(rise-s.LEAD,s.DEFAULT))
        self.assertFalse(s.artwork_clock(setting-s.LEAD,s.DEFAULT))

    def test_custom(self):
        for times in [[],['23:50','00:05'],['10:00','10:05'],['25:10']]:
            with self.assertRaises(ValueError):
                s.validate(dict(mode='custom',times=times))
        for d in ['2027-03-14','2027-11-07']:
            now=datetime.fromisoformat(d).replace(tzinfo=s.TZ)
            slots=s.plan(dict(mode='solar'),now)
            self.assertEqual(len(slots),24)
            self.assertEqual(sorted(set(slots)),slots)

    def test_early_render_uses_target_scene(self):
        import theme_manager as tm
        themes={tm.DEFAULT_ID:dict(scenes=tm.SCENES)}
        for i in range(7):
            rise,setting=s.boundaries(self.day+s.DAY*i)
            for t,cond,expected in [(rise,'clear-night','sunny'),(rise,'Fog','foggy'),(rise,'Rainy','rainy'),
                                    (setting,'Sunny','night'),(setting,'Clear','night'),(setting,'Rainy','rainy')]:
                now=t-s.LEAD
                result=tm.choose(tm.DEFAULT,themes,now,{'condition':cond})
                self.assertEqual(result['scene'],expected)
