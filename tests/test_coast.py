import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import coast_feed as c
from render_status import track


class CoastTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def test_shared_daily_cache_and_failed_next_day(self):
        with patch.object(c,'CACHE',self.root):
            self.assertEqual(c.daily('2026-12-15','test',lambda:'photo'),'photo')
            def error():
                raise OSError()
            self.assertEqual(c.daily('2026-12-15','test',lambda:'wrong'),'photo')
            self.assertEqual(c.daily('2026-12-16','test',error),'photo')

    def test_guide_boundary(self):
        with patch.object(c,'CACHE',self.root),patch.object(c,'GUIDE',self.root/'public'):
            picks=[['Harbor Cafe','Example Bay','','https://example.org/'],['Fish Shack','Example Point','','']]
            extra=[['Corner Deli','Example Town','','']]
            c.write(self.root/'favorites.json',picks)
            c.write(self.root/'dining-extra.json',extra)
            c.write(self.root/'suite.json',{'password':'private'})
            c.publish_guide()
            self.assertEqual(c.read(c.GUIDE,{}),dict(picks=picks,extra=extra))
            self.assertNotIn('private',str(c.read(c.GUIDE,{})))

    def test_without_private_source(self):
        with patch.object(c,'CACHE',self.root):
            self.assertIsNone(c.local_source())
            self.assertTrue(c.dining_qr().startswith('data:image/png;base64,'))

    def test_retention(self):
        prune=runpy.run_path(str(Path(__file__).resolve().parents[1]/'deploy/paperhome-retention'))['prune']
        for i in range(14):
            directory=self.root/f'v1.{i}-to-2.0.0.abcdefgh'
            directory.mkdir()
            (directory/'before.tar').write_bytes(b'archive')
        (self.root/'legacy').mkdir()
        (self.root/'v1-to-2.99999999').mkdir()
        prune(self.root)
        self.assertEqual(len(list(self.root.glob('*/before.tar'))),10)
        self.assertTrue((self.root/'legacy').exists())
        self.assertTrue((self.root/'v1-to-2.99999999').exists())

    def test_failure_counter(self):
        path=self.root/'.failures-guest'
        for i in range(2):
            with self.assertRaises(OSError),track(self.root,'guest'):
                raise OSError()
        self.assertEqual(path.read_text(),'2')
        with track(self.root,'guest'):
            pass
        self.assertFalse(path.exists())
