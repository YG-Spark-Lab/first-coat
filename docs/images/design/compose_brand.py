# -*- coding: utf-8 -*-
"""Compose brand assets: favicon (base64 for embed) + README banner with text overlay."""
from PIL import Image, ImageDraw, ImageFont
import base64, io, os

repo = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))

# 1) favicon 64x64 from logo, save + base64 for single-file embed
logo = Image.open(os.path.join(repo, 'assets', 'logo.png')).convert('RGB')
fav = logo.resize((64, 64), Image.LANCZOS)
fav.save(os.path.join(repo, 'assets', 'favicon.png'))
buf = io.BytesIO()
fav.save(buf, format='PNG')
b64 = base64.b64encode(buf.getvalue()).decode()
open(os.path.join(repo, 'assets', 'favicon_b64.txt'), 'w').write(b64)
print('favicon b64 len:', len(b64))

# 2) README banner: wide crop + dark left gradient + text
ban = Image.open(os.path.join(repo, 'assets', 'banner_raw.png')).convert('RGB')
w, h = ban.size
crop_h = int(w * 500 / 1400)
ban = ban.crop((0, (h - crop_h) // 2, w, (h + crop_h) // 2)).resize((1400, 500), Image.LANCZOS)
ban = ban.convert('RGBA')
ov = Image.new('RGBA', ban.size, (0, 0, 0, 0))
d = ImageDraw.Draw(ov)
gw = int(1400 * 0.55)
for x in range(gw):
    a = int(150 * (1 - x / gw))
    d.line([(x, 0), (x, 500)], fill=(8, 12, 20, a))
ban = Image.alpha_composite(ban, ov)
d = ImageDraw.Draw(ban)
try:
    f1 = ImageFont.truetype(r'C:\Windows\Fonts\seguiwb.ttf', 72)
    f2 = ImageFont.truetype(r'C:\Windows\Fonts\segui.semilight.ttf', 30)
except OSError:
    f1 = ImageFont.truetype(r'C:\Windows\Fonts\arialbd.ttf', 72)
    f2 = ImageFont.truetype(r'C:\Windows\Fonts\arial.ttf', 30)
d.text((60, 150), 'FirstCoat', font=f1, fill=(230, 240, 250, 255))
d.text((64, 250), 'First-Layer Adhesion Film Generator for 3D Printing', font=f2, fill=(63, 182, 139, 255))
d.text((64, 300), 'Say goodbye to raft. Keep every bottom smooth, flat and true.', font=f2, fill=(139, 148, 158, 255))
ban.convert('RGB').save(os.path.join(repo, 'assets', 'banner.png'))
print('banner done', ban.size)

