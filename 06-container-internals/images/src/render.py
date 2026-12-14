import subprocess, sys
from PIL import Image
for name in sys.argv[1:]:
    out=f"../{name}.png"
    subprocess.run(["google-chrome","--headless=new","--no-sandbox","--disable-gpu","--hide-scrollbars","--window-size=1600,2400",f"--screenshot={out}",f"file:///home/claude/kubernetes-labs/06-container-internals/images/src/{name}.html"],capture_output=True)
    im=Image.open(out).convert("RGB"); w,h=im.size; px=im.load()
    y=h-1
    while y>0 and all(px[x,y]==(255,255,255) for x in range(0,w,8)): y-=1
    im.crop((0,0,w,min(h,y+46))).save(out); print(out, im.crop((0,0,w,min(h,y+46))).size)
