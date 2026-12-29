"""Second display from the same synchronized render context; no extra data fetch."""
from pathlib import Path
from PIL import Image
import os, tempfile

def render_landscape(browser, env, data, output):
    output=Path(output)
    base=output.parent
    modefile=base/'data/private/color-mode'
    mode=modefile.read_text().strip() if modefile.exists() else 'full'
    if mode not in ('full','native'): raise ValueError('Unknown color mode')
    html=env.get_template('dashboard_landscape.html').render(**data)
    # Local file rendering matches the existing portrait renderer.
    with tempfile.TemporaryDirectory(prefix='.landscape-',dir=output) as tmp:
        tmp=Path(tmp); path=tmp/'dashboard.html'; path.write_text(html)
        page=browser.new_page(viewport={'width':2560,'height':1440},device_scale_factor=1)
        try:
            page.goto(path.as_uri()); page.evaluate('document.fonts.ready')
            page.wait_for_selector('html[data-layout=ready]',state='attached',timeout=10000)
            from main_profiles import apply_main_profile
            apply_main_profile(page)
            page.screenshot(path=str(tmp/'full.png'),animations='disabled')
            try:
                from layout_review import capture
                capture(page, tmp/'full.png', 2, data['edition']['period'], output)
            except Exception as exc:
                print("Review unavailable", type(exc).__name__, flush=True)
        finally: page.close()
        final=tmp/'full.png'
        if mode=='native':
            colors=[(0,0,0),(255,255,255),(255,0,0),(0,128,0),(0,0,255),(255,255,0)]
            palette=Image.new('P',(1,1));palette.putpalette([c for color in colors+[colors[0]]*250 for c in color])
            with Image.open(final) as image:
                image.convert('RGB').quantize(palette=palette,dither=Image.Dither.NONE).convert('RGB').save(tmp/'native.png',optimize=True)
            final=tmp/'native.png'
        with Image.open(final) as image:
            if image.format!='PNG' or image.size!=(2560,1440): raise ValueError('Invalid landscape output')
            image.verify()
        final.chmod(0o644);os.replace(final,output/'display2.png')
    count=len(data.get('weather',{}).get('forecast',[]))
    print(f'Landscape: 2560 x 1440, {mode}, {min(count,7)} forecast days available (upstream supplied {count})',flush=True)
