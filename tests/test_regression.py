# -*- coding: utf-8 -*-
"""FirstCoat regression tests.

Generates 3 representative models (holes / large contact face / diagonal edges)
via tests/models/gen_models.py, runs generate_film on each and asserts:
  - output file is produced and non-trivial
  - result mesh is watertight
  - result is a single body (boolean union on)
  - volume increased (film added) and bbox grew by ~outward offset

All paths are relative; models are generated into tests/models/_generated/.

Run:  python tests/test_regression.py
"""
import os
import re
import sys
import json
import shutil
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tests', 'models'))

import gen_models  # noqa: E402
from firstcoat import _host_header_ok, _is_managed_upload, generate_film, load_mesh  # noqa: E402

GEN_DIR = os.path.join(ROOT, 'tests', 'models', '_generated')
os.makedirs(GEN_DIR, exist_ok=True)

CFG = {
    'thickness': 0.1, 'layer': 0.2, 'outward': 7.0, 'mode': 'hull',
    'fill_holes': True, 'boolean_union': True,
    'skip_small': 0.0, 'skip_large': 0.0,
    'orientation': 'original', 'add_film': True, 'output_fmt': 'stl',
}

EXPECTED = {  # from the v1.0.0 format-verification run (inputs)
    'M1': {'dims': (70, 45, 18), 'volume': 22288.73},
    'M2': {'dims': (50, 32, 22), 'volume': 22853.99},
    'M3': {'dims': (51.5, 50, 33), 'volume': 19792.97},
}

failures = []


def check(name, cond, detail=''):
    status = 'PASS' if cond else 'FAIL'
    print('[%s] %s %s' % (status, name, detail))
    if not cond:
        failures.append(name)


def run_one(name):
    print('\n=== %s ===' % name)
    mesh = gen_models.largest_body(gen_models.MODELS[name]())
    mesh.merge_vertices()
    mesh.apply_translation([0, 0, -mesh.bounds[0][2]])
    inp = os.path.join(GEN_DIR, '%s.stl' % name)
    mesh.export(inp)

    exp = EXPECTED[name]
    check('%s input volume' % name,
          abs(mesh.volume - exp['volume']) / exp['volume'] < 0.02,
          'got %.2f, expect ~%.2f' % (mesh.volume, exp['volume']))

    out = os.path.join(GEN_DIR, '%s_filled.stl' % name)
    if os.path.exists(out):
        os.remove(out)
    logs = []
    generate_film(inp, out, dict(CFG), log=logs.append)

    check('%s output exists' % name, os.path.exists(out) and os.path.getsize(out) > 10000)
    res = load_mesh(out)
    check('%s watertight' % name, res.is_watertight)
    check('%s single body' % name, len(res.split()) == 1,
          'bodies=%d' % len(res.split()))
    # 膜厚 0.1mm，体积增量 = 膜外环面积 × 0.1（占比小属正常），只要求确实增加且不离谱
    check('%s volume increased' % name,
          mesh.volume < res.volume < mesh.volume * 1.5,
          'in %.2f -> out %.2f (+%.1f%%)' % (
              mesh.volume, res.volume, (res.volume / mesh.volume - 1) * 100))
    # hull mode + 7mm outward: bbox XY grows by ~14mm total
    d = res.extents - mesh.extents
    check('%s footprint expanded' % name,
          abs(d[0] - 14) < 2 and abs(d[1] - 14) < 2,
          'dxy=(%.2f, %.2f)' % (d[0], d[1]))
    check('%s zero Z penalty' % name, abs(d[2]) < 0.15,
          'dz=%.3f' % d[2])


