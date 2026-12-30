# Themes and fonts

## Fonts

`assets/fonts` holds seven fonts, each under the SIL Open Font License 1.1 with its license file beside it: Allura, Atkinson Hyperlegible Next, Bitter, Inter, Manrope, Source Sans 3 and Source Serif 4. The renderer falls back to the system Liberation fonts only if a file is missing.

## Theme packs

Theme packs are separate release assets. Keep artwork out of Git.

**Verified locally** — [Server 2.7.0](https://github.com/markdinh/paperhome-server/releases/tag/v2.7.0) includes 14 packs. Each contains four full-color lossless WebP scenes for sunny, foggy, rainy and nighttime conditions.

| Collection | Themes |
| --- | --- |
| New in 2.7.0 | Art Deco, Desert Modern, Japanese Countryside, Modern Abstract, National Parks |
| Updated in 2.7.0 | Botanical, Coastal Woodblock, Cypress Grove, Harbor Life, Marine Layer, Mid-Century Modern, Retro Gaming, Tidepool, Vintage California (default) |

**Compatibility** — The updated server accepts existing five- and nine-image packs. Older packs with `botanical` and no `night` still fall back to foggy at night. The four current layouts use only the scene image from the theme. The importer preserves any legacy illustrations. Upgrade the server before installing four-scene packs. Server 2.6.0 still requires `botanical`.

Each `paperhome-theme-<id>.zip` contains `theme.json`, `NOTICE.txt` and `artwork/<scene>.webp`. `SHA256SUMS` lists every pack.

**License:** The artwork was generated with AI image tools (OpenAI) for PaperHome. It is free to use, modify and redistribute for any purpose, without attribution, and is provided as is. See `NOTICE.txt` in each pack.

### Install

Download the packs and `SHA256SUMS` from the release into one folder, then:

```bash
.venv/bin/python tools/install_themes.py ~/Downloads/paperhome-themes
```

The tool checks every pack against `SHA256SUMS` and validates it with the same importer as **Settings → Themes**, where single packs can also be uploaded. Installed themes are skipped; `--update` replaces them and keeps the old copy in `themes/.archive/`. It makes no network calls.

When `default_theme` isn't set, a new install uses `vintage-california` once that pack is installed, otherwise the generated `demo-coast`. A saved theme preference always wins. Restart the dashboard service after installing so the default is picked up. Select additional themes in Settings to include them in a saved rotation.

### Image format

**Use lossless WebP for new artwork**, both masters and release packs. Existing PNG masters remain supported. WebP takes precedence when both exist. Dashboard output remains PNG.

**Verified locally** — The importer decodes static WebP for validation, strips container metadata and copies the encoded image and alpha data without recompression. Metadata-free packs keep identical WebP bytes. Legacy lossy WebP remains importable. Previously installed files stay unchanged until updated from a pack. A fresh install may differ slightly from an older installation that recompressed the same lossy artwork.

**Verified locally** — The original nine packs were rebuilt losslessly from the 36 retained PNG scenes. For new packs, run `tools/build_theme_packs.py SOURCE OUTPUT` with one folder per theme under SOURCE. Each folder needs a manifest and the four masters under `artwork/`. The builder strips metadata, preserves lossless WebP image data and converts PNG masters to lossless WebP at original dimensions. It rejects lossy WebP masters and packs over 32 MiB. Keep the masters outside Git. To build from the local theme tree, run `python tools/build_theme_packs.py themes OUTPUT` with a fresh output directory. The builder skips the generated demo. Publish only the 14 ZIPs and `SHA256SUMS`.

## Make your own

A theme ZIP holds `theme.json` (`{"id": "my-theme", "name": "My Theme", "accent": "green|blue|black", "font": "serif|sans"}`), an optional `NOTICE.txt` (plain text, up to 16 KiB), and `artwork/sunny`, `foggy`, `rainy` and `night` as `.webp` or `.png`. Images must be static, 32–2400 px on each side and at most 4 megapixels; the ZIP must stay under 32 MiB.
