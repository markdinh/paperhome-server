# Themes and fonts

## Fonts

`assets/fonts` holds seven fonts, each under the SIL Open Font License 1.1 with its license file beside it: Allura, Atkinson Hyperlegible Next, Bitter, Inter, Manrope, Source Sans 3 and Source Serif 4. The renderer falls back to the system Liberation fonts only if a file is missing.

## Theme packs

The artwork packs are published as assets of each server release (from 2.6.0) rather than kept in Git:

| Pack | Scenes and decorations |
| --- | --- |
| `vintage-california` (default for new installs) | sunny, foggy, rainy, night, botanical, market, birds, citrus, breakfast |
| `botanical`, `coastal-woodblock`, `marine-layer`, `mid-century-modern` | the same nine images |
| `cypress-grove`, `harbor-life`, `retro-gaming`, `tidepool` | sunny, foggy, rainy, night, botanical |

Each `paperhome-theme-<id>.zip` contains `theme.json`, `NOTICE.txt` and `artwork/<scene>.webp`. `SHA256SUMS` lists every pack.

**License:** The artwork was generated with AI image tools (OpenAI) for PaperHome. It is free to use, modify and redistribute for any purpose, without attribution, and is provided as is. See `NOTICE.txt` in each pack.

### Install

Download the packs and `SHA256SUMS` from the release into one folder, then:

```bash
.venv/bin/python tools/install_themes.py ~/Downloads/paperhome-themes
```

The tool checks every pack against `SHA256SUMS` and validates it with the same importer as **Settings → Themes**, where single packs can also be uploaded. Installed themes are skipped; `--update` replaces them and keeps the old copy in `themes/.archive/`. It makes no network calls.

When `default_theme` isn't set, a new install uses `vintage-california` once that pack is installed, otherwise the generated `demo-coast`. A saved theme preference always wins. Restart the dashboard service after installing so the default is picked up.

### Image format

Artwork may be PNG or WebP; WebP is used when both exist. The release packs are WebP at the original pixel size (about 1672×941): lossy quality 90, or lossless for small flat images. That brings the nine packs from 121 MB of PNG to 17 MB. The displays reduce every image to six ink colors, and a check against the originals found the WebP differences no larger on the panel than invisible ±1 noise. Re-encoding removes embedded metadata, so the AI-generation notice travels in `NOTICE.txt`.

Maintainers rebuild the packs from a folder of PNG themes with `tools/build_theme_packs.py SOURCE OUTPUT`; it only reads the source.

### Make your own

A theme ZIP holds `theme.json` (`{"id": "my-theme", "name": "My Theme", "accent": "green|blue|black", "font": "serif|sans"}`), an optional `NOTICE.txt` (plain text, up to 16 KiB), and `artwork/sunny`, `foggy`, `rainy` and `botanical` as `.png` or `.webp`. `night`, `market`, `birds`, `citrus` and `breakfast` are optional. Images must be static, 32–2400 px on each side and at most 4 megapixels; the ZIP must stay under 32 MiB.