def run_script_checks():
    """脚本卫生与启动器派生的回归守卫（第 27/28/30/32/35 轮修复）：
    - 仓库根目录所有 .bat/.ps1 及 scripts/ 下发布脚本必须无 BOM、纯 CRLF、纯 ASCII。
      cmd.exe 对 LF 批处理的标签/括号块解析存在版本相关的已知隐患，
      第 27 轮已对 run.bat 立下此规范，第 30 轮补齐 install/setup_env/uninstall。
      PowerShell 在 Windows 上同样以 CRLF 为规范换行（PowerShell#25246：
      LF 脚本的 Authenticode 签名块不被识别），第 32 轮补齐 install/uninstall.ps1；
      纯 ASCII 同时避开 WinPS 5.1 把无 BOM 文件按 ANSI 解码的乱码隐患。
    - run.bat / run_en.bat 含 import 探测（免疫 Microsoft Store python 别名劫持）。
    - build_variants.make_launcher 从仓库 run.bat 派生（SSoT），
      防止内嵌模板再次分叉打出坏启动器。"""
    import build_variants
    with open(os.path.join(ROOT, 'run.bat'), 'rb') as f:
        raw = f.read()
    with open(os.path.join(ROOT, 'run_en.bat'), 'rb') as f:
        raw_en = f.read()
    for name in ('run.bat', 'run_en.bat', 'install.bat',
                 'setup_env.bat', 'uninstall.bat',
                 'install.ps1', 'uninstall.ps1',
                 os.path.join('scripts', 'do_build.ps1'),
                 os.path.join('scripts', 'rebuild_src.ps1'),
                 os.path.join('scripts', 'upload_assets.ps1')):
        with open(os.path.join(ROOT, name), 'rb') as f:
            b = f.read()
        check('%s no BOM' % name, not b.startswith(b'\xef\xbb\xbf'))
        check('%s pure CRLF' % name,
              b'\n' not in b.replace(b'\r\n', b'') and b'\r\n' in b)
        check('%s ASCII' % name, all(c < 128 for c in b))
    probe = b'import numpy,trimesh,shapely,manifold3d'
    check('run.bat import probe', probe in raw)
    check('run_en.bat import probe', probe in raw_en)
    check('run_en.bat targets en', b'%APP_DIR%firstcoat_en.py' in raw_en)
    # 第 48 轮：原守卫 make_launcher(zh)==run.bat 是同义反复（test smell:
    # tautological test）——make_launcher 对 zh 目标执行的是「用原串替换原串」
    # (str.replace(x, x) 恒等)，无论 run.bat 内容如何都恒 PASS，从未有拦截能力。
    # 改为守卫其真正依赖的前提：run.bat 必须含锚点 '%APP_DIR%firstcoat.py'，
    # 否则下方 en 派生的 replace 将无锚可咬、静默打出指向 firstcoat.py 的启动器
    # （en 包里只有 firstcoat_en.py，启动器即失效）。派生正确性仍由 en 侧守卫覆盖。
    check('run.bat contains launcher anchor',
          b'%APP_DIR%firstcoat.py' in raw)
    en = build_variants.make_launcher('firstcoat_en.py')
    check('make_launcher(en) targets en', '%APP_DIR%firstcoat_en.py' in en)
    check('make_launcher(en) keeps probe',
          'import numpy,trimesh,shapely,manifold3d' in en)
    # 第 49 轮：上方 CRLF 守卫查的是「本仓当前文件」，但让任意克隆者在任何
    # core.autocrlf 下都拿到 CRLF 的，是 .gitattributes 的 eol 策略（GitHub
    # 官方文档：text eol=crlf 用于必须 CRLF 的文件）。若该文件被删或 eol 行
    # 被改，bat/ps1 行尾隐患会在他人机器上静默回归而本仓守卫恒绿。
    ga_path = os.path.join(ROOT, '.gitattributes')
    ga_b = b''
    if os.path.isfile(ga_path):
        with open(ga_path, 'rb') as f:
            ga_b = f.read()
    check('.gitattributes present', bool(ga_b))
    check('.gitattributes forces CRLF for *.bat',
          b'*.bat text eol=crlf' in ga_b)
    check('.gitattributes forces CRLF for *.ps1',
          b'*.ps1 text eol=crlf' in ga_b)
    # 第 54 轮：文档化 Release 资产集 = 便携/源码 ZIP + SHA256SUMS.txt
    # （release notes 模板与 docs/github-research.md 均承诺该文件），但
    # upload_assets.ps1 的默认资产曾只 glob *.zip——校验和文件被静默漏传，
    # notes 里的 SHA256SUMS.txt 下载链接将 404、用户无法核验 ZIP 完整性。
    # 锚点取修复新增的行（旧版全文无 SHA256SUMS 字样），防回退到 *.zip-only。
    up_path = os.path.join(ROOT, 'scripts', 'upload_assets.ps1')
    with open(up_path, 'rb') as f:
        up_b = f.read()
    check('upload_assets.ps1 uploads SHA256SUMS.txt by default',
          b"SHA256SUMS.txt" in up_b
          and b"Join-Path $Dist 'SHA256SUMS.txt'" in up_b)
    # 第 79 轮：upload_assets.ps1 曾吞掉单资产上传失败——4 次重试耗尽后只打印
    # FAIL 并继续下一个，脚本最后一条语句是 Write-Output "ALL DONE"，退出码恒 0。
    # 调用方（或未来的发布自动化）检查 $LASTEXITCODE 会误判全部资产已上传。
    # PowerShell 通行口径（StackOverflow/28724388、Microsoft About_Exiting）：
    # 脚本失败须 exit 非零。现已收集失败资产并在末尾 exit 1，ALL DONE 只在全部
    # 成功时打印。锚点：失败收集变量在场 + 缩进语句形态的 exit 1 必须位于
    # Write-Output "ALL DONE" 成功横幅之前（顺序反了等于失败后仍打印成功语，
    # 与旧缺陷同义）。锚点取语句形态而非裸字面量：本轮实证过注释文字里的
    # 同名字样会撞锚点（首版注释含 exit 1 / ALL DONE 致守卫自伤恒红），
    # 语句形态（4 空格缩进的 exit 1、带 Write-Output 前缀的横幅）不会被注释误伤。
    check('upload_assets.ps1 exits non-zero when any asset fails',
          b'$failedAssets' in up_b
          and up_b.index(b'    exit 1') < up_b.index(b'Write-Output "ALL DONE"'))
    # 第 80 轮：upload_assets.ps1 曾对一切异常 4×20s 无差别重试——401(token 失效)、
    # 403(无权限)、404(ReleaseId 错误)、422(同名资产已存在) 等客户端错误重试也
    # 必然失败，每资产白等 80s 且把真实错误埋进 retry 行。已从异常提取 HTTP 状态码
    # (PS 5.1 WebException 与 pwsh 7 HttpResponseException 均走 .Response.StatusCode，
    # 网络层失败无 Response 保持 $null 仍走重试)，4xx 除 429 外快速失败；429 限流与
    # 5xx 属瞬时错误保持原有重试退避。锚点取条件语句与状态提取两行的独有形态，
    # 注释文字不复制锚点串（第 79 轮教训）。
    check('upload_assets.ps1 fast-fails on 4xx client errors (except 429)',
          b'$sc -ge 400 -and $sc -lt 500 -and $sc -ne 429' in up_b
          and b'[int]$_.Exception.Response.StatusCode' in up_b)
    # 第 73 轮：build_variants.py 的 runtime 拷贝进度打印曾硬编码「(539MB)」，
    # 而 runtime 体积随依赖增删浮动（第 71 轮实测 540.9MB、本轮实测 567.2MB），
    # 硬编码数字两轮之内即失真。已改为拷贝前实测目录体积；此守卫锚定「打印在、
    # 且括号内无硬编码 MB 数字」，防回退到写死数字（\d+MB 匹配 539MB 但不误伤
    # %.0fMB 占位符——0 后跟 f 而非 M）。
    bv_path = os.path.join(ROOT, 'build_variants.py')
    with open(bv_path, 'rb') as f:
        bv_b = f.read()
    m = re.search(rb"copying runtime \(([^)]*)\)", bv_b)
    check('build_variants runtime size print present', bool(m))
    check('build_variants runtime size not hardcoded',
          bool(m) and not re.search(rb'\d+MB', m.group(1)))
    # 第 74 轮：docs/images/design/ 三个品牌资产脚本（compose_brand /
    # compose_og / embed_favicon）的 repo 根定位只上跳两级（'..', '..'），而
    # 脚本位于 docs/images/design/（三级深），实际落在 docs/——所有 assets/
    # 输入指向不存在的 docs/assets/，三脚本自首次提交（34fd725）起即不可运行
    # （FileNotFoundError）。og-image.png 里的仓库地址也因此停在无 owner 的
    # 占位值 github.com/first-coat，真实 remote 是 YG-Spark-Lab/first-coat。
    # 守卫一（功能性）：按各脚本源码的 os.path.join(dirname(abspath(__file__)),
    # '..'×N) 实际解析根目录并断言 == 本仓 ROOT，防 '..' 数量回退。
    # 守卫二（锚点）：compose_og.py 的仓库地址必须带 owner，且全文不得再出现
    # 裸 github.com/first-coat（该子串在正确写法中不存在，不会误判）。
    for _script, _anchor in (('compose_brand.py', 'assets/logo.png'),
                             ('compose_og.py', 'assets/banner_raw.png'),
                             ('embed_favicon.py', 'firstcoat.py')):
        _p = os.path.join(ROOT, 'docs', 'images', 'design', _script)
        with open(_p, encoding='utf-8') as _f:
            _src = _f.read()
        _m = re.search(r"os\.path\.join\(\s*os\.path\.dirname\(\s*"
                       r"os\.path\.abspath\(__file__\s*\)\s*\)"
                       r"((?:\s*,\s*'[^']*')*)\s*\)", _src)
        check('%s repo-root join present' % _script, bool(_m))
        _ups = _m.group(1).count("'..'") if _m else 0
        _root = os.path.abspath(
            os.path.join(ROOT, 'docs', 'images', 'design', *['..'] * _ups))
        check('%s repo root resolves to repo root' % _script,
              _root == ROOT, 'ups=%d resolved=%s' % (_ups, _root))
        check('%s input anchor exists' % _script,
              os.path.isfile(os.path.join(ROOT, _anchor)))
    with open(os.path.join(ROOT, 'docs', 'images', 'design',
                           'compose_og.py'), encoding='utf-8') as _f:
        _og_src = _f.read()
    check('compose_og.py repo URL carries owner',
          'github.com/YG-Spark-Lab/first-coat' in _og_src
          and 'github.com/first-coat' not in _og_src)
    # 守卫三：GitHub 社交预览图官方上限 1 MB（docs.github.com social-media-
    # preview），超限则无法在仓库设置中上传；1200x600 满足其 640x320 最低尺寸。
    _og_png = os.path.join(ROOT, 'assets', 'og-image.png')
    check('og-image.png within GitHub 1MB social-preview limit',
          os.path.isfile(_og_png)
          and os.path.getsize(_og_png) < 1024 * 1024,
          '%d bytes' % (os.path.getsize(_og_png)
                        if os.path.isfile(_og_png) else -1))
    # 第 75 轮：install.bat 的依赖安装嵌套在 if 括号块内，嵌套判断曾用
    # %errorlevel%——cmd 对括号块整体在解析期展开一次，该值定格为块外 python
    # 探测的非零退出码，导致清华源装成功后仍无条件再跑官方源 pip install
    # （本机实测：镜像 exit 0 仍走回退分支；pypi.org 对国内用户常超时）。
    # 已改关键字形式 if errorlevel 1（执行期判定，同 run.bat 的
    # if not errorlevel 1 口径）。不用延迟展开：install.bat 有两处 echo 含
    # 感叹号（available! / complete!），实测启用延迟展开会被吞。锚点：
    # 关键字形式恰好 2 处（第 83 轮起：嵌套回退 + install.ps1 结果检查，
    # 第二处见下方第 83 轮块）；`if %errorlevel% neq 0 (` 恰好 1 处（外层
    # 依赖探测，顶层语句本身正确），嵌套判断若回退到 %errorlevel% 计数变 2 即红。
    with open(os.path.join(ROOT, 'install.bat'), 'rb') as f:
        ib = f.read()
    check('install.bat failure checks use errorlevel keyword form',
          ib.count(b'if errorlevel 1 (') == 2)
    check('install.bat nested fallback not parse-time %errorlevel%',
          ib.count(b'if %errorlevel% neq 0 (') == 1)
    # 第 78 轮：where python 命中不等于真有系统 Python——Microsoft Store 应用
    # 执行别名（WindowsApps\python.exe 0KB stub）同样让 where 成功，但探测无
    # stdout 输出，落入同一分支。旧文案 "system Python found but dependencies
    # missing" 在纯别名场景下误导用户（实际根本没有系统 Python）。
    # 锚点：准确文案在场 + 旧误导文案离场。
    check('install.bat Store-alias branch message accurate',
          b'no usable system Python' in ib
          and b'system Python found but dependencies missing' not in ib)
    # 第 83 轮：install.ps1 对快捷方式创建失败零上报——Save() 抛 COM 异常时
    # 脚本以未捕获错误终止，而 PowerShell 未捕获的终结错误仍以退出码 0 结束
    # （本机实测：向不存在目录 Save 抛 DirectoryNotFoundException 后
    # EXITCODE=0），install.bat 紧随其后的成功横幅遂无条件打印：用户以为
    # 装完，实际快捷方式一个都没有（同第 75/79/81 轮吞失败误导模式，
    # install.ps1 是最后一个带此模式的用户入口脚本）。已修：run.bat 预检 +
    # 每个快捷方式 Save 后复核落盘，任一失败以码 1 结束；install.bat 在
    # 调用后加关键字形式失败分支。锚点取语句形态，注释不含锚点串
    # （第 79 轮教训）。
    with open(os.path.join(ROOT, 'install.ps1'), 'rb') as f:
        ips1 = f.read()
    _exit1 = sum(1 for ln in ips1.split(b'\n') if ln.strip() == b'exit 1')
    check('install.ps1 verifies each shortcut on disk',
          ips1.count(b'Test-Path') >= 2)
    check('install.ps1 leaves code 1 on both failure paths',
          _exit1 == 2)
    check('install.bat surfaces install.ps1 failure',
          b'ERROR: shortcut creation failed' in ib)
    # 第 81 轮：setup_env.bat 对 pip 失败重试后不再判定 errorlevel——清华源与
    # 官方源双双失败时仍打印 Done!，用户以为依赖已装好，运行主程序才报缺包
    # 并被告知「请运行 setup_env.bat」，陷入死循环（同第 79 轮 upload_assets
    # 吞失败的误导模式）。已补 if errorlevel 1 失败分支：明确报错并 exit /b 1。
    # 外层 if %errorlevel% neq 0 ( 是顶层语句，解析期展开正确，不需改动。
    # 锚点：关键字形式失败分支恰好 1 处 + exit /b 1 在场。
    with open(os.path.join(ROOT, 'setup_env.bat'), 'rb') as f:
        se = f.read()
    check('setup_env.bat reports failure when both indexes fail',
          se.count(b'if errorlevel 1 (') == 1
          and b'exit /b 1' in se)
    # 第 82 轮：do_build.ps1 是四个便携 ZIP 的构建入口，却无版本透传——
    # rebuild_src.ps1 有 [-Version]，两个构建入口版本口径分叉。
    # build_variants.py 自第 45 轮起就警告：忘传版本会打出默认版本 ZIP，
    # 与 tag 派生的 release notes 下载链接错配。已补 [-Version] 并经数组
    # splatting 转发（about_Splatting：路径含空格仍为单一参数）。
    # 锚点：param 含 [string]$Version + 转发数组含 '--version' 元素；
    # 用法行与注释均不含这两个锚点串（第 79 轮教训）。
    with open(os.path.join(ROOT, 'scripts', 'do_build.ps1'), 'rb') as f:
        db = f.read()
    check('do_build.ps1 forwards release version to builder',
          b'[string]$Version' in db and b"'--version'" in db)


