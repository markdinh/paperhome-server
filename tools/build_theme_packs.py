#!/usr/bin/env python3
"""Build release theme packs (maintainer tool, no network).

    tools/build_theme_packs.py SOURCE_THEMES_DIR OUTPUT_DIR

Each SOURCE/<id>/ holds theme.json and artwork/<scene>.png. Every image is
re-encoded to WebP at its original pixel size: lossy quality 90, or lossless
when that is no more than 1.5x the lossy size or under 150 KB (flat artwork).
Re-encoding drops embedded metadata. Each pack gets NOTICE.txt; OUTPUT also
gets SHA256SUMS. Source files are only read, never changed.
"""
import hashlib, io, json, sys, zipfile
from pathlib import Path
from PIL import Image

QUALITY = 90
NOTICE = """PaperHome theme artwork: {name}

These images were generated with AI image tools (OpenAI) for PaperHome and
are free to use, modify and redistribute, for any purpose, without
attribution. They are provided as is, without warranty. They do not depict
real people. Any resemblance to a trademark or existing work is unintended.
"""


def encode(path):
    with Image.open(path) as im:
        rgba = im.convert('RGBA'); bg = Image.new('RGBA', im.size, 'white'); bg.alpha_composite(rgba)
        rgb = bg.convert('RGB')
    lossy, lossless = io.BytesIO(), io.BytesIO()
    rgb.save(lossy, 'WEBP', quality=QUALITY, method=6)
    rgb.save(lossless, 'WEBP', lossless=True, method=6)
    a, b = lossy.getvalue(), lossless.getvalue()
    return (b, 'lossless') if len(b) <= max(150_000, 1.5 * len(a)) else (a, f'q{QUALITY}')


def build(theme, out):
    meta = json.loads((theme / 'theme.json').read_text())
    images = sorted((theme / 'artwork').glob('*.png'))
    if not images: raise SystemExit(f'{theme}: no artwork')
    dest = out / f"paperhome-theme-{meta['id']}.zip"
    with zipfile.ZipFile(dest, 'w', zipfile.ZIP_STORED) as z:  # WebP is already compressed
        z.writestr('theme.json', json.dumps(meta, indent=1) + '\n')
        z.writestr('NOTICE.txt', NOTICE.format(name=meta['name']))
        for png in images:
            data, how = encode(png)
            z.writestr(f'artwork/{png.stem}.webp', data)
            print(f"  {meta['id']}/{png.stem}: {png.stat().st_size//1024} KB PNG -> {len(data)//1024} KB {how}")
    return dest


def main():
    if len(sys.argv) != 3: raise SystemExit(__doc__)
    src, out = Path(sys.argv[1]), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    packs = [build(t, out) for t in sorted(p for p in src.iterdir() if (p / 'theme.json').is_file() and not p.name.startswith('.'))]
    sums = ''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n' for p in packs)
    (out / 'SHA256SUMS').write_text(sums)
    print(f'{len(packs)} packs written to {out}')


if __name__ == '__main__':
    main()
