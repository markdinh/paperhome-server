"""Color the dashboard image layers only, after layout, before screenshot."""
import hashlib
import logging

GRADE = r"""async () => {
  const inset = document.querySelector('main.suite .photo > img[data-luminous]');
  const suite = !!inset || document.body.matches('.night[data-luminous]');
  const art = suite ? null : document.querySelector('img.hero, img.scene, body.morning img, body.afternoon img, body.evening img');
  const bg = getComputedStyle(document.body).backgroundImage;
  const match = bg.match(/url\("(data:image\/[^"]+)"\)/);
  const photo = !!inset || (!art && !!match);
  if (!art && !photo) return 'no artwork';
  const image = inset || art || new Image();
  if (photo && !inset) image.src = match[1];
  await image.decode();

  const w = image.naturalWidth, h = image.naturalHeight;
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d');
  ctx.drawImage(image, 0, 0);
  const pixels = ctx.getImageData(0, 0, w, h);
  const d = pixels.data;
  const curve = photo ? [0,33,64,113,151,184,209,229,243,251,255]
                      : [0,15,31,64,104,148,189,222,243,251,255];
  const stops = [0,16,32,64,96,128,160,192,224,244,255];
  const lut = Array.from({length:256}, (_,k) => {
    let j = 1;
    while (k > stops[j]) j++;
    return curve[j-1] + (curve[j]-curve[j-1])*(k-stops[j-1])/(stops[j]-stops[j-1]);
  });
  const saturation = photo ? 1.25 : 1.42;
  const gallery = photo && !inset && document.getElementById('gallery');
  const firstText = gallery ? gallery.querySelector('section') : document.querySelector('body.night .bottom');
  const textY = firstText ? firstText.getBoundingClientRect().top : 0;
  const scale = Math.max(innerWidth/w,innerHeight/h);
  const top = (innerHeight-h*scale)*(suite ? 0.47 : 0.39);
  for (let y=0; y<h; y++) {
    // Preserve the Gallery text area, compensating for CSS cover cropping.
    const amount = firstText ? Math.min(1,Math.max(0,(textY-top-y*scale)/180)) : 1;
    for (let j=y*w*4; j<(y+1)*w*4; j+=4) {
      const l=.2126*d[j]+.7152*d[j+1]+.0722*d[j+2], t=lut[Math.round(l)];
      const s=Math.min(saturation,(255-t)/Math.max(.001,Math.max(d[j],d[j+1],d[j+2])-l),
                       t/Math.max(.001,l-Math.min(d[j],d[j+1],d[j+2])));
      for (let k=j;k<j+3;k++) d[k]+=amount*(t-l+(s-1)*(d[k]-l));
    }
  }
  ctx.putImageData(pixels,0,0);
  const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
  const url=URL.createObjectURL(blob);
  const ready=new Image();
  ready.src=url;
  await ready.decode();
  if (art || inset) {
    image.src=url;
    await image.decode();
  } else {
    document.body.style.backgroundImage=bg.replace(match[0],'url("'+url+'")');
  }
  await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
  return photo ? 'Luminous' : 'Vivid';
}"""
PROFILE_KEY = hashlib.sha256(GRADE.encode()).digest()


def apply_main_profile(page):
    try:
        profile = page.evaluate(GRADE)
    except Exception:
        logging.exception("Main color adjustment unavailable")
        return None
    print(f"Display {page.viewport_size['width']}px profile: {profile}", flush=True)
    return profile