def run_workflow_checks():
    """Release workflow 守卫（第 31 轮修复）：
    - release notes 步骤不得再追加 $GITHUB_EVENT_PATH——那只是本地事件负载
      副本，对 GitHub Release 无任何作用（第 31 轮修复的空操作反模式）。
    - notes 必须落成真实文件 release-notes.md 并作为 artifact 上传，
      供维护者手动附带本地构建的 ZIP 时复用。
    - 资产名模板不得出现双 v（GITHUB_REF_NAME 已含前导 v，如 v1.0.1）。
    - PyYAML 可用时额外做整文件解析与步骤存在性校验。"""
    path = os.path.join(ROOT, '.github', 'workflows', 'release.yml')
    with open(path, encoding='utf-8') as f:
        text = f.read()
    check('release.yml no GITHUB_EVENT_PATH write',
          '>> $GITHUB_EVENT_PATH' not in text)
    check('release.yml writes notes file',
          'release-notes.md' in text)
    check('release.yml uploads notes artifact',
          'first-coat-release-notes' in text)
    check('release.yml no double-v asset name',
          'FirstCoat-v$ref' not in text
          and 'FirstCoat-v${{ github.ref_name }}' not in text)
    # 第 47 轮：notes 模板须与文档化 Release 策略同源（docs/github-research.md
    # 「Release 策略」：功能列表+下载+已知问题；资产 = 便携 ZIP + 源码 zip +
    # SHA256SUMS.txt）。此前模板只列 4 个便携 ZIP 且笼统一句描述——下载者分不出
    # full 与 STL-only，source zip 漏列，每次发版还需手写骨架。锚点取模板独有
    # 字符串（注释与其他步骤均不含），避免第 43/44 轮式过宽误判。
    check('release.yml notes lists source zip',
          'first-coat-$ref-source.zip' in text)
    check('release.yml notes distinguishes full vs STL-only editions',
          'full edition' in text and 'STL-only edition' in text)
    check('release.yml notes has Highlights and Known issues sections',
          '## Highlights' in text and '## Known issues' in text)
    # 第 37 轮：两个 workflow 均须显式声明最小权限（GitHub secure-use 指南）。
    # 缺省 GITHUB_TOKEN 继承仓库级权限（通常含写），CI 只需读、发版只需读+artifact。
    check('release.yml declares least-privilege permissions',
          'permissions:' in text
          and 'contents: read' in text and 'actions: write' in text)
    ci_path = os.path.join(ROOT, '.github', 'workflows', 'ci.yml')
    with open(ci_path, encoding='utf-8') as f:
        ci = f.read()
    check('ci.yml declares least-privilege permissions',
          'permissions:' in ci and 'contents: read' in ci)
    # 第 38 轮：GitHub 于 2026-09-23 从托管 runner 移除 Node 20，node20 时代
    # 的 action 主版本（checkout@v4 / setup-python@v5 / upload-artifact@v4,v5）
    # 已无法启动。守卫禁止回退到这些版本（changelog 2026-09-24）。
    # 只扫描 uses: 行，注释里提及旧版本号不算回退。
    # 第 50 轮：步骤的 uses 键有两种合法 YAML 形态——单键步「- uses: x@vN」
    # 与多键步「- name: x」换行后独占一行的「uses: x@vN」（docs.github.com
    # workflow-syntax 官方示例即后者）。旧过滤只收前者，而 release.yml 的
    # 两处 upload-artifact@v6 均为后者，下方 v4/v5 回退检查对其完全失明
    # （篡改实证：@v6 回退 @v5 旧过滤不报、新过滤即红）。两形态都收；
    # 注释行以 # 开头、不会命中，排除注释的初衷不变。
    def uses_only(yaml_text):
        return '\n'.join(l for l in yaml_text.splitlines()
                         if l.strip().startswith('- uses:')
                         or l.strip().startswith('uses:'))
    ci_uses = uses_only(ci)
    rel_uses = uses_only(text)
    check('ci.yml free of Node20-era action versions',
          'checkout@v4' not in ci_uses and 'setup-python@v5' not in ci_uses)
    check('release.yml free of Node20-era action versions',
          'checkout@v4' not in rel_uses and 'setup-python@v5' not in rel_uses
          and 'upload-artifact@v4' not in rel_uses
          and 'upload-artifact@v5' not in rel_uses)
    # 第 96 轮：2026-12-15 用户拍板把 upload-artifact 由 v6 升到 v7（v7 无破坏性
    # 上传变更，actions/upload-artifact issue #776；两步 inputs 均未改）。守卫
    # 钉死「恰好两处 v7」并禁止回退 v4/v5/v6：日后有人按「能用就别动」把 uses
    # 改回旧主版本时，这里必须响，而不是静默降级。
    check('release.yml pins upload-artifact v7 on both steps',
          rel_uses.count('upload-artifact@v7') == 2
          and 'upload-artifact@v6' not in rel_uses)
    # 第 42 轮：两个 workflow 均须声明 job 级 timeout-minutes。缺省 360 分钟
    # （docs.github.com workflow-syntax-for-github-actions），挂起任务会占住
    # runner 与账单分钟数长达 6 小时。按行匹配，防回退到无超时状态。
    # 第 51 轮：①清理第 50 轮挂起的死条件——strip 后行首已是
    # 'timeout-minutes:' 就不可能同时以 '#' 开头，and 后半支恒真；
    # ②timeout-minutes 是按 job 的语义（StackOverflow/72900262：timeout 只能
    # 设在 job/step 级、无 workflow 级；zizmor #1023 亦把「每 job 必须有
    # timeout-minutes」列为静态检查规则）。旧 any() 只要求「至少一个 job」声明：
    # 当前两文件各只有 1 个 job 故恒真，一旦新增第 2 个 job 忘写超时，守卫照绿、
    # 新 job 静默回到 360 分钟缺省。逐 job 精确校验见下方 yaml 段；本 any()
    # 文本守卫保留为无 PyYAML 环境（本地裸 Python；CI 经 requirements-dev.txt
    # 已装 PyYAML，yaml 段常态生效）的兜底。
    def job_timeout_declared(yaml_text):
        return any(l.strip().startswith('timeout-minutes:')
                   for l in yaml_text.splitlines())
    check('ci.yml declares job timeout-minutes', job_timeout_declared(ci))
    check('release.yml declares job timeout-minutes',
          job_timeout_declared(text))
    # 第 67 轮：UI 是一个内嵌在 Python 原始字符串（HTML_PAGE = r'''...'''）里的
    # <script> 块，py_compile 与 Python 回归对内嵌 JS 的语法错误完全失明
    # （第 57/65/66 轮的前端改动靠人工 node --check 兜底，忘跑即带病入库）。
    # ci.yml 须固定执行 tests/check_embedded_js.js：用 node:vm 的 new vm.Script
    # 只编译、不执行两版内嵌 JS（Node 22/24 预装于托管 runner，Node 20 已于
    # 2026-09-23 移除，见上方第 38 轮注释）。守卫同时锚定「不执行」语义：
    # runIn* 会真正运行页面代码（含 fetch 与 DOM 访问），在 CI 里必抛异常。
    check('ci.yml runs embedded JS syntax check',
          'node tests/check_embedded_js.js' in ci)
    # 第 84 轮：release.yml 是 tag 触发、发布前最后一道闸，却缺了第 67/77 轮
    # 只加进 ci.yml 的两道语法门禁——tag 打在 CI 被跳过/取消（ci.yml 对同 ref
    # 的后续运行 cancel-in-progress）的提交上时，带语法错误的内嵌 JS 或 .ps1
    # 会直通发布。两文件须同口径，守卫各自独立锚定，防单侧回退。
    check('release.yml runs embedded JS syntax check',
          'node tests/check_embedded_js.js' in text)
    jschk_path = os.path.join(ROOT, 'tests', 'check_embedded_js.js')
    with open(jschk_path, encoding='utf-8') as f:
        jschk = f.read()
    check('check_embedded_js.js compiles both variants without executing',
          'new vm.Script(' in jschk
          and 'firstcoat.py' in jschk and 'firstcoat_en.py' in jschk
          and 'runInThisContext' not in jschk
          and 'runInNewContext' not in jschk)
    # 第 77 轮：install/uninstall/scripts 共 5 个 .ps1 此前零语法校验（第 30/32 轮
    # 只规范化行尾编码，未验语法）——解析错误只会在用户双击脚本时才暴露。
    # ci.yml 须用 Parser::ParseFile 静态解析全部 *.ps1：只解析、不执行
    # （Microsoft docs: System.Management.Automation.Language.Parser），CI 里安全。
    # 与第 67 轮同理，守卫锚定「解析在场 + 不执行 + 出错即红」三层语义：
    # -File 或 & 调用会真跑安装脚本（CI 里产生副作用），故取反向锚。
    def ps1_step_block(yaml_text):
        lines = yaml_text.splitlines()
        for i, l in enumerate(lines):
            if 'Syntax-check PowerShell' in l:
                blk = [l]
                for l2 in lines[i + 1: i + 30]:
                    if l2.strip().startswith('- name:'):
                        break
                    blk.append(l2)
                return '\n'.join(blk)
        return ''
    ps1_step = ps1_step_block(ci)
    check('ci.yml syntax-checks all PowerShell scripts',
          'ParseFile' in ps1_step and '*.ps1' in ps1_step)
    # 反向锚只认「真执行脚本」的形态：pwsh/powershell 带参数调起、& 调用、IEX。
    # 两个实测误伤须避开：Get-ChildItem -File 是合法参数；'shell: pwsh' 是
    # shell 声明非调起——故调起形态要求解释器名后跟参数（\s+-）。
    check('ci.yml PowerShell check parses without executing',
          bool(ps1_step) and 'exit 1' in ps1_step
          and not re.search(r'\b(pwsh|powershell)\s+-', ps1_step)
          and 'Invoke-Expression' not in ps1_step
          and '& $f' not in ps1_step)
    # 第 84 轮：release.yml 同口径（见上方 JS 门禁注释），复用同一块抽取器。
    ps1_rel_step = ps1_step_block(text)
    check('release.yml syntax-checks all PowerShell scripts',
          'ParseFile' in ps1_rel_step and '*.ps1' in ps1_rel_step)
    check('release.yml PowerShell check parses without executing',
          bool(ps1_rel_step) and 'exit 1' in ps1_rel_step
          and not re.search(r'\b(pwsh|powershell)\s+-', ps1_rel_step)
          and 'Invoke-Expression' not in ps1_rel_step
          and '& $f' not in ps1_rel_step)
    # 第 87 轮：Parser 闸（第 77/84 轮）只证明脚本「在 CI runner 的 pwsh(7) 下能解析」，
    # 而 install.bat 是用 powershell.exe（Windows PowerShell 5.1，install.bat 第 64 行）
    # 调起 install.ps1 的——PS7 独有语法（三元 ? :、?? 、管道链 && / ||）能过全部既有闸，
    # 却在用户机首次双击即崩。新增 PSScriptAnalyzer 静态分析（微软官方规则
    # PSUseCompatibleSyntax 专查此类，默认禁用，须 Rules 里 Enable=$true +
    # TargetVersions）；版本钉死 1.25.0，新版加规则不会突红 CI，升级是显式改动、由
    # 下方守卫锚定。规则面为「正确性子集」：14 条 IncludeRules 只收 bug 形态规则，
    # PSAvoidUsingWriteHost 等咨询/风格类刻意不收（安装脚本的 Write-Host 是有意的
    # 交互控制台输出，收进门禁只会把门禁训练成摆设）。两 workflow 同文镜像。
    def pssa_step_block(yaml_text):
        lines = yaml_text.splitlines()
        for i, l in enumerate(lines):
            if 'Static-analyze PowerShell scripts' in l:
                blk = [l]
                for l2 in lines[i + 1: i + 60]:
                    if l2.strip().startswith('- name:'):
                        break
                    blk.append(l2)
                return '\n'.join(blk)
        return ''
    pssa_ci = pssa_step_block(ci)
    pssa_rel = pssa_step_block(text)
    check('ci.yml static-analyzes PS scripts with pinned PSScriptAnalyzer',
          bool(pssa_ci)
          and 'Install-Module PSScriptAnalyzer -RequiredVersion 1.25.0' in pssa_ci
          and 'Invoke-ScriptAnalyzer' in pssa_ci
          and 'exit 1' in pssa_ci)
    check('ci.yml analyzer enables PS 5.1 syntax-compat rule',
          bool(pssa_ci)
          and "TargetVersions = @('5.1')" in pssa_ci
          and 'PSUseCompatibleSyntax' in pssa_ci
          and 'Enable = $true' in pssa_ci)
    check('ci.yml analyzer runs a curated correctness subset',
          bool(pssa_ci) and 'IncludeRules' in pssa_ci
          and 'PSPossibleIncorrectComparisonWithNull' in pssa_ci
          and 'PSAvoidUsingWriteHost' not in pssa_ci)
    check('ci.yml analyzer never executes the scripts it inspects',
          bool(pssa_ci)
          and not re.search(r'\b(pwsh|powershell)\s+-', pssa_ci)
          and 'Invoke-Expression' not in pssa_ci
          and '& $f' not in pssa_ci)
    check('release.yml mirrors the PSScriptAnalyzer step verbatim',
          bool(pssa_rel) and pssa_rel == pssa_ci)
    # 第 88 轮：内嵌 JS 中英双语「逻辑结构」同步守卫（第 86 轮决策⑥方案 B，零依赖）。
    # 双语内嵌 JS 靠人工镜像，Python token 守卫看不到 HTML_PAGE 字符串内部（第 65 轮
    # 发现），函数级漂移历来无闸。tests/check_js_parity.js 以行锚定模式抽结构骨架逐
    # 维度比对中英。两个 workflow 都必须跑它（tag 可绕过 CI，沿用第 84 轮口径），步体
    # 逐字 parity 防单侧回退（第 84/85/87 轮同型教训）。守卫脚本本体锚定「纯文本抽取、
    # 绝不执行」，并要求防哑化下界在场：将来重构把抽取模式漂移掉时守卫响着死掉，
    # 而不是静默退化成摆设（第 58 轮死守卫教训）。
    check('ci.yml runs embedded JS zh/en parity check',
          'node tests/check_js_parity.js' in ci)
    check('release.yml runs embedded JS zh/en parity check',
          'node tests/check_js_parity.js' in text)
    def jsp_step_block(yaml_text):
        lines = yaml_text.splitlines()
        for i, l in enumerate(lines):
            if 'Check embedded JS zh/en structural parity' in l:
                blk = [l]
                for l2 in lines[i + 1: i + 20]:
                    s2 = l2.strip()
                    # 只取步体自身（name/run 行）：空行与注释属于各文件本地语境，
                    # 不参与逐字比对（ci 与 release 的邻接注释文案本就不同文）
                    if s2.startswith('- name:') or not s2 or s2.startswith('#'):
                        break
                    blk.append(l2)
                return '\n'.join(blk)
        return ''
    jsp_ci = jsp_step_block(ci)
    jsp_rel = jsp_step_block(text)
    check('release.yml mirrors the JS parity step verbatim',
          bool(jsp_ci) and jsp_rel == jsp_ci)
    jsp_path = os.path.join(ROOT, 'tests', 'check_js_parity.js')
    with open(jsp_path, encoding='utf-8') as f:
        jsp = f.read()
    check('check_js_parity.js extracts structure without executing',
          'firstcoat.py' in jsp and 'firstcoat_en.py' in jsp
          and 'getElementById' in jsp and 'querySelector' in jsp
          and 'addEventListener' in jsp
          and 'EXTRACTION-FAILED' in jsp
          and "require('vm')" not in jsp
          and 'runInThisContext' not in jsp
          and 'runInNewContext' not in jsp
          and 'eval(' not in jsp)
    # 第 43 轮：REVIEW_LOG 轮次标题必须顶格。第 40/41 轮之间曾缺失换行，
    # 「## 第 41 轮」被粘进上一行行末（- 状态：PASS## 第 41 轮），Markdown 不再
    # 将其渲染为标题，grep/锚点导航断裂。
    # 第 44 轮修正：初版「含 ## 第  即须行首」过宽——第 43 轮条目正文引用该
    # 缺陷时写的「## 第 41 轮」以」收尾、不带（标题），被自家守卫判 FAIL
    # （条目入库后此守卫恒红，CI 回归自 95fbf55 起即失败）。收紧为真实标题
    # 形态「## 第 N 轮（」：被粘行的真标题必含（标题），正文引用不含。
    log_path = os.path.join(ROOT, 'docs', 'REVIEW_LOG.md')
    with open(log_path, encoding='utf-8') as f:
        bad_headings = [l for l in f.read().splitlines()
                        if re.search(r'## 第 \d+ 轮（', l)
                        and not l.startswith('## 第 ')]
    check('REVIEW_LOG round headings start at line begin',
          not bad_headings, repr(bad_headings[:1]))
    # 第 44 轮：Source artifact 必须是完整源码快照。此前只列 6 个核心文件，
    # 缺 tests/、scripts/、build_variants.py、.github/ 与安装脚本——名为 source
    # 实为残包，下载者无法构建。upload-artifact v4.4.0+ 默认跳过 dotfile
    # （防凭据误传），.github/ 与 .gitattributes 须靠 include-hidden-files: true
    # 才会收入（本仓 dotfiles 无密钥，.gitignore 已排除 .env/*.pem/*.key）。
    # 锚点取新内容独有字符串；'build_variants.py' 同时出现在 notes 正文里，不可用。
    check('release.yml source artifact is a complete snapshot',
          'include-hidden-files: true' in text
          and '.github/' in text
          and '!tests/models/_generated/' in text)
    # 第 45 轮：release notes 的资产名由 git tag（GITHUB_REF_NAME）派生，实际 ZIP
    # 名由 build_variants.py 的版本号决定。两者只在「打 tag 时同步传 --version」
    # 才一致，否则 notes 会链向不存在的文件名（如 tag v1.0.1 却打出 v1.0.0 的包）。
    # 故 build_variants.py 必须支持 --version / FIRSTCOAT_VERSION 覆盖，使 tag 成为
    # 版本单一事实源；且资产名模板须保留字面量 'v' 前缀，与 tag 派生的 notes 对齐
    # （notes 侧由上面的 no-double-v 守卫保证不加字面 v，二者各持一个 v 才吻合）。
    bv_path = os.path.join(ROOT, 'build_variants.py')
    with open(bv_path, encoding='utf-8') as f:
        bv = f.read()
    check('build_variants.py supports --version override',
          "'--version'" in bv and 'FIRSTCOAT_VERSION' in bv)
    check('build_variants.py asset names keep leading v (match tag-derived notes)',
          'FirstCoat-v%s' in bv and 'first-coat-v%s-source' in bv)
    # 第 85 轮：Source artifact 与 build_variants.py 的 source-zip 定义同源。
    # 第 44 轮守卫只锚定目录级完整性，根文件仍靠手工枚举——requirements-dev.txt
    # 因此漏列：两个 workflow 的依赖安装步骤都是 pip install -r
    # requirements-dev.txt，artifact 缺了它，下载者无法照跑回归测试，与注释里
    # 「mirrors build_variants.py's source-zip definition」的声明矛盾。平台无兜底：
    # upload-artifact 的 if-no-files-found 仅在全部路径零匹配时触发，部分缺失静默
    # 通过（actions/upload-artifact issue #110 同口径）。守卫以 build_variants.py
    # 的 skip_names 为事实源：ROOT 下每个未被跳过的根文件都必须列进 path 块，
    # 今后新增根文件忘列会在此红掉。
    m_art = re.search(r'name: Source artifact.*?path: \|(.*?)\n\s*- name:',
                      text, re.S)
    check('release.yml Source artifact step has a path block',
          m_art is not None)
    if m_art:
        listed = {ln.strip() for ln in m_art.group(1).splitlines()}
        m_skip = re.search(r'skip_names = \{([^}]*)\}', bv)
        skip_names = set(re.findall(r"'([^']+)'", m_skip.group(1))) \
            if m_skip else set()
        missing = [f for f in sorted(os.listdir(ROOT))
                   if os.path.isfile(os.path.join(ROOT, f))
                   and f not in skip_names and f not in listed]
        check('release.yml source artifact lists every root-level source file',
              not missing, 'missing: %r' % missing)
    # 第 86 轮：源码包排除判断曾按磁盘上的整条路径分量比对，检出目录若恰好
    # 落在某个与排除项同名的祖先前缀之下，源码包会被打成空包且毫无报错
    # （第 85 轮待完善②）。已改为只看仓库根之下的相对分量，并把过滤逻辑抽成
    # 可单独调用的函数。守卫一为源码锚点：排除判断须读相对分量，且旧的整条
    # 路径分量写法不得残留。锚点取语句形态，本注释不含锚点串（第 79 轮教训）。
    check('build_variants source filter decides on relative components',
          'part in skip_parts for part in rel' in bv and 'in p.parts' not in bv)
    # 守卫二为行为实证：造一棵祖先前缀就叫 dist 的临时树，断言全部文件仍入选
    # ——旧实现在此必然返回空集；再断言仓库根内部的排除目录与排除文件名仍然
    # 生效，防止修复过头把该排的东西放进包。
    import build_variants

    def _listed(root):
        return sorted(os.path.relpath(str(p), root).replace('\\', '/')
                      for p in build_variants.iter_source_files(root))

    _tmp = tempfile.mkdtemp(prefix='fc_srcfilter_')
    try:
        _repo = os.path.join(_tmp, 'dist', 'checkout')
        os.makedirs(os.path.join(_repo, 'sub'))
        for _rel in ('a.py', os.path.join('sub', 'b.py')):
            with open(os.path.join(_repo, _rel), 'w') as _f:
                _f.write('x')
        check('source filter keeps every file when an ancestor folder is named dist',
              _listed(_repo) == ['a.py', 'sub/b.py'], repr(_listed(_repo)))
        os.makedirs(os.path.join(_repo, 'dist'))
        with open(os.path.join(_repo, 'dist', 'c.txt'), 'w') as _f:
            _f.write('x')
        with open(os.path.join(_repo, 'firstcoat_settings.json'), 'w') as _f:
            _f.write('{}')
        check('source filter still drops in-repo excluded dir and excluded names',
              _listed(_repo) == ['a.py', 'sub/b.py'], repr(_listed(_repo)))
    finally:
        shutil.rmtree(_tmp, ignore_errors=True)
    # 第 46 轮：Python 版本声明必须同源。requirements.txt 声明 tested floor
    # （Runtime tested with: Python 3.11+），两个 workflow 实际测试 3.11，但
    # README 双版曾写「Python 3.10+」——承诺了一个从未被测试的版本，用户按
    # README 装在 3.10 上会走进未测试路径。以 requirements.txt 为单一事实源，
    # README 与 workflow 的 python-version 均须与它一致。
    req_path = os.path.join(ROOT, 'requirements.txt')
    with open(req_path, encoding='utf-8') as f:
        req = f.read()
    mfloor = re.search(r'Python (\d+\.\d+)\+', req)
    check('requirements.txt declares tested Python floor', mfloor is not None)
    if mfloor:
        floor = mfloor.group(1)
        for readme in ('README.md', 'README.zh-CN.md'):
            with open(os.path.join(ROOT, readme), encoding='utf-8') as f:
                found = re.findall(r'Python (\d+\.\d+)\+', f.read())
            check('%s Python floor matches requirements.txt' % readme,
                  found == [floor], '%r vs %r' % (found, floor))
        ci_v = re.findall(r"python-version: '([\d.]+)'", ci)
        rel_v = re.findall(r"python-version: '([\d.]+)'", text)
        check('workflow python-version matches tested floor',
              ci_v == [floor] and rel_v == [floor],
              'ci=%r release=%r floor=%r' % (ci_v, rel_v, floor))
    # 第 70 轮：README 开头不得再被个人叙事占据（用户反馈「太抽象」）。
    # 旧版双 README 在标语之后先用约 40 行讲「Why I built this」故事并插 2 张
    # 概念图，读者刷两屏才看到工具价值。已重构为：干货（比筏层好在哪）紧跟
    # 标语，故事压缩成一段并移到 Roadmap 前。守卫双向锚定：①故事章节仍存在
    # （是被后移而非删除）；②价值章节的字符位置必须早于故事章节——若有人把
    # 故事挪回头部，位置关系反转即红。
    for readme, value_h, story_h in (
            ('README.md', '## Why a film beats a raft', '## Why I built this'),
            ('README.zh-CN.md', '## 首层附着膜比筏层好在哪',
             '## 我为什么做这个项目')):
        with open(os.path.join(ROOT, readme), encoding='utf-8') as f:
            rm = f.read()
        check('%s keeps the Why-I-built-this story' % readme, story_h in rm)
        check('%s leads with value, not the personal story' % readme,
              rm.index(value_h) < rm.index(story_h),
              'value@%d story@%d' % (rm.find(value_h), rm.find(story_h)))
    # 第 76 轮：两张故事概念图（concept_warping / concept_raft_pain）初版与真实
    # FDM 现象差距过大（翘曲图画成双角变色独角+断裂支撑柱；筏层图画成悬空撕裂
    # 的灰色板块），用户反馈「看不出生成的是什么」。已按真实现象重绘：翘曲 =
    # 大件四角整片平滑翘起脱离热床、单层色、层纹可见、无支撑；筏层 = 钢铲撬开
    # 开裂筏角、断口毛糙、底边残留。插回双版 README 故事对应情节处（第 70 轮
    # 结构不变：仍在价值章节之后）。第 14 轮标注纪律延续：概念图 alt 必须含
    # 「概念示意图/Concept art」。守卫锚定引用在场 + 标注在场 + 文件非平凡存在。
    for readme, warp_alt, raft_alt in (
            ('README.md', 'Concept art: ABS shrinkage warps',
             'Concept art: prying a print off a thick raft'),
            ('README.zh-CN.md', '概念示意图：ABS 收缩让大件四角整片翘起',
             '概念示意图：厚筏层难以剥离')):
        with open(os.path.join(ROOT, readme), encoding='utf-8') as f:
            rm = f.read()
        check('%s re-embeds both story concept arts with concept labels' % readme,
              'docs/images/concept_warping_zh-CN.png' in rm
              and warp_alt in rm
              and 'docs/images/concept_raft_pain_zh-CN.png' in rm
              and raft_alt in rm)
        # 概念图仍须待在故事章节内（第 70 轮原则：叙事配图不占首屏）
        story_h = '## Why I built this' if readme == 'README.md' else '## 我为什么做这个项目'
        check('%s keeps story concept arts inside the story section' % readme,
              rm.index(story_h) < rm.index('docs/images/concept_warping_zh-CN.png'))
    for img in ('concept_warping_zh-CN.png', 'concept_raft_pain_zh-CN.png'):
        p = os.path.join(ROOT, 'docs', 'images', img)
        check('docs/images/%s exists and non-trivial' % img,
              os.path.isfile(p) and os.path.getsize(p) > 100000,
              '%d bytes' % (os.path.getsize(p) if os.path.isfile(p) else -1))
    # 第 72 轮：README 双版「13 种输入格式」的清单只列 11 个格式名，读者按列表
    # 数出来是 11 ≠ 13。13 的口径是扩展名数（firstcoat.py INPUT_EXTS 13 项：
    # STEP 含 .step/.stp、IGES 含 .iges/.igs），与 USAGE §13.1 表、release.yml
    # notes「all 13 input formats」、DESIGN §3.2「13 种输入」一致。已在清单里
    # 标注扩展名对使计数自证；守卫锚定扩展名标注在场 + 计数口径仍是 13，
    # 防回退到 11 项裸清单，也防误把口径改成 11。
    for readme, step_ann, iges_ann, count_s in (
            ('README.md', 'STEP (.step / .stp)', 'IGES (.iges / .igs)',
             '**13 input formats**'),
            ('README.zh-CN.md', 'STEP（.step / .stp）', 'IGES（.iges / .igs）',
             '**13 种输入格式**')):
        with open(os.path.join(ROOT, readme), encoding='utf-8') as f:
            rm = f.read()
        check('%s input-format list accounts for the 13-extension count' % readme,
              step_ann in rm and iges_ann in rm and count_s in rm)
    # 第 68 轮：USAGE 双版的上传说明与代码实际行为对齐。第 55 轮已把同名上传
    # 隔离进 mkdtemp 唯一子目录（docs.python.org tempfile.mkdtemp：随机字符目录、
    # 无竞态、调用方负责清理），第 56/57 轮又加了 2 GiB 服务端上限与前端预检
    # （超限文件标红、不发起上传），但文档仍教用户「同名文件会互相覆盖，尽量
    # 避免」——让用户规避一个已不存在的 bug，且未提及 2 GiB 上限与红色三态。
    # 锚点取修正后句子独有片段 + 过时说法必须消失，双向防回退。
    for usage, stale, fresh_note, fresh_row in (
            ('docs/USAGE.zh-CN.md', '互相覆盖',
             '每个文件都会放进独立的临时子目录', '红色 = 超过 2 GiB 上限'),
            ('docs/USAGE.en-US.md', 'overwrite each other',
             'own private temp subfolder', 'Red = over the 2 GiB limit')):
        with open(os.path.join(ROOT, usage), encoding='utf-8') as f:
            ug = f.read()
        check('%s upload note matches isolated-temp behavior' % usage,
              stale not in ug and fresh_note in ug
              and '2 GiB' in ug and fresh_row in ug)
    # 第 69 轮：FAQ Q6 与上传/清理实际行为对齐。第 55 轮起每次上传落进
    # mkdtemp 唯一子目录（firstcoat_ 前缀），第 58 轮起启动时自动清理超过
    # UPLOAD_TMP_MAX_AGE（24 小时）的遗留上传目录，但 FAQ Q6 双版仍写「复制
    # 一份到系统临时目录（文件名保持原名）……系统自己会清理」——既没提独立
    # 子目录，也没提启动清理，用户会以为临时副本只能等 OS 回收。锚点取修正
    # 后独有片段 + 过时说法必须消失 + 代码阈值常量在场，双向防回退。
    for usage, stale, fresh_iso, fresh_age in (
            ('docs/USAGE.zh-CN.md', '可能还在临时目录里',
             '每个文件各有独立的', '24 小时'),
            ('docs/USAGE.en-US.md', 'may linger there until the OS cleans up',
             'own private `firstcoat_` subfolder', 'older than 24 hours')):
        with open(os.path.join(ROOT, usage), encoding='utf-8') as f:
            ug = f.read()
        check('%s FAQ Q6 matches isolated-temp + startup cleanup' % usage,
              stale not in ug and fresh_iso in ug and fresh_age in ug)
    # 第 97 轮：把两条安全下限守卫从「字面等于某行」改为「数值不低于边界」。
    # 字面锚点有个副作用：Dependabot 提出合法的新下限（如 lxml 6.1.0→6.2.1）时
    # 守卫反而变红，等于用测试把某一份版本焊死，与安全意图（不得回到受影响版本）
    # 并不等价。改为数值比较后，「不许回退」仍然生效，「允许上抬」不再误伤。
    def _floor(name, _req=req):
        m = re.search(r'^' + name + r'>=([0-9]+(?:\.[0-9]+)*)$', _req, re.M)
        if not m:
            return None
        parts = [int(x) for x in m.group(1).split('.')]
        while len(parts) < 3:
            parts.append(0)
        return tuple(parts[:3])

    # 第 59 轮：依赖安全下限防回退。第 52 轮已联网核实 CVE-2026-41066
    # （lxml XXE，CVSS 7.5，<6.1.0 受影响、6.1.0 修复），却只抬了 pillow
    # 下限、lxml>=5.0 原样保留——源码安装仍可能解析到有漏洞的 5.x。
    # 下限已抬到 6.1.0（捆绑 runtime 6.2.1 / 系统 6.2.0 均满足），此守卫防回退。
    check('requirements.txt lxml floor >= 6.1.0 (CVE-2026-41066)',
          _floor('lxml') is not None and _floor('lxml') >= (6, 1, 0),
          'floor=%r' % (_floor('lxml'),))
    # 第 60 轮：第 59 轮只给 lxml 补了防回退守卫，pillow>=13.0.0（第 52 轮抬的
    # 2026-10 安全基线：约 30 条公告，含 CVE-2026-112900 EPS->Ghostscript RCE 与
    # CVE-2026-96639 多帧 OOB 写 CVSS 9.8，均 13.0.0 修复）却无守卫——requirements.txt
    # 被「整理」回旧版 pillow 时无人拦截。本轮经 OSV 全量复核：pillow 全部公告的 PyPI
    # 修复版本 <=13.0.0（同公告里的 13.3.0/22.x 等属 NuGet magick.net-*/electron 范围，
    # 与 PyPI 无关），lxml 两条 2026 公告均 6.1.0 修复，numpy/scipy/trimesh/shapely/
    # networkx/openpyxl/scikit-image/manifold3d/cadquery/charset-normalizer/pycollada/
    # mapbox-earcut 均无 2026 新公告——现有下限全部覆盖，仅补 pillow 守卫防回退。
    check('requirements.txt pillow floor >= 13.0.0 (2026-10 security release)',
          _floor('pillow') is not None and _floor('pillow') >= (13, 0, 0),
          'floor=%r' % (_floor('pillow'),))
    # 第 55 轮：/api/upload 的临时文件曾直接写 %TEMP% 根目录下的原始文件名——
    # 批量队列里两个不同文件夹的同名文件（如 bracket.stl）共用同一路径，后上传的
    # 静默覆盖先上传的；前端两条目拿到同一个 serverPath，预览/生成/截面缓存键
    # （含路径）全部串号，先上传者的后台预热线程还可能读到后者的内容。mkdtemp
    # 唯一子目录隔离：stem/name 不变（输出文件名派生自 Path(inp).stem，不可改），
    # 路径唯一（缓存键随之隔离）。锚点取修复行独有串，防回退到根目录同名覆盖。
    fc_path = os.path.join(ROOT, 'firstcoat.py')
    with open(fc_path, encoding='utf-8') as f:
        fc = f.read()
    check('upload temp file isolated in unique mkdtemp dir',
          "os.path.join(tempfile.mkdtemp(prefix=UPLOAD_TMP_PREFIX), raw_name)" in fc)
    # 第 69 轮：FAQ Q6 提到的「超过 24 小时的遗留临时目录启动时自动清理」
    # 锚定到代码阈值常量，常量被删或改值时在此拦截，防文档与实现脱钩。
    check('startup cleanup threshold constant present (24h)',
          'UPLOAD_TMP_MAX_AGE = 24 * 3600' in fc)
    # 第 56 轮：/api/upload 曾无体积上限且 rfile.read(ln) 整包入内存——恶意/异常的
    # 超大 Content-Length 可直接打爆内存（OOM），其余 JSON 端点同一模式同样暴露。
    # 修复三点：Content-Length 超限前置 413（不读包体、置 close_connection）、
    # 包体分块落盘（内存恒为一个块）、JSON 端点同设上限。锚点取修复行独有串，
    # 防回退到整包 read；双语同步由 token 守卫兜底，此处只锚中文版。
    check('upload size limit enforced before reading body',
          'if ln > MAX_UPLOAD_BYTES:' in fc
          and 'MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024' in fc
          and 'self.send_response(status)' in fc)
    check('upload streamed to disk in chunks',
          'while total < ln:' in fc
          and 'self.rfile.read(min(UPLOAD_CHUNK, ln - total))' in fc)
    check('json api body size limit enforced',
          'if ln > MAX_JSON_BODY_BYTES:' in fc)
    # 第 57 轮：第 56 轮给了服务端 2 GiB 上限，但前端无客户端预检——超限文件仍会
    # 先发起上传（批量队列里白白拖慢整体）再收到 413。修复：uploadPending 循环在
    # fetch 前比较 f.file.size，超限直接标 tooLarge 并跳过（不发起请求、只提示一
    # 次），文件列表以红色区分「超过上限未上传」与黄色「上传中」。锚点取修复行
    # 独有串（const 前缀+分号为 JS 行独有，与后端 Python 常量行区分），防回退。
    check('frontend pre-upload size precheck present',
          'const MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024;' in fc
          and 'if (f.file.size > MAX_UPLOAD_BYTES) {' in fc
          and 'f.tooLarge = true' in fc)
    # 第 58 轮：上传临时目录（mkdtemp prefix=firstcoat_）曾无主动清理，只能等 OS
    # 清 %TEMP%——长期使用的机器会越积越多。启动时 _cleanup_stale_uploads() 清理
    # 超过 24h 的遗留目录：年龄取目录与内容的最新 mtime（阈值内不碰正在使用的），
    # Windows 只读文件由 onerror 清位重试（CPython issue 19643），被占用文件静默
    # 跳过。前缀提为常量 UPLOAD_TMP_PREFIX，mkdtemp 与清理共用同一来源。锚点取
    # 常量定义、清理函数与启动调用独有串，防回退到无清理。
    check('stale upload temp dirs cleaned at startup',
          'UPLOAD_TMP_MAX_AGE = 24 * 3600' in fc
          and 'def _cleanup_stale_uploads():' in fc
          and '    _cleanup_stale_uploads()' in fc  # main() 调用行（含缩进，注释掉/删除均不命中）
          and 'shutil.rmtree(d, onerror=_onerror)' in fc)
    # 第 61 轮：服务绑定地址是本地工具的安全边界，此前无任何守卫。firstcoat 接受
    # 任意文件上传并触发 CPU 密集几何计算：绑定 127.0.0.1（回环）时仅本机可访问；
    # 若被改成 0.0.0.0（监听所有网卡），同一局域网内任何设备都能直接上传文件、
    # 触发计算、探测端口。127.0.0.1 仅本机 vs 0.0.0.0 全部接口是通行结论
    # （StackOverflow/20778771、ServerFault/78048）。正锚取绑定行精确形态，
    # 负锚用正则精确匹配 ('0.0.0.0', PORT) 元组——注释里讨论该地址不会误伤。
    check('server binds loopback only (127.0.0.1, never 0.0.0.0)',
          "ThreadingHTTPServer(('127.0.0.1', PORT), Handler)" in fc
          and re.search(r"\(\s*'0\.0\.0\.0'\s*,\s*PORT\s*\)", fc) is None)
    # 第 63 轮：do_POST 曾不校验 Origin——恶意网页可用 Content-Type: text/plain
    # 的 JSON POST（CORS 安全列表，浏览器不预检）直接驱动本服务执行任意处理
    # 请求（GHSA-66pg-h682-8cmf 同款攻击形态，2026-10 公开）。响应虽未设
    # Access-Control-Allow-Origin、跨站读不到返回值，但「执行」本身已构成危害。
    # 修复：_origin_allowed() 在 do_POST 入口拦截 Origin 与 Host 不一致的请求
    # （含 'null' 无源页）；非浏览器客户端不带 Origin 头，不受影响。双语同步由
    # token 守卫兜底，此处只锚中文版。正锚取方法定义与入口调用两行独有串。
    check('do_POST gates cross-origin requests via _origin_allowed',
          'def _origin_allowed(self):' in fc
          and 'if not self._origin_allowed():' in fc
          and 'netloc = urllib.parse.urlparse(origin).netloc' in fc)
    # 第 64 轮：/api/run、/api/run_batch、/api/preview_section、/api/model_info
    # 曾只校验 os.path.isfile(inp)，不校验输入路径归属——手工构造任意本地路径
    # 即可借服务读取/处理磁盘上任何文件。第 63 轮 Origin 校验堵住跨站驱动后，
    # 本校验是第二道防线：即使未来前端引入 XSS，攻击者也仅限本工具上传目录内
    # 活动。修复：_is_managed_upload() 要求 realpath 位于 %TEMP% 下 firstcoat_*
    # 子目录（与 /api/upload 的 mkdtemp 落点共用常量 UPLOAD_TMP_PREFIX）。
    # 文本锚：定义 1 处 + 4 个端点调用共 5 处（注释里提及函数名不带括号，不计数）；
    # 功能探针：上传目录内放行、越界/空值拒绝。双语同步由 token 守卫兜底，只锚中文版。
    check('input path ownership enforced at 4 json endpoints',
          'def _is_managed_upload(p):' in fc
          and fc.count('_is_managed_upload(') == 5
          and 'startswith(UPLOAD_TMP_PREFIX)' in fc)
    _td = tempfile.mkdtemp(prefix='firstcoat_')
    _f = os.path.join(_td, 'probe.stl')
    with open(_f, 'w') as _fh:
        _fh.write('probe')
    check('upload ownership accepts managed path, rejects escapes',
          _is_managed_upload(_f)
          and not _is_managed_upload(os.path.join(_td, '..', 'x.stl'))
          and not _is_managed_upload(r'C:\Windows\System32\config.dll')
          and not _is_managed_upload('')
          and not _is_managed_upload(None))
    shutil.rmtree(_td, ignore_errors=True)
    # 第 65 轮：内嵌 JS 曾把用户可控动态值直接拼进 innerHTML / insertAdjacentHTML，
    # 无任何转义：上传文件名 f.name（文件列表 title 属性+文本两处）、模型信息
    # info.name、目录浏览 name/meta、服务端错误 d.error、日志行 msg。恶意命名的
    # 文件（如 <img src=x onerror=...>.stl，常见于他人分享的打印件压缩包）一进
    # 队列即在页面内执行脚本；页面与 API 同源，第 63 轮 Origin 校验对同源 XSS
    # 天然放行——本修复是「XSS 引入后」假设下的第一道兜底。修复：<script> 顶部
    # 新增全局 esc()（& < > " 四字符，" 为 title 属性上下文所需），6 处插值点
    # 全部过 esc；汇总表原有的局部 esc 删除改用全局（行为不变，" 的转义在文本
    # 上下文无害）。toast 与 showExport 标题走 textContent 本就安全，未动。
    # 注意：HTML_PAGE 是单个 Python 原始字符串，token 守卫跳过 STRING token，
    # 看不到内嵌 JS——故本守卫中英两版都锚定，不依赖 token 守卫兜底。
    check('embedded js escapes dynamic values before innerHTML (zh)',
          fc.count('const esc =') == 1
          and fc.count('esc(f.name)') == 2
          and fc.count('esc(info.name)') == 1
          and fc.count('esc(d.error)') == 1
          and fc.count('esc(msg)') == 2
          and fc.count('esc(name)') == 2
          and fc.count('esc(meta)') == 2
          and fc.count('esc(c)') == 1
          and fc.count('esc(matLabel)') == 1)
    fc_en_path = os.path.join(ROOT, 'firstcoat_en.py')
    with open(fc_en_path, encoding='utf-8') as f:
        fc_en = f.read()
    with open(os.path.join(ROOT, 'README.md'), encoding='utf-8') as f:
        fc_readme = f.read()
    with open(os.path.join(ROOT, 'README.zh-CN.md'), encoding='utf-8') as f:
        fc_readme_zh = f.read()
    check('embedded js escaping mirrored in en version',
          fc_en.count('const esc =') == 1
          and fc_en.count('esc(f.name)') == 2
          and fc_en.count('esc(info.name)') == 1
          and fc_en.count('esc(d.error)') == 1
          and fc_en.count('esc(msg)') == 2
          and fc_en.count('esc(name)') == 2
          and fc_en.count('esc(meta)') == 2
          and fc_en.count('esc(c)') == 1
          and fc_en.count('esc(matLabel)') == 1)
    # 第 66 轮：loadCfg() 曾零异常处理——fetch 失败/响应非 JSON/d.config 缺失时
    # 抛未捕获异常；config 的 mode 值与单选框不匹配时 querySelector 返回 null，
    # 直接 .checked 抛 TypeError，其后的全部设置静默不生效。修复：整函数
    # try/catch + r.ok 检查 + 空 config 守卫 + mode 单选框空值守卫，失败时
    # toast 明示「使用界面默认值」而非静默。HTML_PAGE 是原始字符串，token
    # 守卫看不到内嵌 JS——故中英两版各自锚定（101→103 项）。
    check('loadCfg failure handled with visible fallback (zh)',
          fc.count("if (!r.ok) throw new Error('HTTP ' + r.status);") == 1
          and fc.count("if (!c) throw new Error('empty config');") == 1
          and fc.count('const modeRadio =') == 1
          and fc.count('if (modeRadio) modeRadio.checked = true;') == 1
          and fc.count("toast('设置加载失败，使用界面默认值' + netHint(e), 'err');") == 1)
    check('loadCfg failure handled mirrored in en version',
          fc_en.count("if (!r.ok) throw new Error('HTTP ' + r.status);") == 1
          and fc_en.count("if (!c) throw new Error('empty config');") == 1
          and fc_en.count('const modeRadio =') == 1
          and fc_en.count('if (modeRadio) modeRadio.checked = true;') == 1
          and fc_en.count("toast('Settings failed to load; using interface defaults' + netHint(e), 'err');") == 1)
    # 第 96 轮：「Failed to fetch / 上传错误」类提示此前只报技术词，用户看不出
    # 根因是本地服务窗口被关。新增 netHint(e)（TypeError/网络类错误 → 追加
    # 「重新双击 run.bat 后刷新」的可操作指引），接入上传、设置加载、目录读取、
    # 目录创建、截面预览、任务提交六类 fetch 失败点。HTML_PAGE 是原始字符串，
    # Python token 守卫看不到内嵌 JS，第 88 轮的 JS 结构守卫只比骨架不比文案——
    # 故按第 66 轮同口径为中英各锚一条：helper 定义各 1、调用点各 7（含定义行）
    # 且两版数量必须相等，防止单侧漏接或删改。
    check('netHint helper present and mirrored zh/en',
          fc.count('function netHint(e){') == 1
          and fc_en.count('function netHint(e){') == 1
          and fc.count('netHint(e)') == 7
          and fc_en.count('netHint(e)') == 7)
    # 第 92 轮：DNS rebinding——本地服务「同源」防线的最后缺口。第 61 轮绑回环、
    # 第 63 轮比 Origin==Host，但攻击者把自有域名重解析到 127.0.0.1 后，页面与
    # 服务在同一域名+端口下真同源，Origin 与 Host 天然一致，比中自洽放行，两道
    # 防线一起被绕（先例：JupyterLab CVE-2025-29924、Jupyter MCP Server
    # CVE-2026-24488；CERT/CC VU#652514 与 GitHub Security Blog「Localhost
    # dangers: CORS and DNS rebinding」同款修复：Host 头显式白名单）。
    # 修复：_host_header_ok 锚定 {localhost, 127.0.0.1, ::1}（可带端口），
    # do_GET 与 do_POST 各自前置；缺 Host 头放行（HTTP/1.0/非浏览器客户端，
    # 与 Origin 校验同口径）。锚点计数：定义 1 + 入口调用 2 = 3，注释提及函数
    # 名不带括号不计数；双语镜像各自锚定（170→173）。
    check('host header allowlist gates do_GET and do_POST (zh)',
          'def _host_header_ok(host_header):' in fc
          and fc.count('_host_header_ok(') == 3
          and fc.count("if not _host_header_ok(self.headers.get('Host')):") == 2)
    check('host header allowlist mirrored in en version',
          'def _host_header_ok(host_header):' in fc_en
          and fc_en.count('_host_header_ok(') == 3
          and fc_en.count("if not _host_header_ok(self.headers.get('Host')):") == 2)
    check('host allowlist accepts loopback, rejects rebinding hosts',
          _host_header_ok('localhost:18790')
          and _host_header_ok('127.0.0.1:18790')
          and _host_header_ok('[::1]:18790')
          and _host_header_ok('LOCALHOST')
          and _host_header_ok(None)
          and not _host_header_ok('evil.example.com:18790')
          and not _host_header_ok('127.0.0.1.evil.com')
          and not _host_header_ok('localhost.evil.com')
          and not _host_header_ok('[::1].evil.com')
          and not _host_header_ok('[evil::1]')
          and not _host_header_ok('['))
    # 第 93 轮：README 实测行的模型标识「3.4」终局——它不是残值，是实测模型的文件名。
    # 第 89 轮按「无单位无指代」删除，指代其实在仓外故全仓检索零命中：RobotArm 工作区
    # STL 以 1.2/3.4/5.6 命名（5.6.stl 同系列），cura.cfg recent_files 实测含
    # C:/FirstCoat_Demo/cura/3.4_orig.stl 与 r34_02/3.4_t02.stl（原始版与 0.2mm
    # 加膜版）；trimesh 实测 D:/桌面/项目工作区/RobotArm/3.4.stl 包围盒
    # 176x165.3x25mm 与 README 数字吻合，加膜版 190x179.3x25 吻合 +7mm 外扩。
    # 本轮恢复为显式带扩展名的 3.4.stl 并上锁：双版 README 必须同含该实测行，
    # 防第三次误删或漂移（173→174）。
    check('README test-model line cites 3.4.stl with bbox (both locales)',
          'RobotArm mechanism assembly (3.4.stl, 176\u00d7165\u00d725mm' in fc_readme
          and 'RobotArm 机械臂组件（3.4.stl，176\u00d7165\u00d725mm' in fc_readme_zh)
    # 第 94 轮：v1.0.1 版本口径单一事实源守卫。第 45 轮把 tag 定为发版事实源、
    # 第 82 轮补 do_build 透传，但仓内静态口径——应用 VERSION 常量（双语）、
    # build_variants 默认值、rebuild_src 默认值（param+env 兜底两处）、
    # verify_zip 期望资产名与包内 VERSION 断言、USAGE 双版头部、README 双版
    # 下载链接——此前从未互相核对：升级时任何一处漏改，README 就会链向不存在
    # 的资产、或 verify_zip 永远验不动新包（第 45 轮错配教训的仓内侧镜像）。
    DQ = chr(34)
    m_vc = re.search('^VERSION = ' + DQ + '([0-9][^' + DQ + ']*)' + DQ + '$', fc, re.M)
    ver_app = m_vc.group(1) if m_vc else None
    m_mv = re.search("^VERSION = '([^']+)'", bv, re.M)
    ver_mv = m_mv.group(1) if m_mv else None
    rs_b = open(os.path.join(ROOT, 'scripts', 'rebuild_src.ps1'), 'rb').read()
    m_rp = re.search(rb"\[string\]\$Version = '([^']+)'", rs_b)
    m_re_ = re.search(rb"FIRSTCOAT_VERSION', '([^']+)'", rs_b)
    vz_b = open(os.path.join(ROOT, 'scripts', 'verify_zip.py'), 'rb').read().decode('utf-8')
    ver_vz = {m.group(1) for m in re.finditer(r'FirstCoat-v([0-9][^"-]*)-win64-', vz_b)}
    ver_vz_code = set(re.findall('VERSION = ' + DQ + r'(\d[\d.]*)' + DQ, vz_b))
    ver_usage = set()
    for u in ('docs/USAGE.en-US.md', 'docs/USAGE.zh-CN.md'):
        ub = open(os.path.join(ROOT, *u.split('/')), encoding='utf-8').read()
        ver_usage |= {m.group(1) for m in re.finditer(r'FirstCoat v(\d[^ ]*)', ub)}
    ver_readme = set()
    for rt in (fc_readme, fc_readme_zh):
        ver_readme |= {m.group(1) for m in re.finditer(r'releases/latest/download/FirstCoat-v([0-9][^"-]*)-win64-', rt)}
    check('all in-repo version sources agree with app VERSION',
          ver_app is not None
          and ver_app == ver_mv
          and m_rp and m_rp.group(1).decode() == ver_app
          and m_re_ and m_re_.group(1).decode() == ver_app
          and ver_vz == {ver_app} and ver_vz_code == {ver_app}
          and ver_usage == {ver_app}
          and ver_readme == {ver_app}
          and 'VERSION = ' + DQ + ver_app + DQ in fc_en)

    # 第 89 轮：文档链接的「任意渲染器」可移植性。README 双版「提 Issue」链接曾写成
    # 根绝对路径 `(/.github/ISSUE_TEMPLATE/)`。GitHub 网页端会把裸前导斜杠解析到仓库根，
    # 但本地 Markdown 预览（VS Code / Obsidian）与源码包离线阅读时它指向的是磁盘根目录，
    # 链接直接失效——这是社区通称的 bare leading slash 陷阱（Codeberg/Community #252：
    # 「the bare leading slash usually means resource at the root of the host」）。顺带排查
    # 两类同源隐患：①指向仓库内文件的相对链接若目标没被 git 跟踪，GitHub 页面正常、
    # 新克隆与源码包里 404（第 26 轮 .gitignore 误伤图片目录即同一失效面）；②README 英文
    # 版带 UTF-8 BOM（EF BB BF）而中文版没有，字节级不一致会让首行图像语法在多类文本
    # 工具里带一个不可见字符。守卫三项：受跟踪 .md 的 markdown 链接不得以 '/' 开头；
    # 指向仓库内文件的目标必须存在；存在者在 git 可用时须被跟踪（164→168 项，
    # 源码包内无 git 时降级为 3 项）。
    _md_rel = []
    for _dir, _sub, _files in os.walk(ROOT):
        if '.git' in _dir.split(os.sep) or 'dist' in _dir.split(os.sep) \
                or '__pycache__' in _dir.split(os.sep):
            _sub[:] = []
            continue
        for _f in _files:
            if _f.lower().endswith('.md'):
                _md_rel.append(os.path.relpath(os.path.join(_dir, _f), ROOT).replace('\\', '/'))
    _tracked = None
    try:
        import subprocess
        _tracked = set(subprocess.check_output(
            ['git', '-C', ROOT, 'ls-files', '-z']).decode('utf-8').split('\0'))
    except Exception:
        _tracked = None  # 无 git（如源码包内直接跑测试）时降级为只查存在性
    _root_abs, _miss, _untracked = [], [], []
    for _mp in _md_rel:
        with open(os.path.join(ROOT, _mp), encoding='utf-8') as _f:
            _txt = _f.read()
        _txt = re.sub(r'```.*?```', '', _txt, flags=re.S)
        _txt = re.sub(r'`[^`\n]*`', '', _txt)
        for _m in re.finditer(r'\[([^\]]*)\]\(([^)\s]+)(?:\s+"[^"]*")?\)', _txt):
            _d = _m.group(2).strip('<>')
            if _d.startswith(('http://', 'https://', 'mailto:', 'data:', '#')):
                continue
            _fp = _d.split('#')[0]
            if not _fp:
                continue
            if _fp.startswith('/'):
                _root_abs.append('%s: %s' % (_mp, _fp))
                continue
            _tgt = os.path.normpath(os.path.join(
                os.path.dirname(os.path.join(ROOT, _mp.replace('/', os.sep))), _fp))
            if os.path.isdir(_tgt):
                continue
            if not os.path.exists(_tgt):
                _miss.append('%s: %s' % (_mp, _fp))
            elif _tracked is not None:
                _r = os.path.relpath(_tgt, ROOT).replace('\\', '/')
                if _r not in _tracked:
                    _untracked.append('%s -> %s' % (_mp, _r))
    check('tracked markdown has no root-absolute links', not _root_abs,
          '; '.join(_root_abs[:6]))
    check('every local markdown link target exists', not _miss, '; '.join(_miss[:6]))
    if _tracked is not None:
        check('every local markdown link target is git-tracked', not _untracked,
              '; '.join(_untracked[:6]))
    _bom = [r for r in ('README.md', 'README.zh-CN.md')
            if open(os.path.join(ROOT, r), 'rb').read(3) == b'\xef\xbb\xbf']
    check('both READMEs are BOM-free', not _bom, '; '.join(_bom))
    # 第 90 轮：源码包清单与 git 跟踪状态从未对账——「杂物混出」一侧零守卫。源码 zip 按磁盘
    # rglob 枚举（第 86 轮过滤函数），而本仓排障/篡改实证流程高频产生临时文件，只要构建机上
    # 残留一个既不在 .gitignore 也不在排除名单里的杂物，它就随源码包出厂。第 85/86 轮先后修
    # 的是「该进的没进」（漏列、空包），本轮守「不该进的混进」。业界口径：可发布物应由版本
    # 控制清单派生——git-archive 官方文档只导出被跟踪的 tree（git-scm.com/docs/git-archive），
    # npm pack 有 git 时只发被跟踪文件；磁盘扫描做打包清单是已知反模式。守卫两项（168→170）：
    # ①main 的源码包写入必须经由共享过滤函数，防旁路另起枚举；②git 可用时源码清单每个文件
    # 都必须在 ls-files 内——无 git（源码包内跑测试）按第 89 轮同口径降级跳过。完整锚点串不
    # 出现在本注释（第 79 轮教训）。
    check('source zip written through shared filter',
          'for p in iter_source_files():' in bv)
    # 第 96 轮：同一个排除口径在本仓有两份实现——build_variants 的模块级集合与
    # rebuild_src.ps1 内嵌 here-string 里的私有副本。副本没有跟上第 95 轮加入的
    # dist_archive，今天跑它会归档目录里的四只便携包（≈396 MB）写进源码包。①的锚点
    # 只保证 main 不旁路，管不到另一个入口，故此处再钉一遍：辅助入口必须调用共享过滤
    # 函数，且不得自带排除集合。锚点串同样不出现在 rebuild_src.ps1 的注释里。
    _rs = open(os.path.join(ROOT, 'scripts', 'rebuild_src.ps1'), 'r',
               encoding='utf-8').read()
    check('rebuild_src.ps1 reuses the shared source filter',
          'bv.iter_source_files(ROOT)' in _rs and 'skip_parts' not in _rs)
    # 第 97 轮：Python 3.11 地板防穿透（178→179）。Dependabot PR #3 把 numpy/scipy/
    # networkx 下限抬到 2.5.5/1.18.1/3.7，而这三版在 PyPI 上都声明 Requires-Python
    # >=3.12；CI 与发布门禁跑 3.11，pip 直接 "No matching distribution found"（CI #76
    # 红因）。口径定为「不升 Python 就吃 3.11 能装的最高一档」，故此处钉死三行下限，
    # 谁把它们抬过 3.11 上限谁当场变红，而不是等 pip 在安装步骤炸。
    # 区间而非定值：允许系列内补丁级上抬（numpy 2.4.7 等），只禁止跨过 3.12 门槛。
    _f_np = _floor('numpy')
    _f_sp = _floor('scipy')
    _f_nx = _floor('networkx')
    _f_si = _floor('scikit-image')
    check('requirements floors stay installable on the declared 3.11 floor',
          _f_np is not None and (2, 4, 6) <= _f_np < (2, 5, 0)
          and _f_sp is not None and (1, 17, 1) <= _f_sp < (1, 18, 0)
          and _f_nx is not None and (3, 6, 1) <= _f_nx < (3, 7, 0)
          and _f_si is not None and _f_si >= (0, 26, 0),
          'numpy=%r scipy=%r networkx=%r scikit-image=%r' % (_f_np, _f_sp, _f_nx, _f_si))
    # 第 97 轮：dependabot.yml 必须继续挡住那三档 3.12-only 版本（181→182）。守卫 #179
    # 管住「下限不许抬过 3.11 上限」，但挡不住 Dependabot 每周重新提出同一份 PR：本轮
    # PR #3 被 supersede 后立刻长出 PR #5，内容一致、检查同样红。故把 ignore 区间也钉住，
    # 让「先升 tested floor 再删区间」成为唯一可行顺序（两处任一被删都会红在这里）。
    _db = open(os.path.join(ROOT, '.github', 'dependabot.yml'), encoding='utf-8').read()
    check('dependabot.yml ignores the three Python-3.12-only floor ranges',
          'dependency-name: "numpy"' in _db and 'versions: [">= 2.5"]' in _db
          and 'dependency-name: "scipy"' in _db and 'versions: [">= 1.18"]' in _db
          and 'dependency-name: "networkx"' in _db and 'versions: [">= 3.7"]' in _db
          and 'dependency-name: "cadquery"' in _db)
    # 第 97 轮：STL-only 文案的「体积更小」误述防回潮（179→180）。第 96 轮量化证明
    # STL-only 反而大 75,847 字节（条目数相同，长目录名在 9456 条里各记两处），双版
    # README 却写着「更小更简单 / smaller and simpler」，用户会按体积去挑版本。守卫双向
    # 锚定：①误述串不得再现；②改后的实测口径句必须同时存在于中英双版。
    check('READMEs describe the STL-only edition by scope, not by size',
          '更小更简单' not in fc_readme_zh
          and 'smaller and simpler' not in fc_readme
          and '并不是体积更小' in fc_readme_zh
          and 'not a smaller download' in fc_readme)
    # 第 97 轮：PyYAML 观察口径落地（180→181）。第 54 轮接受 CVE-2026-142207 风险时
    # 只留了注释，dev 清单仍是 pyyaml>=6.0；本轮用户选「维持 + 定观察节奏」，下限抬到
    # 当前最新版 6.0.4（3.10+ 可装，不影响 3.11 地板），并写明复核节奏。此处锚定该行，
    # 使「观察节奏」成为可执行事实而非注释里的愿望。
    dev_path = os.path.join(ROOT, 'requirements-dev.txt')
    with open(dev_path, encoding='utf-8') as f:
        dev = f.read()
    check('requirements-dev.txt pyyaml floor is 6.0.4 with a review cadence',
          re.search(r'^pyyaml>=6\.0\.4$', dev, re.M) is not None
          and 'Review cadence' in dev)
    if _tracked is not None:
        _stray = [f for f in _listed(ROOT) if f not in _tracked]
        check('source zip ships only git-tracked files', not _stray,
              '; '.join(_stray[:6]))
    try:
        import yaml
    except ImportError:
        # 仅本地裸 Python 兜底：CI 经 requirements-dev.txt 安装 PyYAML，
        # 上方文本守卫在 CI 中不再是唯一防线。
        return
    d = yaml.safe_load(text)
    names = [s.get('name', s.get('uses', ''))
             for s in d['jobs']['verify-and-package']['steps']]
    check('release.yml parses, notes steps present',
          'Create release notes' in names
          and 'Upload release notes' in names)
    # 第 51 轮：timeout-minutes 是按 job 语义——「至少一个 job 有超时」不够，
    # 每个 job 都必须声明，否则新加的 job 静默使用 360 分钟缺省（占 runner 与
    # 账单分钟数最长 6 小时）。上方 any() 文本守卫在无 PyYAML 时兜底，此处逐
    # job 精确校验，ci.yml 与 release.yml 各查一遍（84→86 项）。
    for wf_name, wf_doc in (('ci.yml', yaml.safe_load(ci)), ('release.yml', d)):
        missing = [jid for jid, job in wf_doc.get('jobs', {}).items()
                   if not isinstance(job, dict) or 'timeout-minutes' not in job]
        check('%s every job declares timeout-minutes' % wf_name,
              not missing, 'missing: %r' % missing)


