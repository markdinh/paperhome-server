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

    def test_four_scenes_replace_legacy_pack_and_render_without_decoration(self):
        files = self.required()
        files['artwork/night.webp'] = art('WEBP')
        for name in ('market', 'birds', 'citrus', 'breakfast'):
            files[f'artwork/{name}.webp'] = art('WEBP')
        key = 'vintage-california'
        tm.import_theme(pack(files, key))
        self.assertEqual(len(tm.registry()[key]['artwork']), 9)
        current = {f'artwork/{s}.webp': art('WEBP') for s in tm.SCENES}
        tm.import_theme(pack(current, key), replace_id=key)
        self.assertEqual(tm.registry()[key]['artwork'], list(tm.SCENES))
        data = {}
        with patch.object(tm, 'prefs', return_value=dict(tm.DEFAULT, fixed_theme=key, enabled_themes=[key])):
            tm.apply_theme(data, tm.datetime(2026, 1, 1, 12, tzinfo=tm.TZ))
        self.assertIn('vintage_hero', data)
        self.assertNotIn('vintage_botanical', data)
        del current['artwork/night.webp']
        with self.assertRaises(ValueError):
            tm.import_theme(pack(current))

    def test_release_builder_includes_only_four_scenes(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('builder', Path(__file__).resolve().parents[1] / 'tools/build_theme_packs.py')
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        source = self.root / 'source'
        (source / 'artwork').mkdir(parents=True)
        (source / 'theme.json').write_text('{"id":"test-pack","name":"Test pack"}')
        for scene in ('sunny', 'foggy', 'rainy', 'botanical'):
            (source / 'artwork' / f'{scene}.png').write_bytes(art('PNG'))
        with self.assertRaises(SystemExit):
            builder.build(source, self.root)
        (source / 'artwork/night.webp').write_bytes(art('WEBP', lossless=True))
        original = Image.effect_noise((640, 480), 80).convert('RGB')
        original.save(source / 'artwork/sunny.png')
        result = builder.build(source, self.root)
        with zipfile.ZipFile(result) as z:
            with Image.open(io.BytesIO(z.read('artwork/sunny.webp'))) as decoded:
                self.assertEqual(decoded.convert('RGB').tobytes(), original.tobytes())
            self.assertEqual(z.read('artwork/night.webp'), (source / 'artwork/night.webp').read_bytes())
            for scene in tm.SCENES:
                self.assertEqual(z.read(f'artwork/{scene}.webp')[12:16], b'VP8L')
        master = source / 'artwork/night.webp'
        master.write_bytes(art('WEBP', quality=90))
        with self.assertRaises(ValueError):
            builder.encode(master)
        with zipfile.ZipFile(result) as z:
            self.assertEqual(set(z.namelist()), {'theme.json', 'NOTICE.txt', *(f'artwork/{s}.webp' for s in tm.SCENES)})
        tm.import_theme(result.read_bytes())
        self.assertIn('test-pack', tm.registry())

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

    def test_import_preserves_webp_payloads_and_removes_metadata(self):
        for lossless in (False, True):
            for color in ('#5a7d7c', '#5a7d7c80'):
                with self.subTest(lossless=lossless, color=color):
                    im = Image.new('RGBA', (64, 48), color)
                    im.putpixel((2, 3), (255, 100, 17, 255))
                    def encoded(**options):
                        out = io.BytesIO()
                        im.save(out, 'WEBP', quality=37, lossless=lossless, **options)
                        return out.getvalue()
                    original = encoded()
                    tagged = encoded(exif=b'private', xmp=b'private', icc_profile=b'private')
                    self.assertIn(b'private', tagged)
                    files = self.required()
                    files['artwork/sunny.webp'] = tagged
                    files['artwork/night.webp'] = original
                    key = f'webp-{int(lossless)}-{len(color)}'
                    tm.import_theme(pack(files, key))
                    for scene in ('sunny', 'night'):
                        self.assertEqual(tm.asset_path(key, scene).read_bytes(), original)

    def test_webp_container_must_be_complete_and_static(self):
        image = art('WEBP')
        animated = io.BytesIO()
        Image.new('RGB', (64, 48)).save(animated, 'WEBP', save_all=True,
            append_images=[Image.new('RGB', (64, 48), 'red')], duration=100)
        for bad in (image[:-1], image + b'trailing', animated.getvalue()):
            files = self.required()
            files['artwork/sunny.webp'] = bad
            with self.assertRaises(ValueError):
                tm.import_theme(pack(files))
        self.assertFalse(tm.registry())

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

    def test_notice_is_kept_and_checked(self):
        files = self.required(); files['NOTICE.txt'] = b'AI-generated; free to use.\n'
        m = tm.import_theme(pack(files))
        self.assertEqual((self.root / m['id'] / 'NOTICE.txt').read_text(), 'AI-generated; free to use.\n')
        for bad in (b'x' * 20000, b'bad\x00text', b'\xff\xfe'):
            files = self.required(); files['NOTICE.txt'] = bad
            with self.assertRaises(ValueError): tm.import_theme(pack(files, 'notice-bad'))

    def test_installer_checks_sums_and_skips_installed(self):
        import importlib.util, hashlib, contextlib
        spec = importlib.util.spec_from_file_location('install_themes', Path(__file__).resolve().parents[1] / 'tools/install_themes.py')
        tool = importlib.util.module_from_spec(spec); spec.loader.exec_module(tool)
        d = self.root / 'dl'; d.mkdir(); z = d / 'paperhome-theme-webp-test.zip'; z.write_bytes(pack(self.required()))
        (d / 'SHA256SUMS').write_text(f'{hashlib.sha256(z.read_bytes()).hexdigest()}  {z.name}\n')
        out = io.StringIO()
        with contextlib.redirect_stdout(out): tool.main([str(d)]); tool.main([str(d)]); tool.main(['--update', str(d)])
        self.assertEqual(out.getvalue().split(), ['webp-test:', 'installed', 'webp-test:', 'already', 'installed', '(use', '--update', 'to', 'replace)', 'webp-test:', 'updated'])
        self.assertEqual(len(list((self.root / '.archive').iterdir())), 1)
        (d / 'SHA256SUMS').write_text('0' * 64 + f'  {z.name}\n')
        with self.assertRaises(SystemExit): tool.main([str(d)])

    def test_fills_tracked_placeholder_and_keeps_its_manifest_bytes(self):
        d = self.root / 'webp-test'; d.mkdir()
        tracked = b'{"id":"webp-test","name":"WebP Test","accent":"green","font":"serif"}'
        (d / 'theme.json').write_bytes(tracked)
        self.assertNotIn('webp-test', tm.registry())
        tm.import_theme(pack(self.required()))
        self.assertIn('webp-test', tm.registry())
        self.assertEqual((d / 'theme.json').read_bytes(), tracked)
        with self.assertRaises(ValueError): tm.import_theme(pack(self.required()))  # now really installed

    def test_release_default_used_only_when_installed(self):
        self.assertEqual(tm.default_id({}, self.root), 'demo-coast')
        (self.root / 'vintage-california').mkdir(); (self.root / 'vintage-california/theme.json').write_text('{}')
        self.assertEqual(tm.default_id({}, self.root), 'demo-coast')  # tracked manifest only, no artwork
        (self.root / 'vintage-california/artwork').mkdir(); (self.root / 'vintage-california/artwork/sunny.webp').write_bytes(art('WEBP'))
        self.assertEqual(tm.default_id({}, self.root), 'vintage-california')
        self.assertEqual(tm.default_id({'default_theme': 'tidepool'}, self.root), 'tidepool')

if __name__ == '__main__':
    unittest.main()
