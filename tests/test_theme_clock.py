import unittest
from datetime import datetime
from unittest.mock import patch
import theme_manager as tm


class SceneClockTest(unittest.TestCase):
    themes={tm.DEFAULT_ID:dict(id=tm.DEFAULT_ID,name='Demo',scenes=tm.SCENES,accent='green',font='serif')}

    def scene(self,clock,condition,**options):
        return tm.choose({**tm.DEFAULT,'daylight_mode':'manual',**options},self.themes,
            datetime.fromisoformat('2026-12-16T'+clock).replace(tzinfo=tm.TZ),dict(condition=condition))['scene']

    def test_windows(self):
        for clock,night in [('05:49',True),('05:50',False),('12:00',False),('17:49',False),('17:50',True),('23:59',True)]:
            for cond in ['Clear','clear-night','Sunny','Cloudy','Fog']:
                expected='night' if night else 'foggy' if cond in ('Cloudy','Fog') else 'sunny'
                self.assertEqual(self.scene(clock,cond),expected)
            for cond in ['Rainy','Thunderstorms','Pouring']:
                self.assertEqual(self.scene(clock,cond),'rainy')

    def test_custom_time_and_explicit_override(self):
        self.assertEqual(self.scene('06:30','Clear',night_end='07:15'),'night')
        self.assertEqual(self.scene('17:00','Sunny',night_start='16:50'),'night')
        self.assertEqual(self.scene('12:00','Clear',scene_mode='fixed',fixed_scene='night'),'night')

    def test_independent_daylight(self):
        # Fix sunrise and sunset so the test does not depend on configured coordinates.
        import solar_plan
        def winter(day):
            return (datetime.fromisoformat(f'{day}T07:20').replace(tzinfo=solar_plan.TZ),
                    datetime.fromisoformat(f'{day}T16:55').replace(tzinfo=solar_plan.TZ))
        with patch.object(solar_plan,'boundaries',winter):
            self._independent_daylight()

    def _independent_daylight(self):
        self.assertEqual(self.scene('06:30','Clear',daylight_mode='automatic'),'night')
        self.assertEqual(self.scene('06:30','Clear'),'sunny')
        self.assertEqual(self.scene('17:00','Clear',daylight_mode='automatic'),'night')
        self.assertEqual(self.scene('17:00','Clear'),'sunny')
        with self.assertRaises(ValueError):
            tm.validate_preferences({**tm.DEFAULT,'daylight_mode':'invalid'},self.themes)

    def test_clear_day_icon(self):
        with patch.object(tm,'registry',return_value=self.themes),patch.object(tm,'prefs',return_value=tm.DEFAULT),patch.object(tm,'data_uri',return_value=''):
            data={'weather':{'icon':'sun','condition':'Clear'}}
            tm.apply_theme(data,datetime(2026,12,16,9))
            self.assertEqual((data['active_scene'],data['vintage_icon']),('sunny','sun'))
