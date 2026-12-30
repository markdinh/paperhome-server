#!/usr/bin/env python3
"""Install PaperHome theme packs from local ZIP files (no network).

    tools/install_themes.py [--update] PACK.zip|DIRECTORY ...

Download the packs from the GitHub release first (docs/THEMES.md). If the
directory holds SHA256SUMS, every listed pack is checked before installing.
Installed themes are skipped unless --update is given (the old copy is kept
in themes/.archive). Each pack is validated by the same importer as Settings.
"""
import hashlib, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))


def packs(args):
    for arg in args:
        path = Path(arg)
        if not path.is_dir():
            yield path; continue
        sums = path / 'SHA256SUMS'
        if sums.is_file():
            for line in sums.read_text().splitlines():
                digest, name = line.split(None, 1)
                pack = path / name.strip()
                if hashlib.sha256(pack.read_bytes()).hexdigest() != digest:
                    raise SystemExit(f'Checksum mismatch: {pack}')
                yield pack
        else:
            yield from sorted(path.glob('paperhome-theme-*.zip'))


def main(argv):
    update = '--update' in argv; args = [a for a in argv if a != '--update']
    if not args: raise SystemExit(__doc__)
    import theme_manager as tm
    for pack in packs(args):
        installed = tm.registry()
        blob = pack.read_bytes()
        import zipfile, io, json
        with zipfile.ZipFile(io.BytesIO(blob)) as z: key = json.loads(z.read('theme.json')).get('id')
        if key in installed and not update:
            print(f'{key}: already installed (use --update to replace)'); continue
        m = tm.import_theme(blob, replace_id=key if key in installed else None)
        print(f"{m['id']}: {'updated' if key in installed else 'installed'}")


if __name__ == '__main__':
    main(sys.argv[1:])
