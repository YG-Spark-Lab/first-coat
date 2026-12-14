# -*- coding: utf-8 -*-
# 第 56 轮冒烟测试：/api/upload 体积上限（413 前置拒绝）+ 分块落盘完整性。
# 用法：先以 FF_PORT=18799 启动 firstcoat.py，再跑本脚本。
import http.client
import json
import socket
import sys

PORT = 18799

TET_STL = b"""solid tet
facet normal 0 0 0
 outer loop
  vertex 0 0 0
  vertex 10 0 0
  vertex 0 10 0
 endloop
endfacet
facet normal 0 0 0
 outer loop
  vertex 0 0 0
  vertex 10 0 0
  vertex 0 0 10
 endloop
endfacet
facet normal 0 0 0
 outer loop
  vertex 0 0 0
  vertex 0 10 0
  vertex 0 0 10
 endloop
endfacet
facet normal 0 0 0
 outer loop
  vertex 10 0 0
  vertex 0 10 0
  vertex 0 0 10
 endloop
endfacet
endsolid tet
"""

fails = []


def check(name, ok, detail=''):
    print(('[PASS] ' if ok else '[FAIL] ') + name + (' ' + detail if detail else ''))
    if not ok:
        fails.append(name)


def raw_post(path, content_length, body=b''):
    """发原始 HTTP 请求（可伪造 Content-Length），返回 (状态行, 响应体文本)。"""
    s = socket.create_connection(('127.0.0.1', PORT), timeout=15)
    req = (b'POST ' + path.encode() + b' HTTP/1.1\r\n'
           b'Host: 127.0.0.1:' + str(PORT).encode() + b'\r\n')
    if path == '/api/upload':
        req += b'X-Filename: lying.stl\r\n'
    req += b'Content-Length: ' + str(content_length).encode() + b'\r\n\r\n'
    req += body
    s.sendall(req)
    buf = b''
    s.settimeout(10)
    try:
        while True:
            chunk = s.recv(4096)
            if not chunk:
                break
            buf += chunk
    except socket.timeout:
        pass
    s.close()
    head, _, body_txt = buf.partition(b'\r\n\r\n')
    status_line = head.split(b'\r\n', 1)[0].decode('utf-8', 'replace')
    return status_line, body_txt.decode('utf-8', 'replace')


# 1) 正常小文件上传 → 200 ok，落盘字节与发送一致
conn = http.client.HTTPConnection('127.0.0.1', PORT, timeout=20)
body = TET_STL
conn.request('POST', '/api/upload', body=body,
             headers={'X-Filename': 'smoke_tet.stl'})
r = conn.getresponse()
d = json.loads(r.read())
check('normal upload returns ok', r.status == 200 and d.get('ok') is True,
      'status=%s body=%s' % (r.status, d))
uploaded_path = d.get('path') or ''
if d.get('ok'):
    p = d['path']
    with open(p, 'rb') as f:
        on_disk = f.read()
    check('chunked write byte-identical', on_disk == body,
          'sent=%d ondisk=%d' % (len(body), len(on_disk)))
    check('response size field accurate', d.get('size') == len(body),
          'size=%r expect=%d' % (d.get('size'), len(body)))

# 2) 伪造超大 Content-Length（3 GiB）→ 413 前置拒绝，不读包体
sl, bt = raw_post('/api/upload', 3 * 1024 * 1024 * 1024)
check('oversized upload rejected with 413', ' 413 ' in sl or sl.endswith(' 413'),
      sl)
check('413 carries json error', '"error"' in bt, bt[:120])

# 3) 伪造超大 JSON 请求体（20 MiB）到 /api/run → 413
sl, bt = raw_post('/api/run', 20 * 1024 * 1024, body=b'{}')
check('oversized json body rejected with 413', ' 413 ' in sl or sl.endswith(' 413'),
      sl)
check('json 413 carries error', '"error"' in bt, bt[:120])

# 4) 超过单块（1 MiB）的多块上传 → 200 且字节完整
big = TET_STL * 9000  # ~1.9 MiB，跨 2 个以上 1 MiB 块
conn.request('POST', '/api/upload', body=big,
             headers={'X-Filename': 'smoke_big.stl'})
r = conn.getresponse()
d = json.loads(r.read())
check('multi-chunk upload returns ok', r.status == 200 and d.get('ok') is True,
      'status=%s' % r.status)
if d.get('ok'):
    with open(d['path'], 'rb') as f:
        on_disk = f.read()
    check('multi-chunk write byte-identical', on_disk == big,
          'sent=%d ondisk=%d' % (len(big), len(on_disk)))

# 5) 输入路径归属校验（第 64 轮）：上传目录外的任意本地路径 → 403 拒绝
conn.request('POST', '/api/model_info',
             body=json.dumps({'input': r'C:\Windows\System32\config.dll'}),
             headers={'Content-Type': 'application/json'})
r = conn.getresponse()
d = json.loads(r.read())
check('out-of-domain input rejected with 403', r.status == 403 and bool(d.get('error')),
      'status=%s body=%s' % (r.status, str(d)[:120]))

# 6) 合法上传路径 → 200 正向放行（防止守卫误伤正常流程）
if uploaded_path:
    conn.request('POST', '/api/model_info',
                 body=json.dumps({'input': uploaded_path}),
                 headers={'Content-Type': 'application/json'})
    r = conn.getresponse()
    d = json.loads(r.read())
    check('managed upload path accepted', r.status == 200 and 'error' not in d,
          'status=%s body=%s' % (r.status, str(d)[:120]))

print('\n==== %d failure(s) ====' % len(fails))
sys.exit(1 if fails else 0)
