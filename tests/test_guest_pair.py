from datetime import date
from unittest import TestCase
from unittest.mock import patch
import base64
import io
from PIL import Image
import editorial,coast_feed

class GuestPair(TestCase):
    day=date(2026,12,28)

    def test_portrait_keeps_guest_shading(self):
        f=io.BytesIO()
        Image.new('RGB',(600,900),'white').save(f,'JPEG')
        src='data:image/jpeg;base64,'+base64.b64encode(f.getvalue()).decode()
        with patch('evening_pair.get',return_value=dict(credit='test',image=src)) as pick,patch('daily_photo.cached') as fallback:
            result=editorial.evening_photo(self.day,paired=True)
            pick.assert_called_once_with(self.day,False)
            self.assertEqual(result['image'],src)
            self.assertIn('bottom',result['shade'])
            fallback.assert_not_called()

    def test_missing_or_invalid_pair(self):
        for pair in (None,dict(credit='test',image='data:image/jpeg;base64,invalid')):
            with patch('evening_pair.get',return_value=pair),patch('daily_photo.cached',return_value=None) as fallback:
                self.assertIsNone(editorial.evening_photo(self.day,paired=True))
                fallback.assert_called_once_with(self.day,portrait=True)

    def test_landscape(self):
        for pair in (None,{'caption':'wide'}):
            with patch('evening_pair.get',return_value=pair) as pick,patch('coast_feed.cached',return_value='fallback'),patch('coast_feed.daily'),patch('coast_feed.publish_guide',return_value=[]):
                result=coast_feed.suite_extras(self.day.isoformat())
                pick.assert_called_once_with(self.day,True)
                self.assertEqual(result['photo'],pair or 'fallback')
