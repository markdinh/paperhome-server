#!/usr/bin/env python3
"""Build release theme packs (maintainer tool, no network).

    tools/build_theme_packs.py SOURCE_THEMES_DIR OUTPUT_DIR

Each SOURCE/<id>/ holds theme.json and four scenes in artwork/ as PNG or lossless WebP.
WebP masters keep their compressed image data. PNG masters are encoded
as lossless WebP. Metadata is stripped. Each pack gets NOTICE.txt and the
output folder gets SHA256SUMS. Source files are only read, never changed.
"""
import hashlib, io, json, sys, zipfile
from pathlib import Path
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from theme_webp import clean_webp

NOTICE = """PaperHome theme artwork: {name}

These images were generated with AI image tools (OpenAI) for PaperHome and
are free to use, modify and redistribute, for any purpose, without
attribution. They are provided as is, without warranty. They do not depict
real people. Any resemblance to a trademark or existing work is unintended.
"""


def encode(path):
    if path.suffix == '.webp':
        return clean_webp(path.read_bytes(), require_lossless=True)
    with Image.open(path, formats=['PNG']) as im:
        if getattr(im, 'n_frames', 1) != 1:
            raise ValueError(f'{path}: expected a static PNG')
        image = im.convert('RGBA')
        image.info.clear()
        output = io.BytesIO()
        image.save(output, 'WEBP', lossless=True, exact=True, method=6)
    return clean_webp(output.getvalue(), require_lossless=True)


def build(theme, out):
    meta = json.loads((theme / 'theme.json').read_text())
    images = []
    for scene in ('sunny', 'foggy', 'rainy', 'night'):
        options = [theme / 'artwork' / f'{scene}.{ext}' for ext in ('webp', 'png')]
        path = next((p for p in options if p.is_file()), None)
        if path is None:
            raise SystemExit(f'{theme}: missing required scene {scene}')
        images.append(path)
    dest = out / f"paperhome-theme-{meta['id']}.zip"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_STORED) as z:  # WebP is already compressed
        z.writestr('theme.json', json.dumps(meta, indent=1) + '\n')
        z.writestr('NOTICE.txt', NOTICE.format(name=meta['name']))
        for source in images:
            data = encode(source)
            z.writestr(f'artwork/{source.stem}.webp', data)
            print(f"  {meta['id']}/{source.stem}: {source.stat().st_size//1024} KB source -> {len(data)//1024} KB lossless")
    if buffer.tell() > 32 * 1024 * 1024:
        raise ValueError(f'{theme}: lossless pack exceeds the 32 MiB import limit')
    dest.write_bytes(buffer.getbuffer())
    return dest


def main():
    if len(sys.argv) != 3: raise SystemExit(__doc__)
    src, out = Path(sys.argv[1]), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    # The generated demo is bundled with setup, never a release asset.
    packs = [build(t, out) for t in sorted(src.iterdir())
             if t.name != 'demo-coast' and not t.name.startswith('.') and (t / 'theme.json').is_file()]
    if not packs:
        raise SystemExit('No release themes found')
    sums = ''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n' for p in packs)
    (out / 'SHA256SUMS').write_text(sums)
    print(f'{len(packs)} packs written to {out}')


if __name__ == '__main__':
    main()
