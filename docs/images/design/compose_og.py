# -*- coding: utf-8 -*-
"""GitHub social share card (OG image): 1200x600 with logo + tagline."""
from PIL import Image, ImageDraw, ImageFont
import os

repo = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
ban = Image.open(os.path.join(repo, 'assets', 'banner_raw.png')).convert('RGB').resize((1200, 600), Image.LANCZOS)
logo = Image.open(os.path.join(repo, 'assets', 'logo.png')).convert('RGB').resize((140, 140), Image.LANCZOS)
ban.paste(logo, (60, 120))
try:
    f1 = ImageFont.truetype(r'C:\Windows\Fonts\seguiwb.ttf', 64)
    f2 = ImageFont.truetype(r'C:\Windows\Fonts\segui.semilight.ttf', 26)
    f3 = ImageFont.truetype(r'C:\Windows\Fonts\seguiui.ttf', 20)
except OSError:
    f1 = ImageFont.truetype(r'C:\Windows\Fonts\arialbd.ttf', 64)
    f2 = ImageFont.truetype(r'C:\Windows\Fonts\arial.ttf', 26)
    f3 = f2
d = ImageDraw.Draw(ban)
d.text((225, 135), 'FirstCoat', font=f1, fill=(230, 240, 250, 255))
d.text((228, 225), 'First-Layer Adhesion Film Generator for 3D Printing', font=f2, fill=(63, 182, 139, 255))
d.text((228, 275), 'Raft-like adhesion. Smooth bottoms. Zero Z penalty.', font=f3, fill=(139, 148, 158, 255))
d.text((60, 530), 'github.com/YG-Spark-Lab/first-coat  ·  MIT License', font=f3, fill=(110, 118, 129, 255))
ban.save(os.path.join(repo, 'assets', 'og-image.png'))
print('og-image.png done', ban.size)

