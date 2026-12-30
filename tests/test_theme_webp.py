import io, json, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import theme_manager as tm


def art(fmt, color='#5a7d7c', **options):
    b = io.BytesIO(); Image.new('RGB', (64, 48), color).save(b, fmt, **options); return b.getvalue()


def pack(files, theme_id='webp-test'):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        z.writestr('theme.json', json.dumps(dict(id=theme_id, name='WebP Test')))
        for name, data in files.items(): z.writestr(name, data)
    return b.getvalue()


class WebpThemeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        patcher = patch.object(tm, 'ROOT', self.root); patcher.start(); self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def required(self, fmt='WEBP', suffix='.webp', **options):
        return {f'artwork/{s}{suffix}': art(fmt, **options) for s in ('sunny', 'foggy', 'rainy', 'botanical')}

    def test_webp_pack_installs_and_registers(self):
        files = self.required(quality=90)
        files['artwork/night.webp'] = art('WEBP', lossless=True)
        m = tm.import_theme(pack(files))
        theme = tm.registry()[m['id']]
        self.assertEqual(theme['scenes'], ['sunny', 'foggy', 'rainy', 'night'])
        night = tm.asset_path(m['id'], 'night')
        self.assertEqual(night.suffix, '.webp')
        self.assertEqual(night.read_bytes()[12:16], b'VP8L')  # lossless stays lossless
        self.assertTrue(tm.data_uri(night).startswith('data:image/webp;base64,'))

    def test_mixed_png_and_webp_is_allowed(self):
        files = self.required(); files['artwork/sunny.png'] = art('PNG'); del files['artwork/sunny.webp']
        m = tm.import_theme(pack(files))
        self.assertEqual(tm.asset_path(m['id'], 'sunny').suffix, '.png')
        self.assertTrue(tm.data_uri(tm.asset_path(m['id'], 'sunny')).startswith('data:image/png;base64,'))

    def test_webp_preferred_when_both_exist_on_disk(self):
        d = self.root / 'both' / 'artwork'; d.mkdir(parents=True)
        (d / 'sunny.png').write_bytes(art('PNG')); (d / 'sunny.webp').write_bytes(art('WEBP'))
        self.assertEqual(tm.art_file(d, 'sunny').suffix, '.webp')
        self.assertIsNone(tm.art_file(d, 'rainy'))

    def test_rejects_duplicate_scene_wrong_type_and_mislabelled_files(self):
        dup = self.required(); dup['artwork/sunny.png'] = art('PNG')
        gif = self.required(); gif['artwork/night.gif'] = art('GIF')
        fake = self.required(); fake['artwork/sunny.webp'] = art('PNG')
        for files in (dup, gif, fake):
            with self.assertRaises(ValueError): tm.import_theme(pack(files))
        self.assertEqual(list(self.root.glob('webp-test')), [])


if __name__ == '__main__':
    unittest.main()
