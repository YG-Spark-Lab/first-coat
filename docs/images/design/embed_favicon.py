# -*- coding: utf-8 -*-
"""Embed favicon (base64 data URI) into firstcoat.py: <link> in head + header logo img."""
import io, os

repo = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
b64 = open(os.path.join(repo, 'assets', 'favicon_b64.txt')).read().strip()
data_uri = 'data:image/png;base64,' + b64

target = os.path.join(repo, 'firstcoat.py')
src = open(target, encoding='utf-8').read()

# 1) favicon link after <title>
title_tag = '<title>FirstCoat — 首层附着膜生成器</title>'
assert title_tag in src, 'title tag not found'
if 'rel="icon"' not in src:
    src = src.replace(title_tag, title_tag + '\n<link rel="icon" type="image/png" href="' + data_uri + '">')

# 2) header logo before the FirstCoat wordmark
old_h1 = "<h1>FirstCoat <span>v''' + VERSION + r'''"
assert old_h1 in src, 'h1 not found'
new_h1 = ("<img src=\"" + data_uri + "\" alt=\"\" style=\"height:30px;width:30px;border-radius:7px;vertical-align:middle;margin-right:9px\">")
new_h1 += old_h1
src = src.replace(old_h1, new_h1)

open(target, 'w', encoding='utf-8').write(src)
print('embedded, new size:', len(src))

