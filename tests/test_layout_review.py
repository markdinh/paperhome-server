from pathlib import Path
import tempfile
import io
import unittest
from unittest.mock import Mock,patch
from PIL import Image
import layout_review as r


class Review(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def test_encoded_copy_only(self):
        p=self.root/'source.png'
        Image.new('RGB',(1440,2560),'red').save(p)
        original=p.read_bytes()
        data=r.encode(p,4,[[0,0,600,600,10]])
        with Image.open(io.BytesIO(data)) as small:
            self.assertEqual(small.size,(720,1280))
            self.assertLess(small.getpixel((100,100))[0],160)
            self.assertGreater(small.getpixel((450,450))[0],230)
            self.assertFalse(small.getexif())
        self.assertEqual(p.read_bytes(),original)
        with self.assertRaises(ValueError):
            r.encode(p,4,[])

    def test_prune_pairs(self):
        r.store(self.root,'first',{'.jpg':b'a','.json':b'b'})
        r.store(self.root,'second',{'.jpg':b'a','.json':b'b'})
        with patch.object(r,'LIMIT',8192):
            r.clean(self.root,r.time.time())
        self.assertFalse((self.root/'first.jpg').exists())
        self.assertTrue((self.root/'second.json').exists())
        r.clean(self.root,r.time.time()+r.AGE+1)
        self.assertEqual([f.name for f in self.root.iterdir()],['.lock'])

    def test_failure_or_preview_never_saved(self):
        page=Mock()
        page.evaluate.side_effect=RuntimeError('missing selectors')
        with patch.object(r,'store') as write:
            r.capture(page,None,3,'night',self.root)
            page.evaluate.assert_not_called()
            r.capture(page,None,3,'night',r.BASE/'output')
            write.assert_not_called()