def run_bilingual_checks():
    """中英双版逻辑同步守卫（第 33 轮新增，把第 30 轮的人工核验变成永久守卫）：
    firstcoat.py 与 firstcoat_en.py 只允许界面文案不同，逻辑必须零分叉。
    做法：tokenize.generate_tokens 取 (type, string) 流，剔除非逻辑 token 后
    两版必须逐一对齐。须剔除的实测清单（Python 3.12.8 验证）：
    STRING/COMMENT/NL/NEWLINE/INDENT/DEDENT，以及 3.12+ PEP 701 把 f-string
    拆出的 FSTRING_START/MIDDLE/END（文案差异正落在 MIDDLE 里；低版本无此
    三常量，用 getattr 兜底以兼容 3.11 等环境的单 STRING f-string）。
    任一版本单独改动逻辑——数值字面量、标识符、运算符、控制流——都会暴露。
    语法残缺会抛 TokenizeError/IndentationError，由 main() 异常守卫记 FAIL。"""
    import tokenize

    skip = {tokenize.STRING, tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE,
            tokenize.INDENT, tokenize.DEDENT}
    for n in ('FSTRING_START', 'FSTRING_MIDDLE', 'FSTRING_END'):
        skip.add(getattr(tokenize, n, None))
    skip.discard(None)

    def logic_stream(path):
        with open(path, encoding='utf-8') as f:
            code = f.read()
        lines = iter(code.splitlines(True))
        return [(t.type, t.string)
                for t in tokenize.generate_tokens(lines.__next__)
                if t.type not in skip]

    zh = logic_stream(os.path.join(ROOT, 'firstcoat.py'))
    en = logic_stream(os.path.join(ROOT, 'firstcoat_en.py'))
    check('bilingual logic token count', len(zh) == len(en),
          'zh=%d en=%d' % (len(zh), len(en)))
    diff = next((i for i, (a, b) in enumerate(zip(zh, en)) if a != b), -1)
    check('bilingual logic in sync', diff < 0,
          '' if diff < 0 else 'first divergence at token %d: %r vs %r'
          % (diff, zh[diff], en[diff]))


def main():
    try:
        run_script_checks()
    except Exception as e:  # noqa: BLE001
        check('script checks exception', False, repr(e))
    try:
        run_workflow_checks()
    except Exception as e:  # noqa: BLE001
        check('workflow checks exception', False, repr(e))
    try:
        run_bilingual_checks()
    except Exception as e:  # noqa: BLE001
        check('bilingual checks exception', False, repr(e))
    for name in ('M1', 'M2', 'M3'):
        try:
            run_one(name)
        except Exception as e:  # noqa: BLE001
            check('%s exception' % name, False, repr(e))
    print('\n==== %d failure(s) ====' % len(failures))
    if failures:
        print(failures)
        sys.exit(1)
    print('ALL PASS')


if __name__ == '__main__':
    main()
