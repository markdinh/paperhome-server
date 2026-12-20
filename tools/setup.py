#!/usr/bin/env python3
"""Initialize a new demo without overwriting existing local data or artwork."""
import json
import os
import secrets
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "data/private"

def write_new(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with path.open("xb") as f:
            f.write(data)

def art(path, variant):
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    colors = {"sunny":("#e7c898","#e9ede2","#507c7b"),"foggy":("#deded1","#eeeeed","#648381"),
              "rainy":("#9ba9b0","#d5d8d7","#355962"),"night":("#172e3a","#5e7c82","#1b4348"),
              "botanical":("#f4e7cd","#ddcf9b","#58785b")}
    sky, sun, sea = colors[variant]
    im = Image.new("RGB",(1440,1200),sky)
    d = ImageDraw.Draw(im)
    d.ellipse((960,92,1240,372),fill=sun)
    d.polygon([(0,600),(300,410),(680,710),(1100,510),(1440,630),(1440,1200),(0,1200)],fill=sea)
    d.polygon([(0,840),(440,720),(850,885),(1440,760),(1440,1200),(0,1200)],fill="#274c50")
    if variant == "botanical":
        for x in range(220,1230,220):
            d.line((x,1050,x+50,440),fill="#566b4e",width=18)
            d.ellipse((x-80,480,x+55,650),fill="#9c985a")
            d.ellipse((x+30,610,x+185,770),fill="#a6ac72")
    im.save(path, optimize=True)

def main():
    os.umask(0o077)
    for p in (PRIVATE, PRIVATE/"shop", PRIVATE/"shop-access", ROOT/"output"):
        p.mkdir(parents=True, exist_ok=True, mode=0o700)
    write_new(ROOT/"data/dashboard.json",(ROOT/"examples/dashboard.json").read_bytes())
    write_new(PRIVATE/"suite.json",json.dumps({"ssid":"Not configured","key":"", "hosts":{}}).encode())
    if not (PRIVATE/"suite.png").exists():
        Image.new("RGB",(240,240),"white").save(PRIVATE/"suite.png")
    password = Path(os.getenv("PAPERHOME_ADMIN_PASSWORD_FILE", str(PRIVATE/"admin-password")))
    write_new(password, (secrets.token_urlsafe(24)+"\n").encode())
    for scene in ("sunny","foggy","rainy","night","botanical"):
        art(ROOT/"themes/demo-coast/artwork"/(scene+".png"),scene)
    for scene,file in {"sunny":"header_sunny","rainy":"header_rainy","foggy":"header_foggy",
                       "night":"header_night","botanical":"botanical_camellia"}.items():
        art(ROOT/"assets/themes/coastal"/(file+".png"),scene)
    for size in (180,192,512):
        p = ROOT/"shopping"/f"icon-{size}.png"
        if not p.exists():
            im=Image.new("RGB",(size,size),"#f8f6ee")
            d=ImageDraw.Draw(im)
            d.rectangle((size//4,size//4,3*size//4,3*size//4),outline="#274c50",width=max(3,size//32))
            for y in (size*3//8,size//2,size*5//8):
                d.line((size//3,y,size*2//3,y),fill="#274c50",width=max(3,size//32))
            im.save(p)
    print("Demo files initialized. Admin login: admin; password stored in", password)
    print("No private data or external calls were used.")

if __name__ == "__main__":
    main()
