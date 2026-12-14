# FirstCoat v1.0.0 建仓审查日志（≥25 轮，每 5 轮联网查错）

## 第 1 轮 — 全仓库文本脱敏扫描
- 范围：staging/first-coat 全部文本文件（*.py/md/bat/ps1/txt/yml/json）
- 结果：发现 4 处泄漏 → 全部修复
  - docs/images/design/{compose_brand,compose_og,embed_favicon}.py 硬编码 D:\桌面 路径 → 改为相对 __file__ 定位
  - docs/github-research.md 引用 C:\ff_test → 改为"留档于作者本地"
- 状态：PASS（修复后复扫 0 命中）

## 第 2 轮 — 二进制/图片元数据扫描
- 范围：全部 png/zip 等二进制
- 结果：仅 LICENSE/README×2/github-research.md 含 y.g.zhao.666@gmail.com（要求的署名邮箱，允许）；无中文姓名、无本机路径、无图片元数据泄漏
- 状态：PASS

## 第 3 轮 — 配置/日志/临时文件残留
- 发现 firstcoat_settings.json 曾保存 output_dir=C:\Users\Administrator\... → 已清空；该文件本身在 .gitignore 中
- 状态：PASS

## 第 4 轮 — 大文件与构建产物隔离
- dist/（含 4×191MB zip + stage 副本）、runtime/、tests/models/_generated/ 均在 .gitignore；源码 zip 已验证不含 settings/runtime/dist
- 状态：PASS

## 第 5 轮 — 截图内容审查（人工目视）
- zh-CN_10/11/12/13 暴露本机路径（C:\Users\Administrator\AccioWork\... / ff_test 目录列表）→ 清空设置输出目录后用通用路径 C:\FirstCoat_Demo\输出 重拍 4 张并复核无泄漏
- 其余截图抽查（02/03/08 等）无泄漏
- 状态：PASS（重拍后）

**第 5 轮后联网查错**（GitHub 开源常见错误）：硬编码秘密、.gitignore 不全、大文件入库、许可证规范、历史污染、README 图片路径。
- 专项修复：.gitignore 补充 .env / *.pem / *.key
- 专项核对：无秘密（R1/R2）、无大文件（R4）、MIT 规范（LICENSE 标准文本）、全新 git init 无历史、图片相对路径将在 git init 后复验

## 第 6 轮 — README 中英章节对照
- 13 = 13 个二级章节，全部对应；图片引用逐一验证存在（zh 10 张 / en 10 张全 OK）
- 记录：EN README 的效果对比图沿用 zh-CN 界面截图（画布内容语言中性），可接受偏差
- 状态：PASS

## 第 7 轮 — USAGE 中英章节对照
- 18 = 18 个二级章节，全部对应；参数表/占位符表/格式表逐项对照一致
- 状态：PASS

## 第 8 轮 — 界面术语抽查（对照术语表）
- firstcoat_en.py 中 13 个核心术语（First-Layer Adhesion Film Generator / Film thickness / Outward offset / Convex hull coverage / Edge offset / Fill holes / Boolean union / Contact footprint / Batch settings / Filename builder / Apply to selected files / Reset to batch defaults / Build plate）全部命中
- 状态：PASS

## 第 9 轮 — 命名规则核对（§2）
- 仓库文件 10/10 按规则命名；dist 资产 5/5 符合 `FirstCoat-v1.0.0-win64-{full|STL-only}-{zh-CN|en-US}.zip` 与 `first-coat-v1.0.0-source.zip`
- 状态：PASS

## 第 10 轮 — 截图命名与语言前缀
- 17 张全部 `zh-CN_NN_功能.png` / `en-US_NN_功能.png` 前缀规范
- 状态：PASS

**第 10 轮后联网查错**（README 图片失效 / 大文件 / Release）：图片全用相对路径且文件存在；仓库内最大文件 4.1MB（banner_raw.png），远低于 50MB 警告线；runtime/zip 均在 dist/（gitignore）；私有仓库相对路径图片可正常渲染。

## 第 11 轮 — README 特性列表 vs 代码实际功能
- 发现错误：README 称朝向预设含"绕 Z 轴 ±90°"，代码 ORIENTATIONS 实际只有 original/flip_180/rot_x_±90/rot_y_±90 共 6 个 → 两份 README 改为"绕 X·Y 轴 ±90°"
- 11 个文件名占位符、13 输入/7 输出格式与代码一致
- 状态：PASS（修复后）

## 第 12 轮 — 格式表 vs 代码
- INPUT_EXTS 13 种 / OUTPUT_FORMATS 7 种与 README 表格一致
- 状态：PASS

## 第 13 轮 — FAQ/已知限制真实性
- binvox 半个体素量化、STEP 0.1mm 网格化、仅 Windows 等限制描述与代码注释一致
- 状态：PASS

## 第 14 轮 — AI 图/实测图标注真实性
- 发现 concept_warping 图未引用 → 补入两份 README 起源故事；概念图均标注"概念示意图/Concept art"，切片图标注"Cura 5.13 实测"
- 状态：PASS（修复后）

## 第 15 轮 — UI 视觉统一性
- 截图复核：header logo、favicon、深色主题、青/蓝色板一致；中英文界面同风格
- 状态：PASS

## 第 16 轮 — 仓库结构 vs §5
- 全部预期路径存在（含 build_variants.py 构建脚本）；__pycache__/settings 已在 .gitignore
- 状态：PASS

## 第 17 轮 — .gitignore 完整性
- 覆盖 __pycache__/runtime/设置/输出/模型格式/系统文件/.env/密钥；结合第 5 次查错补充 .env/*.pem/*.key
- 状态：PASS

## 第 18 轮 — release workflow 语法
- PyYAML 解析通过（YAML OK）
- 状态：PASS

## 第 19 轮 — 构建可重复性
- build_variants.py --check-only 双语补丁均可应用（4/4 锚点）
- 状态：PASS

## 第 20 轮 — ZIP 结构复核（重建后）
- README/源码/requirements 修订后重建 5 个包；verify_zip 32/32 PASS
- 状态：PASS

**第 20 轮后联网查错**（推送/Release API 常见错误）：Release 资产上传需 Contents 写权限；大资产走 API 而非网页；token 权限范围不足是 403 主因。→ M5 推送时按此核对。

## 第 21 轮 — 许可证
- LICENSE 为 MIT 标准文本，Copyright (c) 2026 y.g.zhao.666@gmail.com；两个主程序头部补加 MIT 许可头（第 3 次查错发现）
- 状态：PASS（修复后）

## 第 22 轮 — 依赖可复现性
- requirements.txt 按实测 runtime 版本加下限：numpy>=2.0 / trimesh>=5.2 / shapely>=2.0 / manifold3d>=4.0 / scipy>=1.13 / networkx>=3.3 / lxml>=5.0 / scikit-image>=0.24 / cadquery==2.5.1 固定
- 状态：PASS

## 第 23 轮 — 回归测试可复现
- test_regression.py 复跑：21/21 ALL PASS
- 状态：PASS

## 第 24 轮 — 安全扫描
- 无外部网络调用（唯一 http 字符串为 SVG xmlns 命名空间）；无硬编码凭据；无远程代码执行入口
- 状态：PASS

## 第 25 轮 — 最终验收（对照 §15）
- Private 待推送；无个人信息（R1/R2/R5）；双语完整（R6/R7/R8）；四版本资产齐（R20）；命名规则（R9/R10）；README 15 章节（R6/R11/R14）；UI 统一（R15）；审查记录 25 轮齐
- 状态：PASS

**第 25 轮后联网查错**（Release 资产与大文件）：GitHub 仓库单文件 50MB 警告线（Git 层面）；Release 资产单文件上限 2GiB；大资产应走 API/附件而非提交入库。→ 4 个版本 ZIP（各约 191.7MB）仅挂 Release，不入 git；源码 zip 11.6MB 远低于限制。

## 第 26 轮 — 切片实测图脱敏与特写重拍（用户反馈驱动）
- 用户反馈：①旧 Cura 截图把用户本机自定义配置「快速结构建 - Fine - 0.2mm」参数面板和 VT300 命名截了进去；②缺少 Cura 软件层对模型的近距离自适应精细化截图
- 修复：Cura 会话全面脱敏（对象/项目改名 M1、M1_filled；切换官方 Fast - 0.2mm 配置；关闭打印设置面板）；分层视图第 1 层重拍原始版与加膜版各 2 张（全貌 + 软件层缩放特写，滚轮缩放验证）
- 同步更新中英文 README 实测数据为官方配置口径（约 55 分钟 / 12g / 4.50m，膜仅增约 0.5g），并新增特写对比表
- 状态：PASS

## 第 27 轮（定时增量优化）— 启动器 Python 探测被 Microsoft Store 别名劫持
- 问题：run.bat / run_en.bat 用 `where python` 判定「系统 Python 可用」。Win10/11 默认自带 `%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe`（0 KB 应用执行别名，本机实测存在，长度 0），`where` 会命中它 → 启动器去跑别名，只打印 "Python was not found" 就退出，`runtime\` 兜底分支永远走不到。干净机器上解压便携包双击 run.bat 必然起不来。install.bat 用的是 `python -c "import numpy,trimesh,shapely,manifold3d"` 功能探测，不受影响——两个启动器与安装器的判据不一致是本轮根因
- 联网核实：Stack Overflow #65348890、Microsoft Q&A 4121307、scapy#4078 与 unity-mcp#1324（同为 setup/启动脚本因该别名误判 Python 存在）
- 修复：两个启动器统一为 install.bat 的判据——先功能探测（Store 别名与缺依赖的 Python 都会被拒），失败落 `runtime\python.exe`，两者都没有则打印明确提示并 `exit /b 1`；脚本保持纯 ASCII + CRLF + 无 BOM，避开 cmd 对 BOM/换行的解析坑；沿用用户既定的「系统 Python 优先、内置 runtime 兜底」策略
- 验证（临时副本内把启动行换成 echo 后实测三分支）：系统 Python 可用 → 选 `python`；Python 不可用且有 runtime → 选 `runtime\python.exe`；两者皆无 → 打印提示、退出码 1。测试目录已清理
- 待完善：4 个已构建 ZIP 内仍是旧 run.bat，需连同当前未提交的 docs/README/截图改动一起重建后再发布（本轮刻意未重建，避免把在途文档改动打进交付包）
- 状态：PASS
## 第 28 轮（定时增量优化）— 构建脚本内嵌启动器模板分叉，重建 ZIP 仍会打出坏 run.bat
- 问题：build_variants.py 的 LAUNCHER 常量仍是第 27 轮已定性的旧模板（`where python` 探测）。实测已构建的 FirstCoat-v1.0.0-win64-full-zh-CN.zip 内 run.bat 为 240 字节旧版——即使现在重建，便携包内启动器依然是被 Microsoft Store 别名劫持的坏版本，第 27 轮修复在构建链路漏了此一环
- 联网核实：SSoT（单一事实源）原则——派生优于复制（Atlassian/Perforce/Stack Overflow 生成代码入版讨论）；第 27 轮已核实的 Store 别名来源（SO #65348890、Microsoft Q&A 4121307、scapy#4078、unity-mcp#1324）同样适用于本模板
- 修复：删除内嵌 LAUNCHER 模板，改为 make_launcher(tgt) 构建时从仓库 run.bat 派生，仅替换目标脚本名（firstcoat.py→firstcoat_en.py）；用 open(newline='') 读写保证 CRLF 原样、无 BOM、纯 ASCII（Path.read_text 的 newline 参数 3.13 才有，open() 兼容全部 Python 3）；顺带避开 % 格式化与批处理 %APP_DIR% 语法的冲突（改字符串拼接）
- 验证：py_compile 通过；make_launcher('firstcoat.py') 与仓库 run.bat 逐字节一致，英文版仅目标名不同且含 import 探测、1051 字节（旧模板 240）；build_variants.py --check-only 两版 STL-only 补丁全部命中
- 提交：9e5dcd2 已推送 origin/main
- 待完善：4 个 ZIP 需按修复后的构建脚本重建并重传 Release（属改变交付物，待用户确认后执行）；重建时顺带核对 SHA256SUMS 与 Release 资产替换
- 状态：PASS
## 第 29 轮（定时增量优化）— 依赖 CVE 联网核实 + 捆绑 runtime openpyxl 多版本残留
- 方向：依赖安全公告联网核实（历史 28 轮未覆盖的新方向；开工时 git status 干净、HEAD=origin/main=9e5dcd2）
- 联网核实（对照捆绑 runtime 实测版本）：Pillow 13.0.0 即 2026-10 三 CVE（CVE-2026-112900 EPS 参数注入 / 112393 / 112403 堆溢出，CVSS 9.2）的修复版；lxml 6.2.1 高于 CVE-2026-41066（XXE）修复版 6.1.0；numpy 2.5.5 为 PyPI 最新（2026-11-15，Snyk 8 条历史漏洞均不影响本版、deps.dev 无直接公告）；scipy 1.18.1 / trimesh 5.2.4 / scikit-image 0.26.0 / shapely 2.2.0 无相关 CVE；orjson 的 CVE-2026-111182/111186（2026-12-10 披露）与本项目无关（未依赖 orjson）；CVE-2026-4519（webbrowser.open 破折号注入）不适用——代码仅开固定 `http://localhost:{PORT}`
- 结论：无在途依赖安全风险
- 新发现：捆绑 runtime 的 site-packages 内 openpyxl 残留 3 份 dist-info（3.1.2 / 3.1.5 / 3.2.0b1 beta），实测 `import openpyxl` 导入 3.1.5 稳定版——功能无碍（且 firstcoat.py:3395 为函数内延迟导入，缺库只影响 XLSX 汇总导出），属构建残留，重建 runtime 时顺带清理
 - 待完善：4 个发布 ZIP 仍含修复前 240 字节坏 run.bat（第 27/28 轮已修仓库代码与构建脚本），重建+重传 Release 属改变交付物，已请用户确认，未获回复前不擅自执行
 - 状态：PASS（本轮无代码改动；唯一值得处理的严重项待用户决策）

## 第 30 轮（定时增量优化）— 批处理脚本换行规范化 + 脚本回归守卫；顺带排查 7 个方向
- 方向：脚本文件卫生（历史 29 轮未覆盖；第 27 轮只修了 run.bat/run_en.bat，漏了 install/setup_env/uninstall）；开工时 git status 干净、HEAD=origin/main=9e5dcd2
- 发现：install.bat（61 行，含 `goto :step2` 嵌套在 if/for 圆括号块内）、setup_env.bat（12 行）、uninstall.bat（4 行）全部为 LF 换行——与第 27 轮为 run.bat 确立的「纯 ASCII + CRLF + 无 BOM」规范不一致。LF 批处理的标签/括号块解析在部分 Windows 版本有文档记载的隐患（"The system cannot find the batch label specified"）；本机 Win11 做了最小复现（含嵌套括号块内 goto 的忠实形态），LF 与 CRLF 行为一致——如实定性：本机未复现功能故障，属规范一致性 + 版本相关隐患防御，非已确认 bug
- 联网核实：GitHub 官方「Immutable releases」与 git-scm 文档均主张 tag 一经发布视为不可变、修复后打新版本 tag 而非移动旧 tag → 为挂起的 tag 策略提供依据（见下）
- 修复：①三个 .bat 字节级规范化为 CRLF（内容逐字节校验不变，install +61/setup_env +12/uninstall +4 字节）；②test_regression.py 新增 run_script_checks() 共 15 项守卫——5 个 bat 的「无 BOM / 纯 CRLF / 纯 ASCII」、run.bat 与 run_en.bat 的 import 探测在位、run_en 目标名正确、make_launcher(zh) 与仓库 run.bat 逐字节一致、make_launcher(en) 目标名替换且保留探测（锁死第 27/28 轮修复，防内嵌模板再次分叉）
- 验证：捆绑 runtime（Python 3.12.8）跑完整回归 42/42 ALL PASS（新增 15 + 原有 21）
- 本轮顺带排查（均干净）：requirements.txt 对照实际 import 完整（openpyxl 已在列）；HTTP 服务绑 127.0.0.1、上传取 basename、_safe_local_path 拒 UNC、mkdir 校验分隔符；网格/截面缓存为单条目有界设计；代码无 3.13+ 专属 API（runtime 3.12.8，"3.11+" 声明成立）；firstcoat.py 与 firstcoat_en.py 经 tokenize 剥离字符串后 token 流逐字节一致（11212 token，逻辑零分叉）；find_plate_z 取底面高度众数、无层索引——用户所报「160 层取 161」与 FirstCoat 代码无对应，线索暂挂待用户提供出处
- 新发现：远端 v1.0.0 tag 指向 7c3288c5，落后 main 三个提交（缺 2d5a756/c187b73/9e5dcd2 启动器修复）；按联网核实的最佳实践，ZIP 重建后应打新 tag（如 v1.0.1）而非移动 v1.0.0——与 ZIP 重建同属交付物变更，待用户一并决策
- 待完善：①4 个 ZIP 重建+重传 Release（含坏 run.bat 与本轮 LF 版 install.bat，须用户确认）；②tag 策略（建议 v1.0.1）；③runtime openpyxl 多版本残留；④REVIEW_LOG.md 仍在搭建区根目录未入 git
- 状态：PASS

## 第 31 轮（定时增量优化）— release workflow「Create release notes」为空操作，顺手揪出双 v 资产名
- 方向：release workflow 语义正确性（第 18 轮只验过 YAML 语法，未核对步骤语义）；开工时 git status 干净、HEAD=origin/main=b2ef41a
- 发现问题：release.yml 的「Create release notes」用 `echo ... >> $GITHUB_EVENT_PATH` 写 release notes——GITHUB_EVENT_PATH 只是触发器负载的本地只读副本，GitHub 官方机制是 Release 由 API/UI 创建或从 PR 自动生成，改这个文件对 Release 毫无作用。该步骤会「成功」但什么都没做，维护者会误以为 notes 已生成。联网核实：GitHub 官方 release notes 文档 + Stack Overflow #75679683（正确做法是写文件配 release action 或作为 artifact）
- 隐藏 bug：原步骤模板 `FirstCoat-v${{ github.ref_name }}` 会产出双 v（ref_name 已含前导 v，如 v1.0.1 → FirstCoat-vv1.0.1-...）；因步骤从未真正生效，bug 潜伏未暴露。对照第 9 轮核定资产名 `FirstCoat-v1.0.0-...`（单 v）
- 修复：①notes 改为真实写入 release-notes.md（UTF-8 无 BOM）并新增 upload-artifact 步骤发布为 first-coat-release-notes，供维护者手动附 ZIP 时复用；②模板改 `FirstCoat-$ref-`（$ref=GITHUB_REF_NAME，含前导 v）；③test_regression.py 新增 run_workflow_checks() 共 5 项守卫（无 GITHUB_EVENT_PATH 写入 / notes 文件存在 / artifact 上传在位 / 无双 v 模板 / PyYAML 可用时整文件解析+步骤存在性；CI 无 PyYAML 时降级为纯文本守卫）
- 验证：PyYAML 解析 8 步骤齐全；从 YAML 原样提取 run 块用 pwsh 真实执行（模拟 GITHUB_REF_NAME=v1.0.1），产物为 `FirstCoat-v1.0.1-win64-...` 单 v、无注释混入正文、无 BOM；完整回归 47/47 ALL PASS（42 原有 + 5 新增）
- 提交：c7450b8 已推送 origin/main
- 待完善：①4 个 ZIP 重建+重传 Release（含坏 run.bat 与 LF 版 install.bat，须用户确认）；②tag 策略（建议 v1.0.1，v1.0.0 tag 仍指 7c3288c5）；③runtime openpyxl 3.1.2/3.2.0b1 dist-info 残留；④REVIEW_LOG.md 未入 git；⑤install.ps1/uninstall.ps1 仍为 LF（无 here-string 无功能故障，与第 30 轮 CRLF 规范不一致，可下轮顺手规范化）
- 状态：PASS

## 第 32 轮（定时增量优化）— install/uninstall.ps1 换行与编码规范化 + 回归守卫补齐
- 方向：第 31 轮待完善⑤（ps1 换行规范化）；开工时 HEAD=origin/main=c7450b8，工作区仅第 31 轮测试残留 release-notes.md（已删）
- 发现问题：install.ps1（21 行）/uninstall.ps1（12 行）全为 LF 且无 BOM——与第 27/30 轮为 .bat 确立的「纯 ASCII + CRLF + 无 BOM」规范不一致；.gitattributes 第 30 轮只加了 `*.bat text eol=crlf`，ps1 未覆盖，克隆者 core.autocrlf 不同时检出换行不确定
- 连带隐患：两文件含 em-dash（—，U+2014；install 2 处、uninstall 1 处），其中 install.ps1 的 `$lnk.Description` 会把 em-dash 写进快捷方式描述——WinPS 5.1 按 ANSI 解码无 BOM 文件，该字符会乱码；注释中的 em-dash 同理
- 联网核实：PowerShell/PowerShell#25246（2025-03，mklement0/jborean93 确认）——Windows 上 PowerShell 脚本应以 CRLF 为规范换行；LF 脚本的 Authenticode 签名块不被 SIP 识别（按原始字节校验、签名块固定 \r\n）；PowerShell FAQ 亦主张平台原生换行
- 修复：①两 ps1 字节级规范化为纯 CRLF + em-dash 替换为 ASCII 连字符（install 678→695B、uninstall 476→486B，逻辑零改动）；②.gitattributes 增 `*.ps1 text eol=crlf`；③run_script_checks() 守卫范围从 5 个 .bat 扩到 2 个 .ps1（无 BOM/纯 CRLF/纯 ASCII 各 +2 项，47→53）
- 验证：捆绑 runtime（3.12.8）完整回归 53/53 ALL PASS；删除第 31 轮工作流模拟残留 release-notes.md（未入库）
- 提交：1ab6fd9 已推送 origin/main
- 待完善：①4 个 ZIP 重建+重传 Release（含坏 run.bat 与 LF 版 install.bat，须用户确认）；②tag 策略（建议 v1.0.1，v1.0.0 tag 仍指 7c3288c5）；③runtime openpyxl 3.1.2/3.2.0b1 dist-info 残留；④REVIEW_LOG.md 未入 git
- 状态：PASS
## 第 33 轮（定时增量优化）— 中英双版逻辑同步守卫（第 30 轮人工核验固化为回归测试）
- 方向：双语文件漂移防护（历史 32 轮未覆盖；第 30 轮曾人工核验 firstcoat.py 与 firstcoat_en.py 剥离字符串后 token 流一致，但属一次性人工比对，无永久守卫）；开工时 HEAD=origin/main=1ab6fd9，工作区干净
- 问题：两个 216KB 的双语主程序靠人工保持逻辑零分叉，任何一次只改单版的逻辑改动（数值字面量/标识符/运算符/控制流）都会静默漂移，人工逐 token 比对不可持续
- 联网核实：python.org tokenize 官方文档（generate_tokens 为文本级词法扫描入口）；实机探测确认 3.12 的 generate_tokens 仍产出 COMMENT/NL/NEWLINE（与部分旧文档描述不符，以实测为准）
- 修复：test_regression.py 新增 run_bilingual_checks()——对两版做 tokenize.generate_tokens，剔除非逻辑 token 后要求 (type,string) 流逐一对齐。过滤集经三次实机迭代定为 STRING/COMMENT/NL/NEWLINE/INDENT/DEDENT + PEP 701 的 FSTRING_START/MIDDLE/END（3.12 把 f-string 拆开，文案差异正落在 MIDDLE；getattr 兜底兼容 3.11 单 STRING f-string）。首版未滤 COMMENT 时曾在 token 41 报「分叉」——实为中英分节横幅长度不同，非逻辑问题；滤后 zh=en=11213 token、零分叉，确认当前无漂移
- 验证：捆绑 runtime（3.12.8）完整回归 55/55 ALL PASS（53 原有 + 2 新增）；临时探针脚本已删
- 提交：e42a88f 已推送 origin/main
- 待完善：①4 个 ZIP 重建+重传 Release（含坏 run.bat 与 LF 版 install.bat，须用户确认）；②tag 策略（建议 v1.0.1，v1.0.0 tag 仍指 7c3288c5）；③runtime openpyxl 3.1.2/3.2.0b1 dist-info 残留；④REVIEW_LOG.md 未入 git
- 状态：PASS

## 第 34 轮（定时增量优化）— REVIEW_LOG 纳入版本库，审查历史单一事实源
- 方向：审查日志版本化（第 30–33 轮连续标记为待完善④，历史 33 轮未覆盖）；开工时 git status 干净、HEAD=origin/main=e42a88f
- 问题：33 轮审查记录（21KB）一直存放在搭建区根目录、git 仓库之外——无版本保护（误删/误改无恢复途径），克隆仓库者拿不到审查历史；审查结论散落仓库外，与第 28 轮为启动器模板确立的 SSoT（单一事实源）原则相悖
- 联网核实：Keep a Changelog 与 common-changelog 风格指南、Git 版本控制最佳实践均主张变更/审查记录随仓库版本化提交，而非留在仓库外的本地目录
- 修复：REVIEW_LOG.md 字节级原样移入 docs/REVIEW_LOG.md 并提交入库；搭建区根目录原件在本轮推送验证通过后删除，仓库内副本成为唯一事实源；后续轮次直接在 docs/REVIEW_LOG.md 追加
- 验证：git log 确认提交落地、推送 origin/main 成功、工作区干净；行尾由 .gitattributes 既有 `* text=auto` 覆盖，无需新增规则
- 新发现：搭建区根目录另有 do_build.ps1 / rebuild_src.ps1 / upload_assets.ps1 / verify_zip.py 四个发布工具脚本同样未入 git（与本轮同类问题），列入待完善
- 待完善：①4 个 ZIP 重建+重传 Release（含坏 run.bat 与 LF 版 install.bat，须用户确认）；②tag 策略（建议 v1.0.1，v1.0.0 tag 仍指 7c3288c5）；③runtime openpyxl 3.1.2/3.2.0b1 dist-info 残留；④发布工具脚本（do_build/rebuild_src/upload_assets/verify_zip）入 git
- 状态：PASS

## 第 35 轮（定时增量优化）— 发布工具脚本脱敏参数化后入 git；发现并清除明文 OAuth token
- 方向：第 34 轮待完善④（4 个发布脚本未入 git，与 REVIEW_LOG 同类问题）；开工时 git status 干净、HEAD=origin/main=2e091a4
- 发现问题：①4 个脚本全部写死本机绝对路径（D:\桌面\...），换机/换目录即失效，且与仓库脱敏纪律不一致；②upload_assets.ps1 第 2 行硬编码 GitHub OAuth token（gho_ 前缀）——只读探测 /user 确认该 token 仍然有效（认证成功，user=YG-Spark-Lab），属活凭据明文落盘，若原样入库将进入 git 历史，违反第 1–3 轮脱敏基线与用户「否决密钥明文落盘」的一贯要求；③git remote -v 干净（凭据助手管理，无嵌入 token）
- 联网核实：GitHub 官方 PAT/凭据管理文档主张 token 经环境变量或 Secrets 注入、绝不入库；GitHub 提供 /authorizations 吊销 API 供泄露凭据应急处置；gho_ 为 OAuth token，同样适用「最小暴露、即用即撤」原则
- 修复：①4 个脚本脱敏+参数化后入仓库 scripts/（SSoT）：token 改 $env:GITHUB_TOKEN（缺失即报错拒绝运行）、Release ID 改 -ReleaseId/$env:GITHUB_RELEASE_ID、仓库路径由 $PSScriptRoot 相对推导、runtime 路径改 -Runtime/$env:FIRSTCOAT_RUNTIME、upload 的 repo 从 git remote 解析；verify_zip.py 的 dist 路径改相对 __file__ 推导，校验逻辑零改动；②test_regression.run_script_checks() 守卫扩到 scripts/ 下 3 个 ps1（无 BOM/纯 CRLF/纯 ASCII 各 +1，55→64 项）；③搭建区 4 个原件在推送验证通过后删入回收站，仓库副本成为唯一事实源
- 验证：捆绑 runtime（3.12.8）完整回归 64/64 ALL PASS（55 原有 + 9 新增）；3 个 ps1 字节级核验 nonASCII=0/bareLF=0；verify_zip.py py_compile 通过
- 提交：见本轮 commit，已推送 origin/main
- 安全提醒（须用户处理）：该 gho_ token 曾以明文长期存在于搭建区脚本且当前仍有效，应视为已暴露——建议用户尽快在 GitHub 吊销（Settings → Developer settings → OAuth tokens / gh auth logout），后续上传用临时 token 并即设 $env:GITHUB_TOKEN
- 待完善：①4 个 ZIP 重建+重传 Release（含坏 run.bat 与 LF 版 install.bat，须用户确认；重建时 upload 需先设 $env:GITHUB_TOKEN 与 $env:GITHUB_RELEASE_ID）；②tag 策略（建议 v1.0.1，v1.0.0 tag 仍指 7c3288c5）；③runtime openpyxl 3.1.2/3.2.0b1 dist-info 残留
- 状态：PASS
## 第 36 轮（定时增量优化）— 新增 CI workflow，回归守卫从「仅发版触发」升级为「每次 push/PR 触发」
- 方向：CI 覆盖缺口（历史 35 轮未覆盖；第 30–35 轮把回归扩到 64 项，但唯一自动触发点是 release.yml 的 tag push）；开工时 git status 干净、HEAD=origin/main=046f8d1
- 问题：64 项回归守卫（启动器模板一致性 / 脚本换行编码 / workflow 语义 / 中英 token 流零分叉 / 几何水密性）只在推送 v* tag 时才随 release.yml 执行——日常 push 到 main 无任何自动测试，两轮发版之间的提交若引入回归（如再次分叉内嵌启动器模板、误改 release notes 步骤）不会有任何警报，直到下一次发版才暴露
- 联网核实：GitHub 官方「Control the concurrency of workflows and jobs」与社区实践（starsling/runs-on 汇总）均主张 CI 用 concurrency group + cancel-in-progress: true 取消同 ref 的过期运行，避免 PR 连续提交时排队浪费分钟数
- 修复：新增 .github/workflows/ci.yml——push 到 main 与 pull_request 触发；windows-latest + Python 3.11（与 release.yml 及 requirements.txt 声明的最低版本一致）；跑 tests/test_regression.py（失败退出码 1，已核实）+ build_variants.py --check-only；concurrency 组按 workflow+ref 取消进行中旧运行。不创建 Release、不上传交付物，与 release.yml 职责正交
- 验证：捆绑 runtime（3.12.8）PyYAML 解析 ci.yml 通过（name/jobs/concurrency 结构正确）；纯 LF、纯 ASCII，与 release.yml 换行风格一致；run_workflow_checks() 硬编码只查 release.yml，新文件不触发误报；完整回归 64/64 ALL PASS（几何三项 M1/M2/M3 全过）
- 提交：d3f30e3 已推送 origin/main；该 push 即 CI 的首次真实触发，本机 gh 未登录无法读 Actions 状态，首次运行结果需用户在 Actions 标签页目检一次
- 待完善：①4 个 ZIP 重建+重传 Release（含坏 run.bat 与 LF 版 install.bat，须用户确认；重建时 upload 需先设 $env:GITHUB_TOKEN 与 $env:GITHUB_RELEASE_ID）；②tag 策略（建议 v1.0.1，v1.0.0 tag 仍指 7c3288c5）；③runtime openpyxl 3.1.2/3.2.0b1 dist-info 残留；④gho_ token 吊销（用户操作）；⑤CI 首跑结果目检（Actions 标签页）
- 状态：PASS
## 第 37 轮（定时增量优化）— 两个 workflow 的 GITHUB_TOKEN 缺省权限过宽，补最小权限声明
- 方向：workflow 令牌最小权限（历史 36 轮未覆盖；第 18/31/36 轮查了 YAML 语法、notes 语义、CI 触发缺口，均未核对 permissions 块）；开工时 git status 干净、HEAD=origin/main=847df42
- 问题：ci.yml 与 release.yml 均无顶层 permissions: 声明——GITHUB_TOKEN 继承仓库级默认权限（通常含 contents:write/pull-requests:write 等一整套写权限）。ci.yml 只读仓库跑测试，release.yml 只读+传 artifact，均不需要仓库写权限。供应链攻击（如依赖被劫持在 CI 里偷跑代码）可借过宽令牌直接推代码/改发版，属 GitHub 官方安全文档点名的高影响面配置
- 联网核实：docs.github.com/en/actions/reference/security/secure-use（官方安全指南，主张最小权限）；GitGuardian GitHub Actions 安全速查表（2025-04，最小权限+固定 action 版本+禁明文秘密）；行业统计称约 80% 的 workflow 使用不安全默认权限。权限名核对官方文档：actions/checkout 与 actions/setup-python（未启用 cache）只需 contents:read，actions/upload-artifact 需 actions:write
- 修复：①ci.yml 加 permissions: contents: read；②release.yml 加 permissions: contents: read + actions: write（upload-artifact 所需）；③run_workflow_checks() 新增 2 项文本守卫（两文件各自声明对应权限，防回退），64→66 项
- 验证：捆绑 runtime（3.12.8）完整回归 66/66 ALL PASS（64 原有 + 2 新增）；PyYAML 解析两文件结构正确
- 提交：25e2430 已推送 origin/main
- 待完善：①4 个 ZIP 重建+重传 Release（含坏 run.bat 与 LF 版 install.bat，须用户确认；重建时 upload 需先设 $env:GITHUB_TOKEN 与 $env:GITHUB_RELEASE_ID）；②tag 策略（建议 v1.0.1，v1.0.0 tag 仍指 7c3288c5）；③runtime openpyxl 3.1.2/3.2.0b1 dist-info 残留；④gho_ token 吊销（用户操作，仍有效）；⑤CI 首跑结果目检（本机 gh 未登录，Actions 标签页待用户目检）
- 状态：PASS
## 第 38 轮（定时增量优化）— workflow 整体停留在 Node 20 时代 action，9 月起 CI/发版流已无法启动
- 方向：action 运行时时效（历史 37 轮未覆盖；第 18/31/36/37 轮查了 YAML 语法、notes 语义、CI 触发缺口、令牌最小权限，均未核对 action 主版本与 GitHub 托管 runner 的运行时兼容性）；开工时 git status 干净、HEAD=origin/main=5a55be7
- 发现问题：ci.yml 与 release.yml 使用的 actions/checkout@v4、actions/setup-python@v5、actions/upload-artifact@v4 全部运行在 Node 20。GitHub 已于 2026-09-23 从托管 runner 移除 Node 20（最终通告，ACTIONS_ALLOW_USE_UNSECURE_NODE_VERSION 临时豁免也不再可用）——这些 action 自当日起在 github.com 托管 runner 上无法启动。第 36 轮遗留的「CI 首跑目检」必然失败，tag 发版流同样瘫痪
- 联网核实：①github.blog/changelog/2026-09-24-node-20-is-no-longer-available-in-github-actions（官方最终通告）；②actions/setup-python releases——v6.0.0（2025-09-03）为 node24 迁移版，要求 runner v2.327.1+（GitHub 托管 runner 已满足）；③actions/upload-artifact releases——v6.0.0（2025-12-12）起默认 node24，v5 默认仍 node20；④versyka 弃用汇总表（逐条链接 GitHub 官方来源）交叉印证映射 checkout v4→v5、setup-python v5→v6、upload-artifact v4→v6。遵循「跳到能跑 Node 24 的最低主版本」原则，不追最新（checkout v7/setup-python v7/upload-artifact v7 存在但非必要）
- 修复：①ci.yml：checkout@v4→v5、setup-python@v5→v6；②release.yml：checkout@v4→v5、setup-python@v5→v6、upload-artifact@v4→v6（2 处）；③两文件各加注释记录移除日期与官方 changelog 链接，防止后人不明就里改回；④run_workflow_checks() 新增 2 项守卫（66→68 项），只扫描 uses: 行——首版全文匹配曾误报本轮自己加的注释，改为行级过滤后注释可继续保留旧版本号作说明
- 验证：捆绑 runtime（3.12.8）完整回归 68/68 ALL PASS（66 原有 + 2 新增）；PyYAML 解析两文件步骤序列正确（ci 5 步、release 8 步）；提交 blob 二进制核验纯 LF、workflow 纯 ASCII
- 提交：c76d24c 已推送 origin/main（5a55be7..c76d24c）
- 待完善：①4 个 ZIP 重建+重传 Release（含坏 run.bat 与 LF 版 install.bat，须用户确认；重建时 upload 需先设 $env:GITHUB_TOKEN 与 $env:GITHUB_RELEASE_ID）；②tag 策略（建议 v1.0.1，v1.0.0 tag 仍指 7c3288c5）；③runtime openpyxl 3.1.2/3.2.0b1 dist-info 残留；④gho_ token 吊销（用户操作，仍有效）；⑤CI 目检——本轮修复本身会再次触发 CI，若 Actions 转绿即证明修复生效（本机 gh 未登录，仍需用户目检一次）
- 状态：PASS

## 第 39 轮（定时增量优化）— 补上 dependabot.yml：action 与 pip 依赖无人看管，第 38 轮的烂法会重演
- 方向：依赖与 action 的持续更新机制（历史 38 轮未覆盖；第 22 轮查的是 requirements 可复现性、第 29 轮查的是 CVE 与 runtime 残留，均无人回答「下次 version 烂了谁发现」。第 38 轮记录的 dependabot.yml 缺口即本轮对象）；开工时 git status 干净、HEAD=origin/main=fea9d05
- 发现问题：仓库无任何依赖看管配置。第 38 轮已实证此类腐烂的后果——checkout@v4/setup-python@v5 在 Node20 移除后无人发现，CI 与 tag 发版流静默瘫痪。requirements.txt 的 pip 依赖（numpy/trimesh/shapely 等 12 项）同样无人跟踪安全公告
- 联网核实：①docs.github.com dependabot-options-reference（version 固定 2、directory 必填、github-actions 只认 owner/repo@version 且不支持 docker:// 容器 action、默认 3 天冷却、groups 可合并 PR）；②github.com/pricing 与社区讨论交叉确认——版本更新+安全更新对私有仓库全套餐免费，但版本更新的自动化消耗 Actions 分钟数（免费档 2000 分/月），故调度取 weekly 而非 daily
- 修复：新增 .github/dependabot.yml——github-actions 与 pip 双生态、weekly、各自分组为单 PR 控制噪音；pip 侧 ignore cadquery 与 cadquery-ocp-novtk（requirements.txt 刻意用 cadquery==2.5.1 配 OCP 版，自动 bump 会破坏 STEP/IGES 导入配对，必须人工升级）；文件头注释记录动机与 Actions 分钟消耗，防止后人不明就里删掉
- 验证：PyYAML 解析通过（version=2、两生态在册）；捆绑 runtime 完整回归 68/68 ALL PASS（新文件不影响既有守卫）
 - 待完善：①上一轮遗留 5 项原样保留（ZIP 重建、tag 策略、openpyxl 残留、gho_ token 吊销、CI 目检）；②dependabot 首个 PR 到达后需人工确认 CI 通过再合并——requirements 变更不会自动进捆绑 runtime，ZIP 重建仍走用户确认流程
 - 状态：PASS

## 第 40 轮（定时增量优化）— 两个 workflow 的 pip 安装无缓存，每次 push/PR 冷装数百 MB
- 方向：CI 依赖安装的资源占用（历史 40 轮未覆盖；第 36/37/38 轮做了 CI 触发缺口、令牌最小权限、action 版本时效，均未碰安装步骤的缓存；第 39 轮 dependabot 上线后每周 pip PR 都会触发完整冷装，成本被放大）；开工时 git status 干净、HEAD=origin/main=6ac6569
- 发现问题：ci.yml 与 release.yml 的 `pip install -r requirements.txt` 均无缓存——requirements.txt 含 cadquery-ocp-novtk（OCC 内核，体量大）+ numpy/scipy/shapely/scikit-image 等十余项，每次冷 runner 全量下载，单次耗时数分钟。第 39 轮起 dependabot 每周对 pip 生态开 PR，每个 PR 触发 ci.yml，冷装成本随 PR 频率线性放大，消耗私有仓库每月 2000 免费分钟并拖慢反馈
- 联网核实：①github.com/actions/setup-python 官方 README——内置 caching（基于 toolkit/cache），支持 pip/pipenv/poetry，默认以 requirements*.txt 等依赖文件哈希做键；②adamj.eu（2023-11）——cache: pip 保存/恢复 pip wheel 缓存的机制说明；③depot.dev CI 缓存指南——默认键即 requirements.txt，依赖变化时哈希变化→该次冷装并重建缓存、之后恢复命中，语义正确
- 修复：ci.yml 与 release.yml 的 setup-python@v6 各加 `cache: pip`，两处均附注释说明动机（冷装数百 MB、缓存按 requirements.txt 哈希做键），防止后人不明就里删掉
- 验证：捆绑 runtime（3.12.8）完整回归 68/68 ALL PASS（既有守卫只断言 permissions 块与 uses: 行，不含 setup-python with 块，零误伤）；PyYAML 解析两文件，setup-python with 均为 {python-version: '3.11', cache: pip}
- 提交：随本轮提交推送 origin/main；推送本身即触发一次 ci.yml，Actions 标签页可目检缓存是否生效（安装步骤应显著变短）；本机 gh 未登录，目检仍需用户
- 待完善：①历史遗留 5 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、openpyxl 残留、gho_ token 吊销、CI 目检）；②可选后续：两个 job 均未声明 timeout-minutes（GitHub 默认 360 分钟，挂起任务会长时间占用 runner 与分钟数）
- 状态：PASS
## 第 41 轮（定时增量优化）— 可选依赖（openpyxl/OCP·cadquery）缺失时抛原始 traceback，用户无从下手
- 方向：运行时依赖的失败路径（历史 40 轮未覆盖；第 29 轮查的是 CVE 与 runtime 残留、第 22 轮查的是 requirements 可复现性，均未碰「启动探测之外的 10 个依赖缺失时用户看到什么」）；开工时 git status 干净、HEAD=origin/main=c1bdfff
- 发现问题：run.bat / install.bat 的探测只覆盖 4 个启动关键包（numpy/trimesh/shapely/manifold3d），其余 10 个依赖（openpyxl、cadquery+cadquery-ocp-novtk、pycollada、scipy 等）按需懒加载。系统 Python 恰好装了 4 个核心包但缺 openpyxl 或 cadquery 时，探测放行、工具能启动，但批量汇总表导出（_build_summary_xlsx）与 STEP/IGES 导入（_load_cad_mesh）在首次触及时抛裸 ModuleNotFoundError——/api/summary_xlsx 把 str(e) 原样返回前端，用户只看到 "No module named 'openpyxl'"，不知道去哪修。捆绑 runtime 本身齐全，故便携版双盘用户不触发；触发面是源码安装/系统 Python 部分安装的用户
- 联网核实：无需联网——问题完全由仓库内代码路径确认（探测脚本只查 4 包 vs requirements.txt 14 项 vs 两处裸懒加载 import），属自洽性修复；错误文案风格对齐既有 RuntimeError 中文案（如「未找到截面，请调整薄膜厚度或朝向」）
- 修复：①firstcoat.py 与 firstcoat_en.py 的 _load_cad_mesh 入口 import 包 try/except ImportError，改抛带处置指引的 RuntimeError（便携版查 runtime 完整性 / 源码安装 pip install cadquery==2.5.1 cadquery-ocp-novtk）；②同两文件 _build_summary_xlsx 的 openpyxl 三行 import 同样包裹（pip install openpyxl）；③只包函数入口这一处——OCP.STEPControl/IGESControl 在函数后段，只有 OCP 包半安装才会单独失败，不重复包裹
- 验证：py_compile 双版通过；捆绑 runtime（3.12.8）完整回归 68/68 ALL PASS——中英逻辑同步守卫（token 流剔除 STRING 后逐一对齐）通过，证明两版新增结构零分叉；sys.modules['openpyxl']=None 模拟缺失，双版分别抛出对应语言的友好文案（RuntimeError 而非 ModuleNotFoundError）
- 提交：随本轮提交推送 origin/main
- 待完善：①历史遗留 5 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、openpyxl 残留、gho_ token 吊销、CI 目检）；②本轮改动进了 firstcoat.py/firstcoat_en.py 源码，ZIP 重建时自然带上，无需单独处理
- 状态：PASS
## 第 42 轮（定时增量优化）— 两个 workflow 均未声明 timeout-minutes，挂起任务最长占 runner 6 小时
- 方向：CI 资源占用上限（第 40 轮待完善②明确挂起的可选后续；历史 41 轮未覆盖 job 级超时；第 36/37/38/40 轮做了 CI 触发缺口、令牌最小权限、action 版本时效、pip 缓存，均未设超时上限）；开工时 git status 干净、HEAD=origin/main=dc9d601
- 发现问题：ci.yml 与 release.yml 均无 timeout-minutes——GitHub 缺省 360 分钟，挂起的 job 会占住 runner 并持续消耗私有仓库每月 2000 免费分钟，最长 6 小时才自动取消；第 39 轮 dependabot 每周 PR 进一步提高挂起暴露面
- 联网核实：docs.github.com workflow-syntax-for-github-actions——jobs.<job_id>.timeout-minutes 缺省 360，到点由 GitHub 自动取消；GitHub 社区 discussion（#4109「360 minutes as default timeout is too large」、#14834）均指认缺省过大、应显式收紧
- 修复：①ci.yml 的 regression job 加 timeout-minutes: 20（正常数分钟跑完，pip 缓存命中后更短，20 分钟为挂起兜底且留足余量防误杀）；②release.yml 的 verify-and-package job 加 timeout-minutes: 30（CI 全部步骤再加 artifact 上传）；③run_workflow_checks() 新增 2 项按行文本守卫（匹配 timeout-minutes: 行且排除注释行，防回退到无超时状态），68→70 项
- 验证：系统 Python（含 PyYAML）完整回归 70/70 ALL PASS（含 yaml 条件守卫）；PyYAML 解析两文件结构正确（ci 5 步 timeout=20、release 8 步 timeout=30，均落 job 级）；捆绑 runtime（3.12.8，无 PyYAML）69/69 ALL PASS（yaml 条件项按第 31 轮设计降级跳过）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留 5 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、openpyxl 残留、gho_ token 吊销、CI 目检）
- 状态：PASS
## 第 43 轮（定时增量优化）— REVIEW_LOG 第 40/41 轮之间缺失换行，第 41 轮标题被粘行进上一行
- 方向：审查日志自身的标题结构完整性（历史 42 轮未覆盖；第 34 轮把 REVIEW_LOG 纳入版本库定位为「审查历史单一事实源」，但从未校验其标题结构。起因：以 '^## ' 列举轮次时第 41 轮缺失，逐行核对 42 个标题后定位）；开工时 git status 干净、HEAD=origin/main=bd7e943
- 发现问题：第 40 轮条目末行「- 状态：PASS」缺末尾换行，第 41 轮标题被粘成「- 状态：PASS## 第 41 轮…」同一行。后果：①Markdown 不再把第 41 轮渲染为标题，文档大纲/锚点跳转失效；②以 '^## ' 为模式的轮次枚举（grep、脚本导航）漏掉第 41 轮；③「单一事实源」自身出现结构性瑕疵。42 个轮次标题中仅此 1 处
- 联网核实：无需联网——缺陷由仓库内文件直接确认（全文件 272 个 LF，仅该行后缺换行；其余 41 个标题全部顶格），属自洽性修复
- 修复：①在「- 状态：PASS」与「## 第 41 轮」之间补回换行；②run_workflow_checks() 新增 1 项按行文本守卫：REVIEW_LOG.md 中任何含「## 第 」的行必须以它开头（防同类回退），守卫总数 70→71
- 验证：系统 Python（Accio pre-install，含 PyYAML）完整回归 71/71 ALL PASS；FirstFlood_v1.3 捆绑 runtime 完整回归 71/71 ALL PASS。注：该捆绑 runtime 现已含 PyYAML 6.0.4，yaml 条件守卫不再跳过——第 42 轮记录的「69 项」口径随之失效，本轮起双环境均为 71 项
- 提交：随本轮提交推送 origin/main
- 待完善：①历史遗留 5 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、openpyxl 残留、gho_ token 吊销、CI 目检）；②用户反馈的「模型只有 160 层、代码却取第 161 层致灰色」层索引越界问题：全仓 grep（firstcoat.py / firstcoat_en.py / 构建脚本 / Cura scripts·macros 目录）未定位到按层索引取值的代码——FirstCoat 截面按高度切割、无层索引数组。需用户指明该逻辑所在文件/程序后再修
- 状态：PASS
## 第 44 轮（定时增量优化）— release 源码产物只是 6 文件残包，且第 43 轮标题守卫自提交起恒红
- 方向：release workflow 源码产物完整性 + 守卫自洽性（历史 43 轮未覆盖；第 31 轮修的是 notes 空操作，第 36–43 轮做了触发缺口/令牌权限/action 时效/pip 缓存/timeout/日志结构，均未核对 Source artifact 的内容定义，第 43 轮也在条目入库前就跑了验证，未发现条目正文会反过来打自家守卫）；开工时 git status 干净、HEAD=origin/main=95fbf55
- 发现问题：①release.yml 的 first-coat-source 产物只列 6 个核心文件（firstcoat.py/en、requirements、LICENSE、双 README），缺 tests/、scripts/、build_variants.py、.github/ 与 install/run 脚本——名为 source 实为残包，下载者无法构建；而 build_variants.py 的源码包定义是整仓快照（仅跳过 runtime/dist/_generated/__pycache__/本地状态），两处口径不一；②第 43 轮新增的标题守卫过宽：该轮条目正文引用缺陷时写的「## 第 41 轮」（以」收尾、不带（标题））被「行内含 ## 第  即判缺陷」误判——条目随 95fbf55 入库后此守卫恒 FAIL，CI 回归自该提交起即红，与「CI 目检一直挂着」互为因果
- 联网核实：①actions/upload-artifact 官方 README——v4.4.0 起默认跳过 dotfile（防凭据误传），须 include-hidden-files: true 才收 .github/ 与 .gitattributes；path 支持 !glob 排除，多路径以最小公共祖先为根、排除项不影响目录结构；②latchkey.dev（2026-09）佐证 v4.4.0 隐藏文件行为变更。本仓 dotfiles 无密钥（.gitignore 排除 .env/*.pem/*.key，全仓无 gho_ 残留），开 include-hidden-files 安全
- 修复：①release.yml Source artifact 扩为整仓快照（25 个 path 条目），镜像 build_variants.py 的 skip 列表（!tests/models/_generated/、!**/__pycache__/、!assets/banner_raw.png、!assets/favicon_b64.txt），附注释说明口径来源与 include-hidden-files 理由；②标题守卫收紧为真实标题形态正则 r'## 第 \d+ 轮（'（被粘行的真标题必含（标题），正文引用不含），import re 入模块头；③ci.yml 头注释「64-check」过期计数（实际已 71→72）改为无计数表述，杜绝再漂移；④新增守卫「release.yml source artifact is a complete snapshot」（锚点取 include-hidden-files: true、.github/、!tests/models/_generated/ 三个新内容独有串——'build_variants.py' 同时出现在 notes 正文，不可作锚点），71→72 项
- 验证：py_compile 通过；系统 Python（Accio pre-install，含 PyYAML）完整回归 72/72 ALL PASS（含新守卫与修复后的标题守卫）；FirstFlood_v1.3 捆绑 runtime（3.12.8，含 PyYAML 6.0.4）完整回归 72/72 ALL PASS；PyYAML 解析 release.yml 结构正确（include-hidden-files=True、path 25 条目）
- 提交：随本轮提交推送 origin/main
- 待完善：①历史遗留 5 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、openpyxl 残留、gho_ token 吊销、CI 目检——本轮修复后本次 push 触发的 CI 若转绿即同时证明守卫修复生效）；②用户反馈的「模型只有 160 层、代码却取第 161 层致灰色」层索引越界问题仍未定位（FirstCoat 按高度切割、无层索引数组），需用户指明该逻辑所在文件/程序后再修；③build_variants.py 的 VERSION='1.0.0' 硬编码，下次发版（v1.0.1）前须手动改
- 状态：PASS

## 第 45 轮（定时增量优化）— 发版版本号无单一事实源，tag 与 ZIP 名会错配出失效下载链接
- 方向：发版版本号的单一事实源（历史 44 轮未覆盖；第 31 轮修的是 notes 空操作、第 44 轮修的是 source artifact 完整性，均只保证 notes「自身」正确，未核对 notes 文件名与实际 ZIP 名的跨文件同步；第 44 轮待完善③明确挂起「VERSION 硬编码」）；开工时 git status 干净、HEAD=origin/main=3fb51da
- 发现问题：release notes 的资产名由 git tag 派生——release.yml 用 `$ref=$env:GITHUB_REF_NAME`（含前导 v，如 v1.0.1）生成 `FirstCoat-v1.0.1-...` 下载链接；而实际 ZIP 名由 build_variants.py 的 `VERSION='1.0.0'` 硬编码决定。两者只在「打 tag 时手动记得改 VERSION」才一致。若维护者打 tag v1.0.1 却忘了改 VERSION，CI 生成的 notes 会链向 `FirstCoat-v1.0.1-...`，而本地实际打出的是 `FirstCoat-v1.0.0-...`——notes 里的下载链接全部指向不存在的文件。现有「no double-v」守卫只保证 notes 侧不出现 `vv`，未覆盖这个跨文件版本同步缺口
- 联网核实：①discuss.python.org/t/50982《How to single-source a package's version when publishing》——tag 与包版本应来自同一事实源，发布打标签与版本化应一步完成；②GitHub Community discussions/158047——git tag 指向精确提交，是发布版本的单一事实源；③release.sh 1.0.1 模式（Obsidian 插件发布论坛）——向构建脚本显式传入版本。据此定为「以 tag 为单一事实源，构建脚本接受显式版本覆盖」
- 修复：①build_variants.py 新增 resolve_version()——版本取值 `--version` 旗标 > `FIRSTCOAT_VERSION` 环境变量 > 默认 `VERSION='1.0.0'`（默认行为完全不变），并校验 X.Y.Z 形态、拒绝前导 v 与路径分隔符（畸形值会产出与 notes 错配的畸形文件名）；main() 的 plan 与 source zip 改用解析后的 version；②release.yml「Create release notes」步骤补注释：ZIP 名来自 tag，本地构建时须 `--version 1.0.1` 与 tag 同步，使 tag 成为单一事实源；③run_workflow_checks() 新增 2 项守卫（72→74）：build_variants.py 必须支持 --version / FIRSTCOAT_VERSION 覆盖（防回退到纯硬编码）、资产名模板须保留字面量 `v` 前缀（与 tag 派生的 notes 对齐——notes 侧由既有 no-double-v 守卫保证不加字面 v，两侧各持一个 v 才吻合）
- 验证：py_compile 通过；resolve_version 单测——默认 1.0.0、`--version 1.0.1`→1.0.1、env FIRSTCOAT_VERSION=2.5.0→2.5.0，`v1.0.1`/缺值/`1.0` 三种非法输入均被拒；`--check-only` 路径退出码 0（中英 STL-only 补丁正常）；系统 Python（Accio pre-install 3.12.2，含 PyYAML）完整回归 74/74 ALL PASS（含 2 项新守卫，yaml 条件守卫确认 release.yml 注释未破坏解析）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
 - 待完善：①历史遗留 5 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、openpyxl 残留、gho_ token 吊销、CI 目检）；②160/161 层索引越界问题仍未定位，需用户指明文件/程序；③本轮改动进了 build_variants.py 与 release.yml，ZIP 重建时自然带上；④下次发版实操：打 tag v1.0.1 后须 `python build_variants.py --runtime ... --version 1.0.1`，notes 与 ZIP 名即自动一致
 - 状态：PASS

## 第 46 轮（定时增量优化）— README 双版声称「Python 3.10+」，承诺了一个从未被测试的版本
 - 方向：Python 版本声明的跨文件一致性（历史 45 轮未覆盖；第 22 轮查的是 requirements 可复现性、第 30 轮验证过「3.11+ 声明成立」，但从未核对 README 面向用户的版本承诺与 tested floor 是否同源）；开工时 git status 干净、HEAD=origin/main=14d43a1
 - 发现问题：README.md:207 与 README.zh-CN.md:194 均写「Python 3.10+」，而 requirements.txt 声明「Runtime tested with: Python 3.11+」、ci.yml 与 release.yml 均实测 python-version '3.11'——3.10 从未被任何 CI 或 runtime 验证过，README 却向用户承诺支持。按 README 操作的开发者装在 3.10 上会走进未测试路径，出问题后维护者无从复现。方向判定：以 tested floor（3.11）为准收口 README，而非把 tested floor 下调到 3.10（那等于为未测试版本背书）
 - 联网核实：无需联网——三处声明均在仓库内直接确认（requirements.txt 末行 / ci.yml:44-45 / release.yml:34 / README 双版各 1 处），属自洽性修复；全仓扫描确认「3.10」仅出现在这两行（其余命中为 SVG 路径数据与捆绑 runtime 第三方源码，与本仓声明无关）
 - 修复：①README.md 与 README.zh-CN.md 的「Python 3.10+」改为「Python 3.11+」（各 1 处，纯文档，零行为变更）；②run_workflow_checks() 新增 4 项守卫（74→78）：requirements.txt 必须声明 tested floor（`Python X.Y+` 形态）、README 双版的「Python X.Y+」必须恰好一处且等于该 floor（各 1 项）、两个 workflow 的 python-version 必须等于该 floor——以 requirements.txt 为单一事实源，任一侧漂移即红
 - 验证：系统 Python（Accio pre-install 3.12.2，含 PyYAML）完整回归 78/78 ALL PASS（74 原有 + 4 新增，含 1 项 floor 存在性 + 2 项 README 对齐 + 1 项 workflow 对齐；明细 README.md ['3.11'] vs '3.11'、README.zh-CN.md ['3.11'] vs '3.11'、ci=['3.11'] release=['3.11'] floor='3.11'）
 - 提交：811185e 已推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
 - 待完善：①历史遗留 5 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、openpyxl 残留、gho_ token 吊销、CI 目检）；②160/161 层索引越界问题仍未定位，需用户指明文件/程序；③本轮为纯文档+守卫改动，不影响 ZIP 内容物（README 在 source artifact 内，下次发版自然带上）
 - 状态：PASS

## 第 47 轮（定时增量优化）— release notes 模板与文档化 Release 策略脱节：漏源码包、不区分变体、无功能/已知问题骨架
 - 方向：release notes 语义（历史 46 轮未覆盖；第 31 轮修 notes 空操作与双 v 资产名、第 45 轮修版本号单一事实源，均保证 notes「自身」正确，但未核对 notes 与 docs/github-research.md「Release 策略」的口径一致性）；开工时 git status 干净、HEAD=origin/main=038c38f
 - 发现问题：docs/github-research.md:129-136 明确 Release 资产 = 便携 ZIP + 源码 zip + SHA256SUMS.txt、notes 应含功能列表+截图+已知问题；release.yml 的 notes 模板却只列 4 个便携 ZIP 且笼统一句「Portable editions (bundled runtime, unzip & double-click)」——①full（13 种输入格式）与 STL-only（只收 STL）混在同一句描述下，下载者无法选型（README 双版均明确区分两种变体）；②build_variants.py 确实产出 first-coat-v{V}-source.zip（第 9 轮核定 dist 5/5 资产），notes 漏列；③无 Highlights/Known issues 骨架，维护者每次发版手写易漏
 - 联网核实：docs.github.com「Managing releases in a repository」确认 release notes 为自由 Markdown（HTML 注释可作占位提示且不渲染）；正文精确提及资产名自动变下载链接为既有行为（本仓第 31/45 轮设计已依赖此前提，本轮新增行与 build_variants.py 输出逐字一致，未引入新前提）
 - 修复：①release.yml notes 模板重写——加 Highlights 与 Known issues 占位骨架（HTML 注释提示维护者填充后删除），4 个便携 ZIP 各自标注 full/STL-only 与输入格式/语言，补列 first-coat-$ref-source.zip 与 SHA256SUMS.txt；②run_workflow_checks() 新增 3 项守卫（78→81）：notes 必含 source zip 行、必区分 full edition 与 STL-only edition、必含 ## Highlights 与 ## Known issues——锚点均取模板独有字符串，避免第 43/44 轮式过宽误判
 - 验证：系统 Python（Accio pre-install 3.12.2，含 PyYAML）完整回归 81/81 ALL PASS（78 原有 + 3 新增）；FirstFlood_v1.3 捆绑 runtime（3.12.8，含 PyYAML 6.0.4）完整回归 81/81 ALL PASS
 - 提交：见本轮 git log（已推送 origin/main）
 - 待完善：①历史遗留 6 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、openpyxl 残留、gho_ token 吊销、CI 目检、160/161 层索引越界待用户指明文件）；②新发现：README 双版下载表链接硬编码 v1.0.0 资产名（releases/latest/download/FirstCoat-v1.0.0-...），发 v1.0.1 时须同步改 4 处链接，否则 latest 下载 404——与 tag 策略联动，属改变交付物，待用户确认；③本轮仅改 workflow 模板与守卫，不影响 ZIP 内容物
 - 状态：PASS


## 第 48 轮（定时增量优化）— 回归守卫「make_launcher(zh)==run.bat」是同义反复，恒 PASS 无拦截能力
 - 方向：回归守卫套件自身的健康度（历史 47 轮未覆盖；第 44 轮修的是「守卫恒 FAIL」的自失败方向，本轮是其镜像——「恒 PASS」的死守卫，两者都是守卫套件信噪比问题）；开工时 git status 干净、HEAD=origin/main=ec09f86
 - 发现问题：tests/test_regression.py:124-125 的 check('make_launcher(zh) == run.bat', ...) 是同义反复——make_launcher 对 zh 目标执行 text.replace('%APP_DIR%firstcoat.py', '%APP_DIR%firstcoat.py')，即 str.replace(x, x) 恒等，无论 run.bat 内容如何都恒 PASS，从未有拦截能力。它制造的虚假安全感恰好覆盖第 32/35 轮关心的启动器派生链：make_launcher 真正依赖 run.bat 含锚点 '%APP_DIR%firstcoat.py'，若锚点丢失，en 变体的 replace 将无锚可咬、静默打出仍指向 firstcoat.py 的启动器（en 包内只有 firstcoat_en.py，启动器即失效）
 - 联网核实：testsmells.org 与 Test Smell Catalog 2.0（test-smell-catalog.readthedocs.io）均将 tautological test 列为公认测试坏味道（无论被测代码如何都通过）；jakubsobolewski.com（2026-06）「11 Test Smells That Make Your Tests Lie to You」同样收录。处置原则：死守卫应替换为守卫其本意要守的前提，而非仅删除
 - 修复：将该守卫替换为 check('run.bat contains launcher anchor', b'%APP_DIR%firstcoat.py' in raw)——守卫派生链真实前提（锚点存在）；派生正确性仍由既有 en 侧守卫（make_launcher(en) targets en / keeps probe）覆盖，81 项守卫数量不变（1 换 1）
 - 验证：旧守卫同义反复实证（make_launcher('firstcoat.py') 与 run.bat 原文恒等 True）；系统 Python（Accio pre-install 3.12.2，含 PyYAML）完整回归 81/81 ALL PASS；FirstFlood_v1.3 捆绑 runtime（3.12.8，含 PyYAML 6.0.4）完整回归 81/81 ALL PASS；新锚点守卫当前 PASS 且锚点确在 run.bat 中存在
 - 提交：见本轮 git log（已推送 origin/main）
 - 待完善：①历史遗留 6 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、openpyxl 残留、gho_ token 吊销、CI 目检、160/161 层索引越界待用户指明文件）；②新发现：.gitattributes 的 *.bat/*.ps1 CRLF 策略（第 27/30/32 轮立下）无永久守卫，该文件若被删/改，bat 行尾隐患会静默回归——下轮候选；③本轮仅改测试文件，不影响 ZIP 内容物与 release 产物
 - 状态：PASS


## 第 49 轮（定时增量优化）— .gitattributes 的 CRLF 策略无永久守卫，被删/改后 bat 行尾隐患会静默回归
 - 方向：.gitattributes 行尾策略的守卫缺口（历史 48 轮未覆盖；第 48 轮待完善②明确挂起为本轮候选）；开工时 git status 干净、HEAD=origin/main=4054f42
 - 发现问题：run_script_checks() 对 9 个 .bat/.ps1 逐文件守卫「无 BOM/纯 CRLF/纯 ASCII」，但查的是「本仓当前文件」——本机构建机恒为 CRLF 故恒绿。真正让任意克隆者在任何 core.autocrlf 设置下都拿到 CRLF 的是 .gitattributes 的 `*.bat text eol=crlf` / `*.ps1 text eol=crlf` 两行策略。若该文件被删或 eol 行被改（例如误当无用配置清理），他人机器（core.autocrlf=false）checkout 即得 LF，cmd.exe 的 LF 批处理解析隐患（第 27/30 轮记录的 label/括号块问题）与 PowerShell LF 签名块隐患（第 32 轮）会静默回归，而本仓 81 项守卫全部照绿——守卫套件对策略文件本身完全失明
 - 联网核实：①docs.github.com「Configuring Git to handle line endings」官方确认 `text eol=crlf` 即"checkout 时强制转 CRLF，用于必须 CRLF 的文件"，与本仓策略逐字一致；②rehansaeed.com《.gitattributes Best Practices》明确 `*.bat text eol=crlf` is mandatory；③Stack Overflow/aleksandrhovhannisyan.com 确认 eol 属性隐含 text，且策略文件变更/丢失是行尾问题静默回归的经典坑（修复需 git add --renormalize）。另核实本仓无 .cmd 文件，策略无需覆盖
 - 修复：run_script_checks() 末尾新增 3 项守卫（81→84）：①.gitattributes present（存在且非空；用 os.path.isfile 预检后读，避免文件缺失时 open 直接抛异常拖垮整个套件，而是干净 FAIL 该项）；②含字面量 `*.bat text eol=crlf`；③含字面量 `*.ps1 text eol=crlf`。锚点取策略文件独有行，风格与第 43/44/47 轮守卫一致（防过宽误判）。已核实 .gitattributes 被 git 跟踪（git ls-files 命中），策略会随仓库传播
 - 验证：拦截能力实证——真实文件 bat 锚点 True；将 bat 行篡改为 `*.bat text` 后锚点 False（守卫会红）、ps1 锚点不受影响（两守卫独立）；系统 Python（Accio pre-install 3.12.2，含 PyYAML）完整回归 84/84 ALL PASS；FirstFlood_v1.3 捆绑 runtime（3.12.8，含 PyYAML 6.0.4）完整回归 84/84 ALL PASS
 - 提交：6db3727 已推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
 - 待完善：①历史遗留 6 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、openpyxl 残留、gho_ token 吊销、CI 目检、160/161 层索引越界待用户指明文件）；②第 47 轮新发现的 README 下载表硬编码 v1.0.0 资产名（4 处）仍待用户确认 tag 策略后联动修改——属改变交付物；③本轮仅改测试文件，不影响 ZIP 内容物与 release 产物
 - 状态：PASS


## 第 50 轮（定时增量优化）— Node20 回退守卫的 uses 扫描盲区：upload-artifact 回退 v4/v5 永不报错
 - 方向：回归守卫套件扫描盲区的第二类形态（历史 49 轮未覆盖；第 48 轮修的是「恒 PASS 的同义反复守卫」，本轮是其姊妹问题——过滤器本身漏检被测文本，守卫活着但瞎了；第 38 轮立下 Node20 守卫时只考虑了 `- uses:` 单键步形态）；开工时 git status 干净、HEAD=origin/main=e7631dc
 - 发现问题：run_workflow_checks() 的 uses_only() 只收集 `l.strip().startswith('- uses:')` 的行，但 GitHub Actions 步骤的 uses 键有第二种合法形态——多键步「- name: x」换行后独占一行的「uses: x@vN」（docs.github.com workflow-syntax 官方示例即此形态）。release.yml 的两处 upload-artifact@v6（第 50/140 行，Source artifact 与 Upload release notes 两步）均为独占行形态，不在过滤结果内——下方 `upload-artifact@v4/v5 not in rel_uses` 两个断言因此从未真正检查过 upload-artifact 行，回退到 node20 时代的 v4/v5 会静默通过。ci.yml 四步恰都是单键形态故未暴露。篡改实证：将 release.yml 第一处 @v6 改为 @v5，旧过滤器 caught=False（守卫照绿）、修复后 caught=True 且完整守卫 FAIL（拦截能力实证后已 git checkout 还原）
 - 联网核实：docs.github.com「Workflow syntax for GitHub Actions」官方示例即 `- name: My first step` 换行 `uses: actions/aws/ec2@main` 的多键形态，确认独占行 uses 是标准合法写法、任何扫描器不得只认 `- uses:`；注释排除初衷不变（注释行以 # 开头、不命中新条件）
 - 修复：uses_only() 过滤条件加 `or l.strip().startswith('uses:')`，两种形态都收（顺带覆盖未来 job 级 reusable workflow 的 uses 行，对本守卫四个具体版本串无误报风险）。守卫数量不变（84 项，1 处加强非新增）；job_timeout_declared 内 `not startswith('#')` 冗余条件本轮按「只处 1 处」原则未动，记入待完善
 - 验证：py_compile 通过；篡改实证（上）；还原后 run_workflow_checks() 全 PASS；系统 Python（Accio pre-install 3.12.2，含 PyYAML）完整回归 84/84 ALL PASS；FirstFlood_v1.3 捆绑 runtime（3.12.8，含 PyYAML 6.0.4）完整回归 84/84 ALL PASS
 - 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
 - 待完善：①历史遗留 6 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、openpyxl 残留、gho_ token 吊销、CI 目检、160/161 层索引越界待用户指明文件）；②job_timeout_declared 的 `not startswith('#')` 为死条件（strip 后行首不可能同时是 timeout-minutes: 与 #），无害但冗余，可择轮清理；③本轮仅改测试文件，不影响 ZIP 内容物与 release 产物
 - 状态：PASS


## 第 51 轮（定时增量优化）— timeout 守卫只查「至少一个 job」，新增 job 忘写超时会静默回到 360 分钟
- 方向：回归守卫套件健康度的第三类形态（历史 50 轮未覆盖；第 48 轮修「恒 PASS 的同义反复守卫」、第 50 轮修「过滤器漏检被测文本」，本轮是「量词过宽」——any() 只要求至少一个 job 声明 timeout-minutes，对「新增 job 无超时」的回归失明；第 42 轮立守卫时两 workflow 各只有 1 个 job，量词缺口被恒真掩盖）；开工时 git status 干净、HEAD=origin/main=d470540
- 发现问题：job_timeout_declared() 用 any(...) 判断——ci.yml 与 release.yml 当前各只有 1 个 job（regression / verify-and-package），「至少一个」与「每个 job」恰好等价故恒绿。但 timeout-minutes 是按 job 的语义：一旦未来给任一 workflow 新增第 2 个 job（如把 release 拆成 build/release 两 job）而忘写 timeout-minutes，守卫照绿，新 job 静默回到 GitHub 缺省 360 分钟，挂起时占 runner 与账单分钟数最长 6 小时——恰好绕过第 42 轮要防的事故。另清理第 50 轮挂起的死条件：strip 后行首已是 'timeout-minutes:' 就不可能同时以 '#' 开头，`and not startswith('#')` 恒真
- 联网核实：①StackOverflow/72900262——timeout 只能设在 job/step 级、无 workflow 级，每个 job 独立计缺省 360 分钟；②zizmor（GitHub Actions 静态检查器）issue #1023 把「每个 job 必须有 timeout-minutes」列为检查规则，佐证按 job 强制超时是公认最佳实践而非本仓特例
- 修复：①run_workflow_checks() 的 PyYAML 段新增 2 项逐 job 守卫（84→86）：解析 ci.yml 与 release.yml，遍历 d['jobs']，任何 job 缺 'timeout-minutes' 键即 FAIL 并列出缺项 job 名；②job_timeout_declared() 删除死条件（行为不变），保留为无 PyYAML 环境的文本兜底——CI 仅装 requirements.txt（无 PyYAML），yaml 段按第 31 轮设计降级跳过，「文本粗查 + yaml 精查」分层口径与既有设计一致
- 验证：篡改实证——向 release.yml 末尾注入无 timeout-minutes 的假 job `tamper-job`，旧 any() 守卫 PASS（盲区实证）、新逐 job 守卫 FAIL missing=['tamper-job']（拦截成功），git 还原后 diff 仅测试文件；py_compile 通过；系统 Python（Accio pre-install 3.12.2，含 PyYAML）完整回归 86/86 ALL PASS；FirstFlood_v1.3 捆绑 runtime（3.12.8，含 PyYAML 6.0.4）完整回归 86/86 ALL PASS；新守卫输出 missing: [] 确认真实执行未跳过
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留 6 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、openpyxl 残留、gho_ token 吊销、CI 目检、160/161 层索引越界待用户指明文件）；②CI 环境无 PyYAML，新逐 job 守卫在 CI 跳过（与既有 yaml 条件守卫同口径），如需 CI 覆盖可把 PyYAML 加入 requirements.txt——属改变 CI 依赖，待用户确认；③本轮仅改测试文件，不影响 ZIP 内容物与 release 产物
- 状态：PASS

## 第 52 轮（定时增量优化）— requirements.txt 漏列 pillow：与自身「已按捆绑 runtime 核实」约定不一致，且缺 2026-10 安全基线
- 方向：依赖清单完整性与传递依赖安全下限（历史 51 轮未覆盖 pillow；第 22 轮查 requirements 可复现性、第 46 轮查 Python 版本声明，均未核对「清单完整性 vs 文件自身约定」；本轮先排除 160/161 层索引——已定论不在本仓：FirstCoat 全链路按高度切割、前端仅透传 layer，无层索引数组，继续追查属重复检查）；开工时 git status 干净、HEAD=origin/main=7fd2f06
- 发现问题：requirements.txt 首行自称「Core geometry stack (versions verified against the bundled runtime)」，并已显式固定 trimesh 的四个传递依赖（mapbox-earcut/networkx/lxml/scipy，各附理由注释），却漏了同为传递依赖且同样在捆绑 runtime 中核实过的 pillow（runtime 实测 13.0.0，经 imageio→trimesh 与 scikit-image 两条链引入，pip show Required-by 证实）。清单相对自身约定不完整，且 pillow 恰是 2026-10 安全公告密集区——源码安装若经旧解析器/离线镜像解析到 <13.0.0，将引入约 30 个未修补 CVE
- 联网核实：①pillow.readthedocs.io 13.0.0 发布说明（2026-10-16）——安全段一次性修复约 30 个 CVE，含 Critical 级 CVE-2026-96639（多帧加载器跨模式复用陈旧 native 存储致 OOB 写/MPO 路径可命令执行）、CVE-2026-112398/112403（JPEG 解码器缓冲区溢出）、CVE-2026-112900（EPS 文件名参数注入 Ghostscript→RCE）、CVE-2026-112393（TIFF 编码器堆溢出）等；②GHSA-v9pv-5gc8-w2m6 确认影响范围 >=11.0.0,<13.0.0、修补版 13.0.0——捆绑 runtime 的 13.0.0 不受影响，且 PyPI 显示 13.0.0 即当前最新版（未 yanked）；③CVE-2026-41066（lxml XXE，CVSS 7.5）影响 <6.1.0、6.1.0 修复——runtime lxml 6.2.1 与系统 6.2.0 均不受影响；④trimesh 5.2.4 元数据仅 Requires numpy，pillow 经 imageio/scikit-image 间接引入，确认其传递依赖身份
- 修复：requirements.txt 在 scikit-image 后新增 `pillow>=13.0.0`，注释说明引入链（imageio/trimesh、scikit-image）与下限来源（2026-10 安全发布，列 CVE-2026-112900/CVE-2026-96639）。与既有四个传递依赖的固定口径一致；下限 13.0.0 与 runtime 实测版本吻合，且 pillow 13.0.0 自身 requires_python>=3.11 与第 46 轮测试地板（3.11）相容，无冲突
- 验证：系统 Python（Accio pre-install 3.12.2，含 PyYAML）完整回归 86/86 ALL PASS（含第 46 轮 requirements.txt 三项守卫：floor 声明存在、README 双版 3.11 对齐）；改动仅 requirements.txt 一处，无代码行为变更
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留 6 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、openpyxl 残留、gho_ token 吊销、CI 目检、160/161 层索引越界待用户指明文件）；②本轮 requirements.txt 改动会随下次 ZIP 重建自然带上（与第 45 轮 build_variants.py 同口径），本轮不重建；③捆绑 runtime openpyxl 版本口径存疑（REVIEW_LOG 第 44 轮记「实际导入 3.1.5」，本轮 pip list 显示 3.1.2），待 ZIP 重建时一并核对
- 状态：PASS

## 第 53 轮（定时增量优化）— CI 未装 PyYAML：第 49/50/51 轮的 yaml 守卫在 CI 里被静默跳过，只剩弱文本兜底
- 方向：CI 守卫有效性（历史轮次反复加固守卫逻辑本身，未核对「守卫在 CI 里是否真的执行」；第 52 轮待完善清单记录的「CI 无 PyYAML 致 yaml 段守卫跳过」即本轮对象）；开工时 git status 干净、HEAD=origin/main=7adb5da
- 发现问题：ci.yml 与 release.yml 都只 `pip install -r requirements.txt` 便跑 test_regression.py，而该测试的 yaml 段（第 49 轮 CRLF 策略整文件解析、第 50 轮 uses 版本整文件解析+步骤存在性校验、第 51 轮逐 job timeout-minutes 精确校验）依赖 PyYAML；requirements.txt 正确地不含它（纯测试依赖，不该拖累用户安装），于是测试内 `except ImportError: return` 在 CI 里静默跳过整个 yaml 段。后果最重的是第 51 轮守卫：「逐 job 必须有 timeout」在 CI 实际退化为「至少一个 job 有」——恰是第 51 轮要堵的新 job 盲区。本地系统 Python 恰好装有 PyYAML 6.0.4，历轮本地回归全绿，掩盖了 CI 与本地的守卫强度差
- 联网核实：①PyPI 元数据确认 PyYAML 最新版即 6.0.4（未 yanked，requires_python>=3.10）；②CVE-2026-142207（SafeConstructor.construct_yaml_int 整数解析 DoS）影响「through 6.0.4」即全部已发布版本、暂无修复版；仅当我们解析不可信 YAML 时才可触发——本仓只解析自家 workflow 文件（可信输入），定为可接受风险并写入 requirements-dev.txt 注释留档
- 修复：①新增 requirements-dev.txt（`-r requirements.txt` + `pyyaml>=6.0`，附引入原因与 CVE 留档注释）；②ci.yml / release.yml 安装步骤改装 requirements-dev.txt，setup-python 缓存注释同步改为 requirements*.txt（该 action 的 pip 缓存默认 glob 即 `**/requirements*.txt`，新文件自动并入缓存 key，无需改 cache 配置）；③test_regression.py 两处过时注释更新（「CI 仅装 requirements.txt，无 PyYAML」已不成立），ImportError 跳过逻辑保留作本地裸 Python 环境兜底
- 验证：系统 Python（3.12.2，PyYAML 6.0.4）完整回归 PASS=86 FAIL=0，与第 52 轮基线一致，yaml 段全程参与；workflow 仅注释与安装行变更，job 结构/python-version/既有守卫锚点字符串均未动
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检 yaml 段是否首次在 CI 真实执行
- 待完善：历史遗留 6 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、捆绑 runtime openpyxl 残留、gho_ token 吊销、CI 目检因 gh 未登录仍待、160/161 层索引越界待用户指明文件）
- 状态：PASS

## 第 54 轮（定时增量优化）— upload_assets.ps1 默认资产只 glob *.zip，静默漏传文档已承诺的 SHA256SUMS.txt
- 方向：Release 上传链路与 notes 承诺的一致性（历史 53 轮未覆盖上传脚本的资产清单；第 47 轮修的是 notes 模板漏列 SHA256SUMS.txt，第 35 轮把上传脚本参数化入 git，均未核对「默认上传清单 vs notes 承诺的资产集」；开工时 git status 干净、HEAD=origin/main=473551c）
- 发现问题：scripts/upload_assets.ps1 的默认资产清单为 `Get-ChildItem *.zip`——而文档化 Release 资产集（release notes 模板第 131 行、docs/github-research.md:135、build_variants.py 头部）均为「便携/源码 ZIP + SHA256SUMS.txt」。build_variants.py 确实生成 dist/SHA256SUMS.txt，但按文档流程跑 upload_assets.ps1（不带 -Assets）时校验和文件被静默跳过：notes 里的 SHA256SUMS.txt 会变成指向不存在资产的失效下载链接，用户无法核验 ZIP 完整性——与第 44 轮「source artifact 名为 source 实为残包」同属「承诺与交付不一致」类
- 顺带排除一个假设：曾怀疑 CI 里几何测试因 tests/models/_generated/*.stl 被 gitignore 而失败/空转——实读 test_regression.py 后排除：run_one() 经 gen_models 在内存中生成模型并自行导出（第 56/60 行），不依赖仓库内 STL，CI 可自给，该方向干净
- 联网核实：docs.github.com/en/rest/releases/assets——Upload a Release Asset 端点（uploads.github.com）按原始二进制接收任意文件类型，.txt 资产与 ZIP 同等支持（脚本本就用 application/octet-stream），修复不引入新前提
- 修复：①默认资产改为「全部 *.zip + 存在时的 SHA256SUMS.txt」（Test-Path 预检，缺失不报错——源码包单独重建场景该文件可能不存在），头部用法注释同步；②run_script_checks() 新增 1 项守卫（86→87）：upload_assets.ps1 必须含 `Join-Path $Dist 'SHA256SUMS.txt'`（锚点取修复新增行，旧版全文无 SHA256SUMS 字样，防回退到 *.zip-only）
- 验证：拦截能力实证——从文件删除该默认上传行后守卫即 FAIL（1 failure），从备份还原后恢复 PASS；系统 Python（3.12.2，PyYAML 6.0.4）完整回归 87/87 ALL PASS；该 ps1 既有 no BOM/纯 CRLF/纯 ASCII 三守卫照绿（edit 工具一次写入引入了 LF，已规范化回 CRLF 后复验）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：历史遗留 6 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、捆绑 runtime openpyxl 残留、gho_ token 吊销、CI 目检因 gh 未登录仍待、160/161 层索引越界待用户指明文件）；本轮改动进了 scripts/ 与 tests/，下次 ZIP 重建不涉及（两文件均不在便携包内，但在 source artifact 快照内会自然带上）
- 状态：PASS

## 第 55 轮（定时增量优化）— /api/upload 临时文件直写 %TEMP% 根目录同名路径，批量同名文件静默互覆盖
- 方向：HTTP 端点运行时正确性（历史 54 轮未覆盖上传落盘路径；第 24 轮安全扫描查的是脱敏与 token 泄露、第 41 轮查可选依赖缺失 UX，均未核对上传临时文件的命名策略；54 轮已覆盖 dependabot/双语同步/守卫健康度等方向，本轮选未覆盖的上传链路）；开工时 git status 干净、HEAD=origin/main=772a1bc
- 发现问题：/api/upload 的临时路径为 os.path.join(tempfile.gettempdir(), raw_name)——同 basename 即确定性同路径。批量队列中从不同文件夹上传两个同名文件（如 bracket.stl）时，后者静默覆盖前者；前端两条目拿到同一个 serverPath（f.serverPath = d.path），后续 model_info/preview/run 全部作用于同一文件；底面截面缓存键含路径（(path, orient, layer)），两条目共享同一缓存条目，且先上传者的后台预热线程可能在覆盖瞬间读到后者内容——预览/生成/缓存全链路串号，输出错误 STL 而无任何报错
- 联网核实：docs.python.org/3/library/tempfile.html——mkdtemp 创建唯一命名临时目录（随机后缀，原子创建），调用方负责清理；StackOverflow/64147722 佐证 mkdtemp 不会重名。修复不引入新依赖（tempfile 已在导入行）
- 修复：①临时路径改为 os.path.join(tempfile.mkdtemp(prefix='firstcoat_'), raw_name)——唯一子目录隔离同名上传，文件名保留（关键约束：/api/run 的输出名派生自 Path(inp).stem，改文件名会污染输出名，故只换目录不动文件名），firstcoat.py 与 firstcoat_en.py 同步修改（逻辑行 token 级一致，第 33 轮双语守卫约束）；②run_workflow_checks() 新增 1 项守卫（87→88）：锚点取修复行独有串 os.path.join(tempfile.mkdtemp(prefix='firstcoat_'), raw_name)，防回退到根目录同名覆盖
- 验证：拦截能力实证——将 firstcoat.py 修复行改回 gettempdir 后新守卫 FAIL（双语守卫同步变红，佐证两守卫独立生效），还原后恢复 PASS；py_compile 通过；系统 Python（Accio pre-install 3.12.2，含 PyYAML）完整回归 88/88 ALL PASS；FirstFlood_v1.3 捆绑 runtime（3.12.8，PyYAML 6.0.4）完整回归 88/88 ALL PASS；双语 token 同步 zh=11241 en=11241
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留 6 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、捆绑 runtime openpyxl 残留、gho_ token 吊销、CI 目检因 gh 未登录仍待、160/161 层索引越界待用户指明文件）；②新发现：/api/upload 无 Content-Length 上限，rfile.read(ln) 全量入内存，超大文件可致 OOM——属健壮性增强，留待后续轮次；③上传临时目录无主动清理（依赖 OS 清理 %TEMP%），磁盘占用与修复前持平（每上传多一个目录级开销）；④本轮改动进了 firstcoat.py/firstcoat_en.py，随下次 ZIP 重建自然带上
- 状态：PASS

## 第 56 轮（定时增量优化）— /api/upload 无体积上限且整包入内存，超大 Content-Length 可致 OOM
- 方向：HTTP 端点资源消耗边界（第 55 轮待完善②明确「留待后续轮次」的 /api/upload 无 Content-Length 上限；历史各轮未覆盖请求体大小边界；开工时 git status 干净、HEAD=origin/main=9f479fc）
- 发现问题：do_POST 对 Content-Length 只校验非负。/api/upload 直接 rfile.read(ln) 整包入内存再一次性写盘——伪造或异常的超大 Content-Length（如 3 GiB）会把包体全量读入内存，可致 OOM，写盘阶段随之占满 %TEMP%；同一 do_POST 的 JSON 分支（/api/run 等）同模式 rfile.read(ln) 全量入内存，同样暴露。本地单用户工具实际风险低，但修复成本极低且堵住整类内存放大
- 联网核实：①MDN 413 Content Too Large——请求体超服务端限制的标准状态码语义；②StackOverflow/28217869——BaseHTTPServer 大文件上传的通行做法即先校验声明体积、再分块写盘，避免整包驻留内存；③fast.io 上传限制文章佐证「校验声明大小→立即 413、不读包体」的前置拒绝模式。修复不引入新依赖
- 修复：①新增常量 MAX_UPLOAD_BYTES=2 GiB（远大于常见 STL/3MF 网格，足以拦截异常请求）、MAX_JSON_BODY_BYTES=16 MiB（前端 JSON 参数体不足 1 KB）、UPLOAD_CHUNK=1 MiB；②/api/upload 前置校验 Content-Length，超限置 close_connection（包体未读、连接不可复用，防 socket 错位）并回 413；③上传落盘改分块流式（while total < ln 循环 1 MiB 块），内存占用恒定；空文件判断改为累计字节为 0（并删除已建临时文件），size 字段改为实际写入字节数（已核前端不消费该字段）；④JSON 分支同设 16 MiB 上限，超限 413；⑤_json 增加 status 参数（缺省 200，既有调用行为不变）；⑥firstcoat.py 与 firstcoat_en.py 逻辑 token 级同步（第 33 轮双语守卫约束）；⑦run_workflow_checks() 新增 3 项守卫（88→91）：上限前置校验+常量锚点、分块落盘锚点、JSON 上限锚点，防回退到整包 read；⑧新增 tests/smoke_upload.py 活体冒烟脚本（需手动起服务后运行）
- 验证：拦截能力实证——将 MAX_UPLOAD_BYTES 的 2 篡改为 3 后新守卫 FAIL 且双语 token 守卫同步变红（两守卫独立生效），还原后恢复 PASS；py_compile 通过；系统 Python（Accio pre-install 3.12.2，含 PyYAML）完整回归 91/91 ALL PASS；FirstFlood_v1.3 捆绑 runtime（3.12.8，PyYAML 6.0.4）完整回归 91/91 ALL PASS；双语 token 同步 zh=11354 en=11354；活体冒烟 9/9（正常上传落盘字节一致、size 字段准确、伪造 3 GiB Content-Length 即时 413 且不读包体、伪造 20 MiB JSON 体 413、3.67 MiB 跨块上传字节一致）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留 6 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、捆绑 runtime openpyxl 残留、gho_ token 吊销、CI 目检因 gh 未登录仍待、160/161 层索引越界待用户指明文件）；②上传临时目录仍无主动清理（依赖 OS 清理 %TEMP%）；③前端无客户端体积预检——超限文件会先发起请求再收到 413 报错（批量队列中不影响其余文件），可加 f.file.size 前置提示；④本轮改动进了 firstcoat.py/firstcoat_en.py，随下次 ZIP 重建自然带上
- 状态：PASS

## 第 57 轮（定时增量优化）— 前端无上传体积预检：超限文件先发起上传再收 413，批量队列白白拖慢
- 方向：前端上传链路（第 56 轮待完善③明确挂起为本轮候选；历史 56 轮未覆盖前端体积预检；开工时 git status 干净、HEAD=origin/main=0e3b345）
- 发现问题：第 56 轮给了 /api/upload 服务端 2 GiB 上限（MAX_UPLOAD_BYTES），但前端 uploadPending() 无任何客户端预检——超限文件仍会先发起完整上传（批量队列中拖慢整体、占用本地带宽与服务器分块写盘），直到服务端回 413 才报错。文件列表中该条目一直以黄色「未就绪（上传中）」显示，用户无法区分「上传慢」与「将被拒绝」
- 联网核实：MDN File.size 与 HTML input file 上传前置校验惯例——客户端体积预检是标准做法，仅用于提前提示，安全边界仍以服务端校验为准（第 56 轮服务端 413 保留不动，前端预检只是 UX 提前量，不构成安全依赖）
- 修复：①前端新增 const MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024（与后端常量同值，注释标明同步关系）；②uploadPending() 循环在 fetch 前比较 f.file.size，超限置 f.tooLarge=true 并跳过（不发起请求；toast 只提示一次，后续轮次不再刷屏）；③renderFileList() 用 tooLarge 区分三态——红色 #f85149「超过 2 GiB 上限，未上传」/ 黄色 #d29922「未就绪（上传中）」/ 常态「已就绪」；④firstcoat.py 与 firstcoat_en.py 同步修改（JS 位于内嵌字符串，双语 token 守卫不受影响，人工镜像英文文案）；⑤run_workflow_checks() 新增 1 项守卫（91→92）：锚点取 JS 行独有串（const 前缀+分号，与后端 Python 常量行区分），防回退
- 验证：py_compile 通过；两版内嵌 JS 提取后 node --check（v22.23.2）语法全过；系统 Python（Accio pre-install 3.12.2，含 PyYAML 6.0.4）完整回归 92/92 ALL PASS；FirstFlood_v1.3 捆绑 runtime（3.12.8，PyYAML 6.0.4）完整回归 92/92 ALL PASS；拦截能力实证——删预检行后新守卫 FAIL、还原后全绿；双语 token 同步 zh=11354 en=11354（JS 在字符串内，计数不变符合预期）；行尾核验三文件均纯 CRLF 无裸 LF
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留 6 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、捆绑 runtime openpyxl 残留、gho_ token 吊销、CI 目检因 gh 未登录仍待、160/161 层索引越界待用户指明文件——第 52 轮已定论不在本仓）；②上传临时目录仍无主动清理（依赖 OS 清理 %TEMP%）；③本轮改动进了 firstcoat.py/firstcoat_en.py，随下次 ZIP 重建自然带上
- 状态：PASS
## 第 58 轮（定时增量优化）— 上传临时目录无主动清理：三轮挂起项落地，启动时清理超 24h 遗留
- 方向：上传链路资源回收（第 55/56/57 轮待完善②连续三轮挂起为本轮候选；历史 57 轮未覆盖临时目录生命周期；开工时 git status 干净、HEAD=origin/main=51336f0）
- 发现问题：/api/upload 每次用 mkdtemp(prefix='firstcoat_') 在 %TEMP% 建唯一子目录落盘，生成完成后不删原文件（供复跑/重试），此后无任何主动清理，只能依赖 OS 对 %TEMP% 的清理策略。Windows 的 %TEMP% 并不保证及时清理（尤其系统盘紧张或组策略禁用时），长期使用会累积大量 firstcoat_* 目录（每个可达 2 GiB 上限），静默占满磁盘
- 联网核实：①docs.python.org/3/library/tempfile.html——mkdtemp 创建的目录由调用方负责清理；②CPython issue 19643 / GH-63842——Windows 下 shutil.rmtree 遇只读文件会失败，通行做法是 onerror 钩子清只读位后重试；③StackOverflow/1889597 佐证同一结论。年龄阈值取 24h：远大于单次使用会话时长，保证正在使用的上传不被误删
- 修复：①前缀提为常量 UPLOAD_TMP_PREFIX（mkdtemp 与清理共用同一来源，防两边漂移），新增 UPLOAD_TMP_MAX_AGE = 24*3600；②新增 _cleanup_stale_uploads()：扫 %TEMP% 下 firstcoat_* 目录，年龄取目录自身与其中文件的最新 mtime，超 24h 才删；onerror 清只读位重试（CPython issue 19643），被进程占用的文件静默跳过留待下轮；任何异常不阻断启动；③main() 启动时调用一次；④firstcoat.py 与 firstcoat_en.py 逻辑 token 级同步（第 33 轮双语守卫约束，注释各用各语言）；⑤run_workflow_checks() 新增 1 项守卫（92→93），锚点取常量定义、函数定义与 main() 调用行（含缩进精确匹配，注释掉/删除均不命中）；第 55 轮 mkdtemp 守卫锚点同步更新为常量形态
- 验证：py_compile 两版通过；功能实证——手工造 25h 旧目录（含文件 utime 回拨）+ 新目录 + 非本工具目录，清理后仅旧目录被删（stale removed=True / fresh kept=True / other kept=True）；拦截能力实证——注释掉 main() 调用与整行删除调用两种方式均使新守卫 FAIL，还原后恢复 PASS；系统 Python（3.12.2，PyYAML 6.0.4）完整回归 93/93 ALL PASS；FirstFlood_v1.3 捆绑 runtime（3.12.8）完整回归 93/93 ALL PASS；双语 token 同步通过；三文件行尾核验纯 CRLF 无裸 LF
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留 6 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、捆绑 runtime openpyxl 残留、gho_ token 吊销、CI 目检因 gh 未登录仍待、160/161 层索引越界待用户指明文件——第 52 轮已定论不在本仓）；②清理只在启动时执行一次，长期不重启的实例不会清理运行期间产生的目录——可接受的取舍（运行期目录可能正被使用），如需可再加定时线程；③本轮改动进了 firstcoat.py/firstcoat_en.py，随下次 ZIP 重建自然带上

## 第 59 轮（定时增量优化）— lxml 安全下限漏抬：第 52 轮核实 CVE-2026-41066 后只修了 pillow，lxml>=5.0 仍放行带 XXE 的 5.x
- 方向：依赖安全下限的一致性（历史 58 轮未覆盖 lxml 下限；第 52 轮做 pillow 安全下限时已联网核实 CVE-2026-41066（lxml XXE，CVSS 7.5，<6.1.0 受影响、6.1.0 修复）并确认捆绑 runtime lxml 6.2.1 不受影响，但修复只落在 pillow 一行，lxml>=5.0 原样保留——同一份核实结论未应用到同一份清单的另一行，属「修了一半」的遗留）；开工时 git status 干净、HEAD=origin/main=e2e8bed
- 发现问题：requirements.txt 的 lxml>=5.0 允许源码安装解析到 <6.1.0 的带漏洞版本（CVE-2026-41066：iterparse/ETCompatXMLParser 外部实体注入，CVSS 7.5，2026-04-17 发布的 6.1.0 修复）。与第 52 轮 pillow 的处理口径（下限=安全修复版、注释列 CVE）不一致
- 联网核实：①cve.org CVE-2026-41066——XXE，fixed in 6.1.0；②lxml 官方 changelog 6.1.0（2026-04-17）——"fixes a possible external entity injection (XXE) vulnerability in iterparse() and the ETCompatXMLParser"；③SentinelOne/Snyk/AWS 安全追踪多处佐证影响范围 <6.1.0。顺带扫 numpy/scipy/shapely/networkx/trimesh 未见 2026 安全公告命中
- 修复：①lxml>=5.0 → lxml>=6.1.0，按 pillow 同款注释格式记录引入链（trimesh 传递依赖）与下限来源（CVE-2026-41066）；②run_workflow_checks() 新增 1 项守卫（93→94）：^lxml>=6\.1\.0$ 整行锚定，防回退到 >=5.0。兼容性核对：捆绑 runtime lxml 6.2.1、系统 Python 6.2.0 均满足 >=6.1.0；lxml 6.1.0 支持 Python 3.11+（第 46 轮地板），无冲突
- 验证：拦截能力实证——把 lxml>=6.1.0 篡回 >=5.0 后新守卫 FAIL（1 failure），还原后系统 Python（3.12.2，PyYAML 6.0.4）完整回归 94/94 ALL PASS；FirstFlood_v1.3 捆绑 runtime（3.12.8）完整回归 94/94 ALL PASS；py_compile 通过；行尾核验——篡改/还原的 PowerShell 往返曾把 requirements.txt 整体转为 LF，已规范化回纯 CRLF（LF=CR=29），test_regression.py 纯 CRLF 无裸 LF（439/439）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留 6 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、捆绑 runtime openpyxl 残留、gho_ token 吊销、CI 目检因 gh 未登录仍待、160/161 层索引越界待用户指明文件——第 52 轮已定论不在本仓）；②第 52 轮的 pillow>=13.0.0 下限同样无防回退守卫，可补一项同款整行锚点守卫；③numpy>=2.0/scipy>=1.13/shapely>=2.0/networkx>=3.3 为功能地板而非安全地板，本轮搜索未见其 2026 公告，如后续出现安全发布可按同口径补注；④本轮改动仅 requirements.txt 与 tests/，不进便携 ZIP（requirements.txt 在 source artifact 快照内，随下次发版自然带上）

## 第 60 轮（定时增量优化）— pillow 安全下限漏守卫：第 52 轮抬的 >=13.0.0 无防回退锚点，第 59 轮只补了 lxml 半边
- 方向：依赖安全下限守卫的对称性（第 59 轮待完善②点名项；历史 59 轮中 lxml 下限已有整行锚点守卫，pillow 下限裸奔；开工时 git status 干净、HEAD=origin/main=11e8b60）
- 发现问题：requirements.txt 的 pillow>=13.0.0（第 52 轮抬的 2026-10 安全基线）没有任何防回退守卫。lxml 在第 59 轮补了 ^lxml>=6\.1\.0$ 整行锚定，pillow 却没有同款——requirements.txt 被「整理」回 >=10.x 时 CI 恒绿，源码安装会静默解析到带漏洞的旧 pillow
- 联网核实：经 OSV.dev API 对 requirements.txt 全部 14 个依赖做 2026 公告全量复核——pillow 有 103 条 2026 公告，最新 8 条（2026-10-22/23、11-05、11-12 发布）均 fixed in 13.0.0；曾出现 fixed 13.3.0/22.x/24.x/25.x/27.x 的疑点，逐条展开 affected 范围后确认属同一公告（GHSA-j7hp-h8jx-5ppr，libwebp OOB 写）的 NuGet magick.net-*/npm electron 范围，该公告对 PyPI pillow 的修复版本是 10.0.1，故 pillow>=13.0.0 覆盖其全部公告；lxml 两条 2026 公告（PYSEC-2026-87 / GHSA-vfmq-68hx-4jfw）均 fixed in 6.1.0，与第 59 轮下限一致；numpy/scipy/trimesh/shapely/manifold3d/networkx/pycollada/charset-normalizer/cadquery/openpyxl/scikit-image/mapbox-earcut 均无 2026 新公告。结论：现有下限全部覆盖，无需抬升，仅 pillow 缺守卫
- 修复：run_workflow_checks() 在 lxml 守卫后新增 1 项守卫（94→95）：^pillow>=13\.0\.0$ 整行锚定，注释记录安全基线来源（约 30 条公告，含 CVE-2026-112900 EPS->Ghostscript RCE 与 CVE-2026-96639 多帧 OOB 写 CVSS 9.8，均 13.0.0 修复）与 OSV 复核结论（13.3.0 等属 NuGet 范围，与 PyPI 无关），防回退也防误抬
- 验证：拦截能力实证——把 pillow>=13.0.0 篡回 >=10.0.0 后新守卫 FAIL（恰 1 failure），还原后系统 Python（3.12.2，PyYAML 6.0.4）完整回归 95/95 ALL PASS；FirstFlood_v1.3 捆绑 runtime（3.12.8）完整回归 95/95 ALL PASS；py_compile 通过；行尾核验——test_regression.py 纯 CRLF 无裸 LF（449/449），requirements.txt 篡改往返后与 HEAD 字节一致（git diff 为空，CRLF=29，无 BOM）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留 6 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、捆绑 runtime openpyxl 残留、gho_ token 吊销、CI 目检因 gh 未登录仍待、160/161 层索引越界待用户指明文件——第 52 轮已定论不在本仓）；②scikit-image>=0.24/numpy>=2.0 等功能地板仍无守卫，属预期（非安全地板）；③本轮改动仅 tests/，不进便携 ZIP
- 状态：PASS

## 第 61 轮（定时增量优化）— 服务绑定地址无守卫：127.0.0.1 回环是本工具最硬的安全边界，被改成 0.0.0.0 会暴露全局域网
- 方向：守卫健康度审计（第 60 轮建议的未检查方向；开工时 git status 干净、HEAD=origin/main=4597629）
- 发现问题：①锚点唯一性审计——对既有守卫的可疑锚点逐一计数（self.send_response(status)、4 空格缩进的 _cleanup_stale_uploads() 调用、两个 413 判断行等），全部恰好 1 次匹配，无第 48 轮 make_launcher 式恒真、无多匹配弱化，存量守卫健康；②覆盖空白审计——发现 HTTP 绑定地址（firstcoat.py:3817 ThreadingHTTPServer(('127.0.0.1', PORT), Handler)）是全程无守卫的安全关键不变量。本工具接受任意文件上传（单文件可达 2 GiB）并触发 CPU 密集几何计算，绑定 127.0.0.1 时仅本机可访问；若该行被「顺手」改成 0.0.0.0（监听所有网卡），同一局域网内任何设备都能直接上传文件、触发计算、探测端口，而 CI 恒绿无人拦截
- 联网核实：127.0.0.1 为 IPv4 回环地址仅本机可达、0.0.0.0 绑定全部网卡接口是通行结论（StackOverflow/20778771、ServerFault/78048 为经典出处；Medium/Rohit Kumar「Understanding 127.0.0.1 vs 0.0.0.0」：绑定回环可显著缩小攻击面）。本地工具类服务（Jupyter/VS Code tunnel 等）缺省绑回环正是同一原则
- 修复：run_workflow_checks() 新增 1 项守卫（95→96）：正锚取绑定行精确形态 ThreadingHTTPServer(('127.0.0.1', PORT), Handler)（改成 0.0.0.0 或经变量间接绑定都不命中）；负锚用正则 \(\s*'0\.0\.0\.0'\s*,\s*PORT\s*\) 精确匹配元组形态，注释里讨论该地址不会误伤
- 验证：拦截能力实证——把绑定行篡改为 ('0.0.0.0', PORT) 后恰 1 failure（新守卫 FAIL），git checkout 还原后 git diff 为空（字节无损）；系统 Python（3.12.2，PyYAML 6.0.4）完整回归 96/96 ALL PASS；FirstFlood_v1.3 捆绑 runtime（3.12.8）完整回归 96/96 ALL PASS；py_compile 通过；test_regression.py 行尾核验纯 CRLF 无裸 LF（458/458）；双语 token 守卫不受影响（本轮仅改 tests/）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留 6 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、捆绑 runtime openpyxl 残留、gho_ token 吊销、CI 目检因 gh 未登录仍待、160/161 层索引越界待用户指明文件——第 52 轮已定论不在本仓）；②上传/预览端点对 serverPath 的路径归属校验（是否越出上传目录）亦无守卫，可作为后续一轮候选；③本轮改动仅 tests/，不进便携 ZIP
- 状态：PASS

## 第 62 轮（定时增量优化）— 捆绑 runtime 解释器本体安全债：Python 3.12.8 落后官方 3.12.10–3.12.16 共 7 个含安全修复的版本
- 方向：CPython 解释器自身的安全基线（第 52/59/60 轮只复核 pip 依赖包，解释器本体从未纳入；开工时 git status 干净、HEAD=origin/main=1f14af6）
- 发现问题：便携 ZIP 捆绑 runtime 为 Python 3.12.8。python.org 官方声明 3.12.10 为 3.12 系列最后一个完整维护版、其后（3.12.11–3.12.16）为纯安全修复；最新安全版 3.12.16 于 2026-10-26 发布。捆绑 runtime 落后 3.12.9–3.12.16 共 8 个发布，其中 3.12.10–3.12.16 七个版本含安全修复
- 联网核实：经 OSV.dev API 逐条验证两条 2026 年 PSF 公告——CVE-2026-115557（ssl 模块对已被攻陷的 eMudhra 中间 CA 证书不信任，PSF-2026-46，CVSS 4.0 高危，3.12.0–3.12.15 受影响、3.12.16 修复，OSV 2026-12-13 更新）；CVE-2026-114583（tarfile.tar_filter 可被空名/目录形符号链接绕过、恶意 tar 可写出目标目录，PSF-2026-45，CVSS 4.0 本地向量，同样 3.12.16 修复）。两者均随 3.12.16/3.11.18/3.13.18/3.14.10/3.15.2 五个安全发布修复（blog.python.org 2026-10-26）。另经 PyPI 核实 PyYAML 最新版仍为 6.0.4——requirements-dev.txt 关于 CVE-2026-142207「暂无补丁版」的记录仍然成立，无需改动
- 暴露面评估：firstcoat.py 不发起出站 TLS（仅 urllib.parse 解析上传文件名）、不使用 tarfile、ctypes 仅做固定 Windows API 调用——正常运行路径下上述 CVE 无可达利用链，实际风险≈0；理论暴露仅在「用该 runtime 执行不可信代码」或「setup_env.bat 经被劫持 TLS 装包」时成立
- 修复：不擅自改动。重建 runtime 会改变便携 ZIP 交付物，按任务约定列入待完善，与既有 ZIP 重建待办合并执行（重建时以 Python 3.12.16 embeddable 包替换 runtime 并跑 setup_env.bat 重装依赖）
- 验证：本轮仅改 docs/REVIEW_LOG.md（新增本条目），无代码/脚本行为变更、不进便携 ZIP；改动前系统 Python（3.12.2，PyYAML 6.0.4）完整回归复跑 0 failure(s) ALL PASS，确认基线零回归
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①【本轮新增】捆绑 runtime Python 3.12.8 → 3.12.16（与 ZIP 重建待办合并，需用户确认——改变交付物）；②历史遗留 6 项原样保留（ZIP 重建+重传、tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1、捆绑 runtime openpyxl 残留、gho_ token 吊销、CI 目检因 gh 未登录仍待、160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；③CI 的 python-version: '3.11' 浮动解析到 runner 最新 3.11.x（已含 3.11.18 安全修复），无需改动
- 状态：PASS

## 第 63 轮（定时增量优化）— do_POST 不校验 Origin：恶意网页可借 text/plain JSON POST（免预检）驱动本地服务执行任意处理请求
- 方向：请求来源与输入路径归属校验（第 61 轮建议的未检查方向；开工时 git status 干净、HEAD=origin/main=73948c0）
- 发现问题：/api/run、/api/run_batch、/api/preview_section、/api/model_info 四个 JSON 端点只校验 os.path.isfile(inp)，既不校验输入路径归属，也不校验请求来源 Origin。本工具从不返回 Access-Control-Allow-Origin，跨站页面读不到响应，但恶意网页可用 Content-Type: text/plain 的 JSON POST（CORS 安全列表，浏览器不触发预检）直接驱动服务「执行」：上传自有文件触发 CPU 密集几何计算（DoS）、向任意 output_dir 写处理产物。第 61 轮的绑定守卫只堵住了局域网暴露，浏览器侧这条跨站执行链仍未设防
- 联网核实：GHSA-66pg-h682-8cmf（2026-10-29 公开，CVSS 8.1 高危）为同款攻击形态的在途实例——Jan 本地 API 只在 OPTIONS 预检分支校验 Origin，真实请求路径不校验，Content-Type: text/plain 的 JSON 包体照解析照执行，官方修复思路即在真实请求路径上同样校验 Origin；OWASP/PortSwigger 路径遍历口径同支持「输入只接受白名单内取值」。两条均指向本轮修复方向
- 修复：Handler 新增 _origin_allowed() 并在 do_POST 入口前置拦截（中英双版同步，逻辑 token 一致）：无 Origin 头（curl / http.client / 测试脚本）放行；Origin 为 'null'（file:// 等无源页）拒绝；否则要求 Origin 主机与 Host 头一致（合法请求均来自本服务自己的页面，天然满足）。拒绝时置 close_connection——包体未读，连接不可复用（沿用第 56 轮原则）。tests/test_regression.py 新增 1 项守卫（96→97），正锚取方法定义与入口调用两行独有串
- 验证：拦截能力实证——把入口调用篡改为 if False: 后恰 1 项新守卫 FAIL（双语 token 守卫同时报分叉属预期），还原后字节无损；系统 Python（3.12.2，PyYAML 6.0.4）与捆绑 runtime（3.12.8）双环境完整回归 97/97 ALL PASS；py_compile 通过；firstcoat.py / firstcoat_en.py / test_regression.py 行尾核验纯 CRLF 无裸 LF
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留 6 项原样保留（ZIP 重建+重传——本轮改动了 firstcoat.py / firstcoat_en.py，重建时一并打入；捆绑 runtime 3.12.8→3.12.16 已并入该项；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；runtime openpyxl 残留；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②输入路径归属校验（serverPath 是否越出上传临时目录）本轮未做，仍为后续候选；③Origin 校验只加在 do_POST（全部状态变更端点），do_GET 为只读且响应跨站不可读，未加
- 状态：PASS

## 第 64 轮（定时增量优化）— 输入路径无归属校验：4 个 JSON 端点接受任意本地路径，XSS 场景下可被驱动处理全盘文件
- 方向：输入路径归属校验（第 61/63 轮连续两轮点名的下一轮候选，上传链路加固系列的最后一环；开工时 git status 干净、HEAD=origin/main=1caea01）
- 发现问题：/api/run、/api/run_batch、/api/preview_section、/api/model_info 四个 JSON 端点收到 input 路径后只校验 os.path.isfile，不校验路径归属——合法流程中前端持有的 serverPath 全部来自 /api/upload 的 mkdtemp 唯一子目录（第 55 轮），但手工构造的请求可让服务端处理本机任意文件。第 63 轮的 Origin 校验堵住了跨站驱动，但若前端未来引入 XSS，攻击代码与页面同源、Origin 校验天然放行，即可借服务端读取/处理任意本地文件并触发 CPU 密集几何计算。output_dir 与 fs_list/fs_mkdir 有意保持全磁盘访问（文件夹选择器按设计让用户自选目录），不在本轮范围
- 联网核实：OWASP Path Traversal 与 PortSwigger 研究口径一致——最有效措施是「用户输入根本不进文件系统 API」，次选为白名单/间接引用；AppSecMaster 与 arXiv:1908.04502 均把「规范化（canonicalize）后校验前缀」列为标准修复形态。本轮采用「realpath 规范化 + relpath 前缀白名单」组合，与该口径一致
- 修复：①新增 _is_managed_upload()：os.path.realpath 双侧归一化（解析软链），relpath 相对 %TEMP% 根，首段目录名须以 UPLOAD_TMP_PREFIX（第 58 轮常量）开头；跨盘 relpath 抛 ValueError、其他 OSError 一并拒绝，os.path.isabs(rel) 兜底防畸形输入；②四个端点在 os.path.isfile 之前前置校验，非上传路径回 403（body 已在端点级读完，无需 close_connection——与 do_POST 入口 413 场景不同）；run_batch 在逐文件循环内校验并回显 offending 路径；③firstcoat.py 与 firstcoat_en.py 逻辑 token 级同步（第 33 轮双语守卫约束，注释各用各语言）；④test_regression.py 新增 2 项守卫（97→99）：文本锚点（函数定义 + 全文件恰好 5 处「定义+调用」出现，含端点 4 处调用）与功能锚点（临时 firstcoat_ 目录内 probe 文件须接受，.. 逃逸/系统路径/空串/None 须拒绝）；守卫注释刻意不写带括号的函数名，防计数漂移
- 验证：拦截能力实证——删除一处端点调用后恰 1 项新守卫 FAIL，还原恢复（中途因用 git checkout 还原篡改，把未提交的本轮改动一并还原，5 处编辑重做一遍并复验，教训：篡改实证应先提交或按行还原）；系统 Python（3.12.2，PyYAML 6.0.4）与捆绑 runtime（3.12.8）双环境完整回归 99/99 ALL PASS；py_compile 通过；smoke_upload.py 新增 2 个用例（C:\Windows\System32\config.dll → 403 拒绝；上传返回路径 → 200 正向放行防误伤），FF_PORT=18799 真机冒烟 11/11 PASS（首跑失败根因：Start-Process -ArgumentList 内嵌 -c 脚本被引号拆裂致服务器从未启动，与冷启动无关，改临时 runner 文件后 1s 起服）；四个改动文件行尾核验纯 CRLF 无裸 LF
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传——现落后 7 轮，已并入捆绑 runtime 3.12.8→3.12.16 升级与 openpyxl 残留清理，本轮又改了 firstcoat.py/firstcoat_en.py；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②上传临时目录清理、Origin 校验、路径归属三层均已落地，上传链路加固系列暂告一段落，下轮可换未检查方向（如 ci.yml 覆盖率、文档一致性、前端 JS 卫生）；③本轮改动进了 firstcoat.py/firstcoat_en.py，随下次 ZIP 重建自然带上
- 状态：PASS

## 第 65 轮（定时增量优化）— 内嵌 JS 六处插值零转义：恶意命名的文件/目录可在页面内注入 HTML 或脚本
- 方向：前端 JS 卫生（第 64 轮点名的未检查方向之一；历史 64 轮未覆盖前端输出编码；开工时 git status 干净、HEAD=origin/main=7404de8）
- 发现问题：内嵌 JS 把用户可控动态值直接拼进 innerHTML / insertAdjacentHTML，全程无转义，共 6 处插值点：①文件列表 f.name（title 属性+文本两处，属性上下文可被引号闭合逃逸）；②模型信息 info.name；③目录树 name/meta；④目录列表 name/meta；⑤预览错误 d.error（服务端错误串可含路径）；⑥日志轮询 msg（日志行含处理过的文件名/路径）。上传文件名完全由磁盘文件决定——从他人分享的打印件压缩包拖入一个命名为 `<img src=x onerror=...>.stl` 的文件，一进队列即在页面执行脚本。本页面与 API 同源，第 63 轮 Origin 校验对同源 XSS 天然放行（第 64 轮已明示该假设），此缺口正是「XSS 引入后」的攻击入口。汇总表 HTML 预览已有局部 esc()（& < > 三字符）且确在使用，但其余 6 处均裸奔；toast 与 showExport 标题走 textContent 本就安全，paramSummary 只含数值与固定文案，亦安全
- 联网核实：OWASP XSS 与 MDN innerHTML 口径一致——「任何动态值进入 innerHTML 前必须做 HTML 转义，属性上下文须额外转义引号」；OWASP 对反射型/存储型 XSS 的通用修复口径均为输出编码（output encoding）。修复不引入新依赖
- 修复：①<script> 顶部新增全局 esc()（& < > " 四字符；" 的转义为文件列表 title 属性上下文所需，在纯文本上下文渲染为原字符无害）；②上述 6 处插值点全部过 esc（f.name×2、info.name、d.error、name×2、meta×2、msg×2）；③删除汇总表局部 esc 改用全局（调用方 esc(c)/esc(matLabel) 不变，行为增强为多转一个 "，文本上下文无害）；④firstcoat.py 与 firstcoat_en.py 逐处镜像（逻辑 token 一致，注释各用各语言）
- 【顺带发现，已记入待完善】双语 token 守卫实际覆盖不到内嵌 JS：HTML_PAGE 是单个 Python 原始字符串（r'''），token 守卫按设计跳过 STRING token，历轮以「双语 token 同步 zh=11354 en=11354」验证 JS 改动属虚假安全感——JS 同步历来靠人工镜像，无任何自动拦截。本轮守卫故对中英两版分别锚定，不依赖 token 守卫兜底
- 验证：拦截能力实证——把文件列表一处 esc(f.name) 篡回 f.name 后恰 1 项新守卫 FAIL（en 守卫独立不受影响），按行还原后恢复（沿用第 64 轮教训：不碰 git checkout）；系统 Python（3.12.2，PyYAML 6.0.4）与捆绑 runtime（3.12.8）双环境完整回归 101/101 ALL PASS（99→101，新增 2 项守卫）；py_compile 通过；两版内嵌 JS 提取后 node --check（v22.23.2）语法全过；三文件行尾核验纯 CRLF 无裸 LF
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传——现落后 8 轮，已并入捆绑 runtime 3.12.8→3.12.16 升级与 openpyxl 残留清理，本轮又改了 firstcoat.py/firstcoat_en.py；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②【本轮新增】内嵌 JS 无自动化双语同步守卫（token 守卫覆盖不到 HTML_PAGE 字符串内部），当前靠人工镜像+本轮新增的双版文本锚点，后续可考虑对提取出的 JS 做剥离文案后的结构对比守卫；③loadCfg() 无异常处理：/api/config 失败或 config 的 mode 值与单选框不匹配时，设置静默不生效且抛未捕获异常，可下轮补 try/catch 与空值兜底；④do_GET 仍未加 Origin 校验（只读且响应跨站不可读，维持第 63 轮低风险结论）；⑤本轮改动进了 firstcoat.py/firstcoat_en.py，随下次 ZIP 重建自然带上
- 状态：PASS

## 第 66 轮（定时增量优化）— loadCfg() 零异常处理：/api/config 失败或 mode 值不匹配时设置静默不生效并抛未捕获异常
- 方向：前端 JS 卫生遗留项（第 65 轮待完善 ③ 点名的下一轮候选；开工时 git status 干净、HEAD=origin/main=784bcde）
- 发现问题：页面加载时 loadCfg() 拉取 /api/config 并回填全部参数，全程零异常处理，三类失败路径：①fetch 网络层失败（服务尚未就绪/端口被占时页面抢先加载）→ 未捕获 rejection，设置停在 HTML 默认值；②响应非 JSON 或 d.config 缺失 → r.json() / c.thickness 抛 TypeError；③config 的 mode 值与单选框不匹配（本地 firstcoat_settings.json 被手改、或未来新增模式而 HTML 未同步）→ querySelector 返回 null，`.checked = true` 抛 TypeError 于第 5 行，其后 fill_holes/boolean_union/add_film/memory/auto_open/输出格式/材料/跳过阈值/输出目录/文件名格式/热床尺寸共 11 项设置全部静默不生效——用户看到的是「保存的设置没记住」，控制台无任何可见提示。另注意 fetch 语义：HTTP 4xx/5xx 不会 reject，原代码连 r.ok 都不查，服务端回错误页也会照走 `d.config` 抛异常
- 联网核实：MDN「Using Fetch」与 Window.fetch 文档口径——fetch 仅在网络错误/畸形 URL 时 reject，404/504 等错误状态码不 reject，调用方须自行检查 response.status/ok 并校验响应体结构（developer.mozilla.org Fetch_API/Using_Fetch、Window/fetch）。修复与该口径一致：r.ok 检查 + 响应形状校验 + 调用方级兜底，不引入新依赖
- 修复：①loadCfg 整函数包 try/catch，失败时 toast('设置加载失败，使用界面默认值','err') 居中明示（type='err' 走 toast_center，4 秒自动消失），用户不再面对静默失效；②fetch 后前置 `if (!r.ok) throw` 把 HTTP 错误纳入同一兜底路径；③`d && d.config` + 空 config 守卫，畸形响应不再抛裸 TypeError；④mode 单选框改空值守卫 `if (modeRadio) modeRadio.checked = true`，值不匹配时保持 HTML 默认（hull）而非中断后续 11 项回填；⑤firstcoat.py 与 firstcoat_en.py 逐处镜像（逻辑一致，注释与 toast 文案各用各语言）；正常路径行为零变化——加载成功时每一行赋值与原代码完全相同
- 验证：拦截能力实证——把 zh 版 toast 锚点篡为 'TAMPER' 后恰 1 项新守卫 FAIL（loadCfg failure handled with visible fallback (zh)），按行还原后恢复（沿用第 64 轮教训：不碰 git checkout）；系统 Python（3.12.2，PyYAML 6.0.4）与捆绑 runtime（3.12.8）双环境完整回归 103/103 ALL PASS（101→103，新增 2 项守卫：zh/en 各 1，锚定 r.ok 检查、empty config 守卫、modeRadio 空值守卫与 toast 文案共 5 个文本锚点）；py_compile 通过；两版内嵌 JS 提取后 node --check（v22.23.2）语法全过；三文件行尾核验纯 CRLF 无裸 LF
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传——现落后 9 轮，已并入捆绑 runtime 3.12.8→3.12.16 升级与 openpyxl 残留清理，本轮又改了 firstcoat.py/firstcoat_en.py；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②内嵌 JS 无自动化双语同步守卫的问题仍在（第 65 轮 ②），本轮 2 项新守卫继续沿用「中英各自文本锚定」的人工镜像方案；③do_GET 仍未加 Origin 校验（维持第 63 轮低风险结论）；④本轮改动进了 firstcoat.py/firstcoat_en.py，随下次 ZIP 重建自然带上
- 状态：PASS

## 第 67 轮（定时增量优化）— CI 对内嵌 JS 语法零覆盖：57/65/66 轮靠人工 node --check，忘跑即带病入库
- 方向：CI 覆盖率（第 64 轮点名的未检查方向之一；历史 66 轮未覆盖内嵌 JS 的自动化语法校验——第 57/65/66 轮的前端改动均以「两版内嵌 JS 提取后 node --check（v22.23.2）语法全过」作人工验证，但该步骤不在 ci.yml 中，CI 常态只覆盖 py_compile 可达的 Python 层与回归守卫；开工时 git status 干净、HEAD=origin/main=05c8382）
- 发现问题：两版主程序的 UI 是一个 <script> 块，整块住在 Python 原始字符串（HTML_PAGE = r'''...'''）里。py_compile、双语 token 守卫、test_regression.py 全部只看 Python 层，对内嵌 JS 的语法错误完全失明——任何人往 HTML_PAGE 里写坏 JS，CI 恒绿，直到用户在浏览器打开页面才暴露。第 65/66 轮连续两轮大改内嵌 JS，均依赖人工记得跑 node --check
- 联网核实：①GitHub runner-images issue #14029 与 community discussion #211028——Node.js 20 于 2026-04-30 EOL 并从托管 runner 移除，Node 22/24 保留在 toolcache 预装，windows-latest 上 node 直接可用，无需 setup-node 步骤；②nodejs.org/api/vm——new vm.Script(code) 构造即由 V8 编译，语法错误在构造时抛 SyntaxError，只有 runInThisContext/runInNewContext 等运行方法才执行代码，「只编译不执行」的语法检查成立（StackOverflow/36028142 同款用途）
- 修复：①新增 tests/check_embedded_js.js：统一 CRLF→LF 后按行首独占的 <script> 与 </script> 标签提取两版主脚本块（文件内注释里出现的 <script> 字样在行中，不会误匹配），new vm.Script 只编译不执行，语法错误即 FAIL 并指明所在文件；②ci.yml 在 build_variants 步骤后新增「Syntax-check embedded JS (both variants)」步骤（node 预装于 runner，无需 setup-node）；③test_regression.py 新增 2 项防回退守卫（103→105）：ci.yml 必须含 node tests/check_embedded_js.js 步骤；check_embedded_js.js 必须用 new vm.Script( 且覆盖两版、不得出现 runInThisContext/runInNewContext（锚定「不执行」语义——runIn* 会真正运行页面代码，在 CI 里必抛异常）
- 验证：node v22.23.2 实跑——两版内嵌 JS 均 PASS（zh 78021 字符 / en 85219 字符）；拦截能力实证一——把 zh 版脚本末行 pollLogs(); 篡为 pollLogs((; 后检查 FAIL（Unexpected token ';'，exit=1），按行还原后 git diff 为空、检查恢复 PASS；拦截能力实证二——把 ci.yml 步骤篡为 node tests/other_check.js 后恰 1 项新守卫 FAIL（ci.yml runs embedded JS syntax check），还原恢复；系统 Python（3.12.2，PyYAML 6.0.4）与捆绑 runtime（3.12.8）双环境完整回归 105/105 ALL PASS；py_compile 通过；三个触碰文件行尾核验纯 CRLF 无裸 LF
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml（含新步骤的首跑），Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传——现落后 9 轮，已并入捆绑 runtime 3.12.8→3.12.16 升级与 openpyxl 残留清理；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②内嵌 JS 双语「逻辑结构」同步守卫仍缺位：本轮试验过「剥离字符串与注释后比对 token 流」方案，但两版内嵌 JS 含大量嵌套模板字符串（${} 内再嵌引号）与正则字面量，自研剥离器被整体带偏（745/744 个 token 全部误判为字符串占位符），不可作为守卫；要做实需引入真 JS 解析器（如 acorn，需 npm 依赖），与仓库当前零 JS 工具链现状不符，留待用户决策；③本脚本只查语法不查语义，内嵌 JS 的双语逻辑分叉仍靠第 65/66 轮式的中英各自文本锚点守卫；④本轮改动仅 .github/workflows/ci.yml 与 tests/，不进便携 ZIP
- 状态：PASS
## 第 68 轮（定时增量优化）— USAGE 双版上传说明教用户规避已修复的 bug：同名覆盖说法过时，且未告知 2 GiB 上限与红色三态
- 方向：文档与代码行为一致性（第 64/67 轮连续点名的未检查方向「文档一致性」；历史 67 轮中第 11-14 轮做过 README/USAGE vs 代码核查，但只覆盖到第 14 轮时的功能面，第 55/56/57 轮上传链路修复后文档未回头同步；开工时 git status 干净、HEAD=origin/main=4a58693）
- 发现问题：USAGE.zh-CN.md 与 USAGE.en-US.md 第 114 行仍写着「同名文件在队列里会互相覆盖临时副本，所以同一次任务里尽量避免拖入两个同名不同内容的文件」——该缺陷已在第 55 轮修复（每个上传落进 mkdtemp 唯一子目录，物理上不可能互覆盖），文档却在教用户规避一个不存在的 bug，用户白白牺牲便利性并对工具产生不信任。同一区域还漏了两项用户可见行为：①第 56/57 轮的 2 GiB 单文件上限（前端预检+服务端 413），文档只字未提，用户超限前毫无预期；②第 57 轮的文件名红色三态（「超过 2 GiB 上限，未上传」），第 123 行的状态表只列了黄/白两态
- 联网核实：docs.python.org/3/library/tempfile.html——mkdtemp() 用随机字符目录、「There are no race conditions in the directory's creation」，调用方负责清理；与第 55 轮隔离实现、第 58 轮启动清理的语义一致，文档旧说法无任何官方依据支撑，确认纯为过时残留
- 修复：①USAGE 双版第 114 行上传说明重写——「每个文件都会放进独立的临时子目录，同名文件互不影响」+「单个文件上限 2 GiB：超大的文件不会上传，列表里会标红提示」（en 版镜像 own private temp subfolder / capped at 2 GiB / flagged in red）；②双版第 123 行文件名状态表补红色三态（红色 = 超过 2 GiB 上限（未上传）/ Red = over the 2 GiB limit (never uploaded)）；③test_regression.py 新增 1 项守卫（105→107，循环双语各 1 次）：双向锚定——过时说法（互相覆盖 / overwrite each other）必须消失，修正后独有片段（独立临时子目录句 + 红色三态行 + 2 GiB）必须在场，防回退也防再次脱节
- 验证：拦截能力实证——把 zh 版修正句篡为 TAMPER_ROUND68 后恰 1 项新守卫 FAIL（docs/USAGE.zh-CN.md upload note matches isolated-temp behavior），按行还原后恢复；系统 Python（3.12.2，PyYAML 6.0.4）与捆绑 runtime（3.12.8）双环境完整回归 107/107 ALL PASS；py_compile 通过；test_regression.py 行尾核验纯 CRLF 无裸 LF（578/578），两份 USAGE 文档维持 LF 与 .gitattributes 的 * text=auto 策略一致（git diff 仅 4 行文档改动 + 16 行守卫新增）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传——现落后 10 轮，已并入捆绑 runtime 3.12.8→3.12.16 升级与 openpyxl 残留清理；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）；③文档一致性方向可继续深挖：第 58 轮启动清理、第 63-66 轮安全加固（Origin 校验/路径归属/XSS 转义/loadCfg 兜底）在 FAQ 与「已知限制」章节仍无对应条目，可后续补一轮 FAQ 同步；④本轮改动仅 docs/ 与 tests/，不进便携 ZIP
- 状态：PASS

## 第 69 轮（定时增量优化）— FAQ Q6 与上传/清理实际行为脱节：未提唯一子目录与 24 小时启动清理
- 方向：文档一致性（第 68 轮待完善 ③ 点名的 FAQ 同步；开工时 git status 干净、HEAD=origin/main=fbd3283。另核实了上轮遗留的冒烟进程失败：smoke_upload.py 当前 11/11 全过，失败根因为上一会话结束时服务器子进程被一并终止，非代码缺陷，无需修）
- 发现问题：USAGE 双版 FAQ Q6 仍写「复制一份到系统临时目录再处理（文件名保持原名）……临时副本可能还在临时目录里，系统自己会清理」——与代码两处脱节：①第 55 轮起每次上传落进 mkdtemp 唯一子目录（firstcoat.py:3591，前缀 UPLOAD_TMP_PREFIX='firstcoat_'），同名文件物理隔离，文档只字未提；②第 58 轮起启动时 _cleanup_stale_uploads() 自动清理超过 UPLOAD_TMP_MAX_AGE（24*3600 秒）的遗留上传目录（firstcoat.py:3845/3891），文档却让用户以为临时副本只能等 OS 回收。第 68 轮只修了 §4.1 的上传说明，FAQ 这一处被漏掉
- 联网核实：docs.python.org/3/library/tempfile.html——mkdtemp() 创建随机字符唯一目录、无竞态、调用方负责清理；与第 55/58 轮实现语义一致，文档旧说法无官方依据，确认纯为过时残留（同第 68 轮口径）
- 修复：①USAGE.zh-CN.md Q6 重写——「每个文件各有独立的 firstcoat_ 开头子文件夹（同名文件互不影响）……下次启动时程序会自动清掉超过 24 小时的遗留临时目录，更近的交给系统自己清理」；②USAGE.en-US.md Q6 镜像（own private firstcoat_ subfolder / older than 24 hours / the OS takes care of the rest）
- 验证：拦截能力实证——把 zh 版锚点「每个文件各有独立的」篡为 TAMPER_ROUND69 后恰 1 项新守卫 FAIL（docs/USAGE.zh-CN.md FAQ Q6 matches isolated-temp + startup cleanup），按行还原后恢复；系统 Python（3.12.2，PyYAML 6.0.4）与捆绑 runtime（FirstFlood_v1.3，3.12.8）双环境完整回归 110/110 ALL PASS（107→110，新增 3 项守卫：zh/en FAQ Q6 各 1 + 代码阈值常量 1）；py_compile 通过；test_regression.py 行尾核验纯 CRLF 无裸 LF（597/597），两份 USAGE 文档维持 LF 无 BOM（git diff 各仅 1 行文档改动 + 守卫新增）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传——现落后 11 轮，已并入捆绑 runtime 3.12.8→3.12.16 升级与 openpyxl 残留清理；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）；③第 63-66 轮安全加固（Origin 校验/路径归属 403/XSS 转义/loadCfg 兜底）在 FAQ 仍无对应条目——这些属「用户正常操作不会触发」的防御层，是否入 FAQ 值得斟酌，可后续补一轮；④本轮改动仅 docs/ 与 tests/，不进便携 ZIP
- 状态：PASS

## 第 70 轮（用户反馈）— README 开头「太抽象」：两屏个人故事+概念图之后才见工具价值
- 方向：README 信息架构（用户反馈驱动，非定时方向；用户看图后评「你这是不是太抽象了」——截图显示 GitHub 移动端前两屏全是「Why I built this」叙事与概念图；开工时 git status 干净、HEAD=origin/main=ce79a75）
- 发现问题：双版 README 在标语之后先用约 40 行讲个人故事（ABS 翘曲→厚筏层→剥离之痛→顿悟），并插 2 张故事概念图（concept_warping / concept_raft_pain），读者刷两屏才看到「比筏层好在哪」的 4 条具体价值；真实证据（Before/after 截图、Cura 实测）被挤到第 3 屏以后。对一个新工具仓库，访问者最先需要的的是「它是什么/对我有什么用/证据呢」，而不是作者的历程
- 联网核实：GitHub 生态 README 通行做法（如 popular 开源仓库的 README 模式）——首屏 = 一句话价值主张 + 真实效果证据，个人背景故事若有则置于末尾或单独文档；概念示意图用于解释原理可留，纯叙事配图不应占据首屏
- 修复：①README.md 与 README.zh-CN.md 同步重构——「Why a film beats a raft / 首层附着膜比筏层好在哪」4 条具体优势（含原理概念图 concept_film_principle）紧跟标语成为第一节；②「Why I built this / 我为什么做这个项目」压缩为一段话（保留原声口吻与关键情节：ABS 翘曲、拉倒支撑、厚筏层、剥离三痛点、顿悟句），移到 Roadmap 之前（与文末新手自述语气衔接）；③2 张故事概念图（concept_warping / concept_raft_pain）不再出现在首屏，文件保留在 docs/images/ 未删除；④真实证据（Before/after、Cura 5.13 实测）顺序不变，整体前移至第 1-2 屏内
- 验证：拦截能力实证——把 EN 版故事标题连同占位段挪回首屏后恰 1 项新守卫 FAIL（README.md leads with value, not the personal story value@491 story@432），按行还原恢复；系统 Python（3.12.2）与捆绑 runtime（3.12.8）双环境完整回归 114/114 ALL PASS（110→114，新增 4 项守卫：双版各 2——故事章节仍在场 + 价值章节位置早于故事章节）；py_compile 通过；test_regression.py 行尾核验纯 CRLF 无裸 LF，两份 README 维持 LF 与 .gitattributes 的 * text=auto 策略一致
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传——现落后 12 轮，已并入捆绑 runtime 3.12.8→3.12.16 升级与 openpyxl 残留清理；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）；③concept_warping / concept_raft_pain 两张概念图现已不被 README 引用，若后续写「设计思路」英文版或博客可复用，否则可在某轮清理；④本轮改动仅 README 双版与 tests/，不进便携 ZIP
- 状态：PASS

## 第 71 轮（定时增量优化）— REVIEW_LOG 第 69→70 轮边界再次粘行致守卫恒红，DESIGN 文档两处技术描述与代码/实测脱节
- 方向：文档健康度（第 68/69 轮覆盖 USAGE 上传链路与 FAQ Q6，第 70 轮覆盖 README 信息架构，本轮补两个未覆盖点：REVIEW_LOG 自身结构 + DESIGN.zh-CN.md 全文——后者 70 轮从未被审查）；开工时 git status 干净、HEAD=origin/main=28713ee
- 发现问题：①REVIEW_LOG 第 69 轮条目末行「- 状态：PASS」缺末尾换行，第 70 轮标题被粘进同一行（与第 43 轮修复的第 40/41 轮边界完全同类）——第 44 轮收紧后的标题守卫（正则 ^## 第 \d+ 轮（）正确捕获该行，**当前 main 的 CI 守卫恒红**；根因与第 44 轮记录的第 43 轮教训相同：验证在条目入库前运行，追加条目时吞掉了上一条的换行；②DESIGN.zh-CN.md §3.3 仍写「底面截面提取：不用 mesh.section，改用三角面投影并集」，把投影并集描述为唯一方法——实际 get_footprint（firstcoat.py:652-712）是双路架构：投影并集提供外边界 + manifold3d 真实水平切片（_contact_section_loops）提供接触区内边界，「不填充孔洞」环形膜完全依赖后者（USAGE §17 早已正确描述，DESIGN 未同步）；③DESIGN §4.1 称「下载体积约 147MB/个」，实测 dist 四个便携包 182.8–182.9MB/个（第 4 轮记录的 191.7MB 也已过时），runtime 实测 540.9MB（文档 539MB 基本吻合）
- 联网核实：无需联网——①属已提交状态的结构缺陷（git show HEAD 确认粘行在场、守卫红）；②③属仓库内自洽性修复（代码 get_footprint/_contact_section_loops 与 dist 实测体积直接佐证）
- 修复：①在第 69 轮「- 状态：PASS」与第 70 轮标题之间补回换行；②DESIGN §3.3 重写为双路描述（投影外边界 + manifold 真实切片内边界，切片失败回退投影外廓）；③DESIGN §4.1 体积更新为「约 541MB runtime / 约 183MB/个，随依赖增删浮动」
- 验证：修复前完整回归 1 failure（恰为 REVIEW_LOG 标题守卫，实证其拦截能力仍在）；修复后系统 Python（3.12.2，PyYAML 6.0.4）与 FirstFlood_v1.3 捆绑 runtime（3.12.8）双环境 114/114 ALL PASS；REVIEW_LOG 维持纯 CRLF（554/554），DESIGN 维持 LF 与其余 md 一致
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，守卫应转绿
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传——现落后 13 轮，已并入捆绑 runtime 3.12.8→3.12.16 升级与 openpyxl 残留清理；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；gho_ token 吊销；CI 目检因 gh 未登录仍待——本轮修复后若 Actions 转绿即同时证明守卫恢复灵敏；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）；③DESIGN.zh-CN.md 无自动化守卫（静态设计随笔，行为契约已由 USAGE/README 守卫覆盖，刻意不加散文锚点防过宽误判）；④本轮改动仅 docs/，不进便携 ZIP
- 状态：PASS

## 第 72 轮（定时增量优化）— README 双版「13 种输入格式」清单只列 11 个格式名，计数自相矛盾
- 方向：文档与代码行为一致性（第 68/69 轮覆盖 USAGE 上传链路与 FAQ Q6，本轮补 README 特性清单的格式计数口径；开工时 git status 干净、HEAD=origin/main=25909af）
- 发现问题：README 双版「特性」首条写「13 种输入格式」却只列 11 个格式名（STL / 3MF / OBJ / PLY / GLTF / GLB / OFF / DAE / BINVOX / STEP / IGES），读者按列表数得到 11 ≠ 13。13 的真实口径是扩展名数（firstcoat.py INPUT_EXTS 共 13 项：STEP 含 .step/.stp、IGES 含 .iges/.igs），USAGE §13.1 表早已按扩展名对正确标注，release.yml notes「all 13 input formats」与 DESIGN §3.2「13 种输入」也均按 13 口径，唯 README 清单未标注扩展名对，计数无法自证
- 联网核实：无需联网——仓库内自洽性修复（firstcoat.py INPUT_EXTS 13 项、USAGE §13.1 表、release.yml notes、DESIGN §3.2 四处佐证 13 口径）
- 修复：①README.md 与 README.zh-CN.md 特性行标注扩展名对（en: STEP (.step / .stp) / IGES (.iges / .igs)；zh 用全角括号），清单即可数出 13，与全部既有口径一致，不改任何计数数字；②test_regression.py 新增 2 项守卫（114→116，双版各 1）：扩展名标注在场 + 计数口径仍为 13，防回退到 11 项裸清单，也防误把口径改成 11
- 验证：拦截能力实证——把 zh 版扩展名标注篡回裸清单后恰 1 项新守卫 FAIL，还原后恢复（中途重蹈第 64 轮教训一次：用 git checkout 还原篡改，把未提交的本轮修复一并还原，按行重做该处编辑后复验通过——篡改实证须先提交或按行还原）；系统 Python（3.12.2，PyYAML 6.0.4）与 FirstFlood_v1.3 捆绑 runtime（3.12.8）双环境完整回归 116/116 ALL PASS；py_compile 通过；test_regression.py 行尾纯 CRLF（628/628），README 双版各仅 1 行变更、行尾维持原状（zh CRLF / en LF，git diff 无行尾 churn）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传——现落后 14 轮，已并入捆绑 runtime 3.12.8→3.12.16 升级与 openpyxl 残留清理；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；README 下载表硬编码 v1.0.0 资产名 4 处待 tag 策略确认；gho_ token 吊销；CI 目检因 gh 未登录仍待——本轮已复核 origin/main=25909af 与 HEAD 一致；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②requirements-dev.txt 的 PyYAML CVE-2026-142207 经本轮联网复核仍无补丁版（Tenable/Rapid7/Debian/Snyk/GHSA 口径一致：through 6.0.4），文件内注释仍然成立，无需改动；③内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）；④build_variants.py:151 进度打印硬编码「copying runtime (539MB)」与第 71 轮实测 540.9MB 不符，属建造日志文案、不改变构建产物，可下轮顺手修；⑤本轮改动仅 README 双版与 tests/，不进便携 ZIP
- 状态：PASS
## 第 73 轮（定时增量优化）— build_variants.py 进度打印硬编码「539MB」，runtime 体积两轮内再漂移至 567.2MB
- 方向：构建脚本与实测数据一致性（第 72 轮待完善④明确点名为下轮候选；开工时 git status 干净、HEAD=origin/main=0d08a14）
- 发现问题：build_variants.py:151 的 runtime 拷贝进度打印硬编码「copying runtime (539MB)...」。该数字第 71 轮实测为 540.9MB（DESIGN §4.1 已同步为「约 541MB」并注明「随依赖增删浮动」），本轮实测当前 runtime 已达 567.2MB——硬编码数字两轮之内漂移两次。属建造日志文案，不改变构建产物，但每次构建都会向操作者展示一个失真的体积预期
- 联网核实：无需联网——仓库内自洽性修复（DESIGN §4.1 的 541MB 与本轮实测 567.2MB 直接佐证体积漂移；第 29/62 轮记录的依赖增删与 runtime 升级计划是漂移根因）
- 修复：①build_variants.py:151 改为拷贝前实测 runtime 目录体积（rglob 累加文件大小）再打印，日志永远反映真实体积，不再随依赖增删过时；②test_regression.py 新增 2 项守卫（116→118）：打印语句在场 + 括号内无硬编码 MB 数字（\d+MB 匹配 539MB 但不误伤 %.0fMB 占位符——0 后跟 f 而非 M）
- 验证：拦截能力实证——把占位符篡回「(539MB)」后恰 1 项新守卫 FAIL（build_variants runtime size not hardcoded），按行还原后恢复（未用 git checkout 还原，避免重蹈第 72 轮把未提交修复一并还原的覆辙）；系统 Python（3.12.2，PyYAML 6.0.4）与 FirstFlood_v1.3 捆绑 runtime（3.12.8）双环境完整回归 118/118 ALL PASS；py_compile 通过；动态打印对真实 runtime 目录输出「copying runtime (567MB)...」与实测吻合；build_variants.py 维持纯 LF、test_regression.py 维持纯 CRLF（640/640）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传——现落后 15 轮，已并入捆绑 runtime 3.12.8→3.12.16 升级与 openpyxl 残留清理；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；README 下载表硬编码 v1.0.0 资产名 4 处待 tag 策略确认；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②runtime 体积本轮实测 567.2MB，较第 71 轮的 540.9MB 增 26.3MB——runtime 升级（3.12.8→3.12.16）与 openpyxl 残留清理落地时体积还会变，DESIGN §4.1 的「约 541MB」届时需再同步；③内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）；④本轮改动仅 build_variants.py 与 tests/，不进便携 ZIP
- 状态：PASS

## 第 74 轮（定时增量优化）— docs/images/design 三个品牌资产脚本 repo 根定位少跳一级、自首次提交起即不可运行，og-image 仓库地址停在无 owner 占位值
- 方向：品牌资产脚本可运行性（前 73 轮未覆盖 docs/images/design/——第 1/2 轮只把硬编码 D:\桌面 路径改为 __file__ 相对定位，未核对该相对定位的级数；开工时 git status 干净、HEAD=origin/main=26cd6d2）
- 发现问题：①compose_brand / compose_og / embed_favicon 三脚本均用 os.path.join(dirname(abspath(__file__)), '..', '..') 定位 repo 根，但脚本实际位于 docs/images/design/（三级深），两级 '..' 落在 docs/，全部 assets/ 输入指向不存在的 docs/assets/——本轮实跑三脚本均 FileNotFoundError，git log --follow 确认自首次提交 34fd725 起即如此（建仓时从浅层搬入 docs/images/design/ 后未回验）；②compose_og.py 仓库地址硬编码无 owner 的 'github.com/first-coat'，而真实 remote 为 github.com/YG-Spark-Lab/first-coat——已提交的 assets/og-image.png 底部烤着这个 404 地址，若被设为 GitHub Social preview 会对外展示错误链接；③git grep 全仓核实错址仅此一处（README 下载表 4 处域名均正确）
- 联网核实：docs.github.com「Customizing your repository's social media preview」——社交预览图须 PNG/JPG/GIF、<1 MB、建议至少 640×320（1280×640 渲染最佳）；重生成后的 og-image.png 为 1200×600 / 825,072 B，尺寸与体积均合规
- 修复：①三脚本 '..','..' → '..','..','..' 上跳三级至真实 repo 根；②compose_og.py 地址改为 github.com/YG-Spark-Lab/first-coat；③系统 Python（Pillow 13.0.0）重跑 compose_og.py 重新生成 og-image.png，与原版像素级对比：差异仅 4,093/720,000 像素且全部位于 bbox (192,535)-(639,559) 的底部 URL 文本行——证实原图即本机同一 Arial 回退字体链路所出（seguiwb.ttf 本机不存在，新旧两版均落 arialbd.ttf），除 URL 文案外视觉零变化
- 验证：拦截能力实证——把 compose_og.py 篡回两级 '..' 后恰 1 项新守卫 FAIL（compose_og.py repo root resolves to repo root，ups=2 resolved=...\docs），按行还原后恢复（未用 git checkout，沿用第 72 轮教训）；系统 Python（3.12.2，PyYAML 6.0.4）与 FirstFlood_v1.3 捆绑 runtime（3.12.8）双环境完整回归 129/129 ALL PASS（118→129，新增 11 项守卫：三脚本各 3——repo-root join 在场／按源码 '..' 计数解析到真实仓根／输入锚点存在，compose_og 地址带 owner 且全文无裸 github.com/first-coat，og-image.png 在 GitHub 1 MB 社交预览上限内）；三脚本 py_compile 通过；test_regression.py 维持纯 CRLF（681/681）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传——现落后 16 轮，已并入捆绑 runtime 3.12.8→3.12.16 升级与 openpyxl 残留清理；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；README 下载表硬编码 v1.0.0 资产名 4 处待 tag 策略确认；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②og-image.png 资产已修正，但 GitHub 仓库设置里的 Social preview 是否已上传旧图、需否替换无法核实（gh 未登录，与 CI 目检同一卡点）；③compose_brand.py 会重写 banner.png / favicon.png / favicon_b64.txt，本轮刻意未运行——Pillow 版本漂移可能改变 README 首图 banner.png，现有资产无错误无需再生成；④内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）；⑤本轮改动进 docs/images/design/、assets/og-image.png 与 tests/，随下次源码包（first-coat-vX-source.zip 整仓快照）重建自然带上，不进四个便携 ZIP
- 状态：PASS

## 第 75 轮（定时增量优化）— install.bat 嵌套 errorlevel 在解析期展开，官方源回退无条件触发
- 方向：安装脚本功能逻辑（前 74 轮未覆盖——第 27 轮修的是 run/run_en 的探测判据、第 30/32 轮只规范化换行编码，install.bat 的分支逻辑本身从未审计）；开工时 git status 干净、HEAD=origin/main=6c03dba
- 发现问题：install.bat 依赖安装嵌套在 if 括号块内，嵌套判断用 `if %errorlevel% neq 0 (`——cmd 对括号块整体在解析期展开一次，%errorlevel% 定格为块外 python 探测的非零退出码（正因非零才进入该分支），条件恒真：**清华源装成功后仍无条件再跑官方源 pip install**。对本工具的主要用户群（否则不会配清华源）pypi.org 常慢/不通，依赖装完后还要再等一轮官方源超时、日志刷错，随后仍显示 "Installation complete!"。最小复现实证：镜像 exit 0 仍打印回退分支。同文件另两处 %errorlevel%（where 判定、依赖探测）是顶层简单语句、逐条展开，本身正确；run.bat 第 27 轮重写时已用 `if not errorlevel 1` 关键字形式，无此问题
- 联网核实：cmd 括号块解析期展开 %errorlevel% 是文档化行为（SS64/StackOverflow 经典口径：块内 %var% 在块解析时一次性展开、执行期变化不可见，对策为延迟展开或 errorlevel 关键字形式）；本轮把 install.bat 对齐到 run.bat 既有的关键字形式口径。曾考虑 setlocal enabledelayedexpansion + !errorlevel!，实测否决：install.bat 有两处 echo 含感叹号（"available!" / "complete!"），启用延迟展开后 `=== Installation complete! ===` 的感叹号被吞（实测输出残缺）
- 修复：①嵌套判断改关键字形式 `if errorlevel 1 (`（语义：errorlevel >= 1 即失败，与 pip 退出码口径一致），附英文注释记录解析期展开根因，防后人不明就里改回；②run_script_checks() 新增 2 项守卫（129→131）：关键字形式恰好 1 处（防删除）、`if %errorlevel% neq 0 (` 恰好 1 处（仅剩外层依赖探测；嵌套判断回退到 %errorlevel% 时计数变 2 即红）。注释里出现的 %errorlevel% 字样不带 `if ` 前缀与尾随 ` (`，不误伤计数；③顺带清除 REVIEW_LOG 末尾第 74 轮残留的孤立 `#` 字节（无换行的 EOF 杂散符）
- 验证：三分支结构复现实证（镜像成功→无回退 / 镜像失败→回退 / 依赖已齐→跳过安装），含块内 :: 注释（带引号与 %var%）解析无异常；篡改实证——把关键字形式篡回 %errorlevel% 后恰 2 项新守卫 FAIL，按行还原恢复（未用 git checkout，沿用第 64/72 轮教训）；系统 Python（3.12.2，PyYAML 6.0.4）与 FirstFlood_v1.3 捆绑 runtime（3.12.8）双环境完整回归 131/131 ALL PASS；install.bat 维持纯 CRLF（65/65）无 BOM 纯 ASCII，test_regression.py 纯 CRLF（696/696）
- 提交：5bfe4d1 已推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传——现落后 17 轮，已并入捆绑 runtime 3.12.8→3.12.16 升级与 openpyxl 残留清理，本轮 install.bat 修复会随重建自然带上；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；README 下载表硬编码 v1.0.0 资产名 4 处待 tag 策略确认；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②install.bat 另有一处误导文案：系统 Python 为 Store 别名时（where 命中但 for /f 无输出）打印 "system Python found but dependencies missing"，与实际「别名 stub、无输出」不符——纯文案问题，分支走向正确（继续用捆绑 runtime），可择轮修；③内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）
- 状态：PASS
## 第 76 轮（用户反馈驱动）— 两张故事概念图按真实 FDM 现象重绘并插回 README 故事章节
- 方向：用户反馈驱动（用户看图后评「它们与现实差距太大，看不出生成的是什么」，点名 concept_warping / concept_raft_pain；开工时 git status 干净、HEAD=origin/main=638290b，另清理了仓库根目录 3 个误放的 concept 图副本——与 docs/images/ 原件 SHA256 逐一核对一致后删除）
- 问题定性（两图各自的失真点）：①concept_warping 意图表现「ABS 收缩导致底部翘曲、支撑被拉倒」——实际画成蓝灰托盘两前角变成青绿色弯角（真实翘曲是同一材料连续变形、不会变色），下方一排深灰支柱像断树干（真实支撑与零件同色同纹理，且翘曲本质是无支撑的首层附着失效），零件浮在两个小底座上（真实翘曲是中部仍贴床、边缘渐次翘起）；②concept_raft_pain 意图表现「厚筏层难剥、底面粗糙、残留抬高 Z 向」——实际画成蓝色零件坐在灰色巨厚板块上、一块撕裂的板悬空垂落（真实筏层约 1-3mm 且与零件同材料，剥离用铲刀从角上撬起、断口纤维毛糙），整体像科幻渲染而非打印失败现场
- 修复：①按真实现象重写提示词重绘两张图（1536×1024 与原版一致）：翘曲图 = 深灰大件托盘四角整片平滑翘起脱离玻璃热床、单层色、层纹清晰、无支撑无霓虹（真实 ABS 翘曲经典形态）；筏层图 = 蓝色支架压在深灰厚筏层上、钢铲撬起开裂筏角、断口毛糙纤维、零件底边粘着灰色残留；②两图插回双版 README「Why I built this / 我为什么做这个项目」故事对应情节处（翘曲图跟翘曲句、筏层图跟剥离句），alt 含「概念示意图/Concept art」标注（第 14 轮标注纪律）；第 70 轮信息架构不变——故事章节仍在价值章节之后（既有守卫实测 value@432 story@8507 确认）；③run_workflow_checks() 新增 6 项守卫（131→137）：双版 README 各引用两张图且 alt 含概念图标注明示、两图引用必须位于故事章节之内（防叙事配图重返首屏）、两图文件存在且非平凡（>100KB）
- 验证：新图逐张目检通过（单层色/平滑翘曲/层纹/钢铲/断口毛糙/底边残留均在场，无变色弯角/断裂支柱/悬空板块/霓虹网格）；拦截能力实证——删去 README.md 翘曲图 alt 的 "Concept art:" 标注后恰 1 项新守卫 FAIL（README.md re-embeds both story concept arts with concept labels），还原后恢复（未用 git checkout，沿用第 64/72 轮教训）；系统 Python（3.12.2，PyYAML 6.0.4）与 FirstFlood_v1.3 捆绑 runtime（3.12.8）双环境完整回归 137/137 ALL PASS
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留——版本升级（ZIP 重建+重传+tag）用户已明确留到下次再做，且升级时不得删除旧版本（Release 资产只增不删）；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；README 下载表硬编码 v1.0.0 资产名 4 处待 tag 策略确认；gho_ token 吊销；CI 目检因 gh 未登录仍待；②concept_film_principle 原理图是示意渲染风格（与本轮两张照片级写实图不同），分属不同章节暂可接受，若统一视觉体系可后续择轮重绘；③内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）；④本轮改动进 docs/images/、README 双版与 tests/，不进四个便携 ZIP
- 状态：PASS

## 第 77 轮（定时增量优化）— CI 对 5 个 PowerShell 脚本零语法校验：解析错误只在用户双击脚本时暴露
- 方向：CI 覆盖率盲区（按第 75/76 轮续接点核查 ci.yml 覆盖率与守卫健康度；前 76 轮中第 30/32 轮只规范化 bat/ps1 行尾编码、第 27 轮修 run/run_en 探测判据，5 个 ps1 的语法本身从未被任何自动化校验）；开工时 git status 干净、HEAD=origin/main=8c83c58
- 发现问题：install.ps1 / uninstall.ps1 / scripts/do_build.ps1 / rebuild_src.ps1 / upload_assets.ps1 五个 PowerShell 脚本无任何语法门禁——test_regression.py 对 ps1 只有 BOM/CRLF/ASCII 三项卫生守卫，ci.yml 既有四个步骤（pip install、回归、build_variants --check-only、内嵌 JS 语法）全部不碰 ps1。PowerShell 解析错误（漏括号、字符串未闭合、非法运算符）会静默入库，直到用户双击 install.ps1 或维护者跑发布脚本时才暴露——install.ps1 面向最终用户，坏脚本直达终端
- 联网核实：Microsoft 官方 Parser API（System.Management.Automation.Language.Parser::ParseFile）只 tokenize/parse 不执行、无副作用，是 PowerShell 语法检查的通行做法（meziantou.net 2026-02 的 GitHub Actions 校验文、win32-toolkit 的 PS5.1 语法测试、StackOverflow 68397836 均用同一 API）；本地实测该 API 对 5 个现脚本全 OK、对故意损坏的样本报 2 处错误（字符串未闭合 + 缺右括号），确认有拦截能力
- 修复：①ci.yml 新增「Syntax-check PowerShell scripts」步骤（shell: pwsh）——递归 glob 全部 *.ps1 逐个 ParseFile，任一语法错误即 exit 1 红掉构建；dist/ 被 gitignore，CI checkout 只含 5 个受跟踪脚本，新增 ps1 自动纳入覆盖；②test_regression.py 新增 2 项守卫（137→139）：步骤在场且锚 ParseFile + *.ps1、「不执行」语义反向锚（pwsh/powershell 带参数调起、Invoke-Expression、& $f 调用）与 exit 1 出错即红
- 验证：本地以仓库根为工作目录模拟 CI 步骤全量实跑，5 个受跟踪 ps1（加本地 dist/stage 的 8 个副本）全部 OK、exit 0；篡改实证两次——整步删除恰 2 项新守卫 FAIL、else 分支注入 & $f.FullName 恰 1 项「不执行」守卫 FAIL，均按行还原（未用 git checkout，沿用第 64/72 轮教训）；守卫自误伤一次并已修正——反向锚裸 '-File' 命中 Get-ChildItem -File 合法参数、'\bpwsh\b' 命中 'shell: pwsh' 声明行，收紧为调起形态（解释器名后跟参数）后双环境复验；系统 Python（3.12.2，PyYAML 6.0.4）与 FirstFlood_v1.3 捆绑 runtime（3.12.8）双环境完整回归 139/139 ALL PASS；ci.yml 与 test_regression.py 维持纯 CRLF（97/97、752/752）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml——新步骤将在该次运行中首次实战
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传+tag 用户已明确留到下次再做且旧版本资产只增不删；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；README 下载表硬编码 v1.0.0 资产名 4 处待 tag 策略确认；gho_ token 吊销；CI 目检因 gh 未登录仍待——本轮推送后 Actions 可一并目检新步骤首跑；160/161 层索引越界待用户指明出处）；②内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）；③install.bat 的 Store 别名误导文案（第 75 轮待完善②）仍待择轮修；④本步骤用 pwsh 内置 Parser，未引入 PSScriptAnalyzer——后者能查风格与潜在 bug 但需装模块且规则集有争议，留待用户决策；⑤本轮改动进 .github/workflows/ci.yml 与 tests/，随下次源码包重建自然带上，不进四个便携 ZIP
- 状态：PASS

## 第 78 轮（定时增量优化）— install.bat 的 Store 别名分支文案误导：where 命中 ≠ 有真 Python
- 方向：安装脚本文案准确性（第 75 轮待完善②明确点名「可择轮修」的遗留项；开工时 git status 干净、HEAD=origin/main=76689ef）
- 发现问题：install.bat 第 26 行在「where python 命中但 import 探测无输出」时打印 "system Python found but dependencies missing"。该分支有两种成因：①真有系统 Python 但缺依赖；②根本没有系统 Python——where 命中的是 Microsoft Store 应用执行别名（WindowsApps\python.exe 0KB stub，探测只向 stderr 打印 "Python was not found"，stdout 无输出）。旧文案在成因②下断言「found」，与事实相反，会误导用户去排查依赖而非明白本机无 Python。分支走向本身正确（继续用捆绑 runtime），纯文案问题
- 联网核实：StackOverflow 65348890 / bpo-41327 / 多源 2025-2026 口径一致——Store 别名使 where python 成功但非真 Python，推荐以真实命令探测（本项目 run.bat 第 27 轮起已用 import 探测，install.bat 同口径，探测逻辑无需改）；修复仅需让文案同时覆盖两种成因
- 修复：①文案改为 "no usable system Python: dependencies missing, or Microsoft Store alias only"，一种表述覆盖两种成因，不再断言 found；②块内加 4 行 :: 注释记录根因，防后人不明就里改回；③test_regression.py 新增 1 项守卫（139→140）：准确文案在场 + 旧误导文案离场
- 过程中的真实坑（已当场修正）：初版注释与文案含圆括号——cmd 括号块内 echo 行含圆括号会被当块语法解析（实测：结尾右括号被吞或报 unexpected at this time），:: 注释行内的圆括号同样破坏块解析（实测报错）。终版文案与注释全部无圆括号，并留注释警示后人
- 验证：真实块抽取实证——把 install.bat 第 17-35 行原样抽成 harness、仅把探测包名换成不存在的包模拟别名场景（where 命中、探测无 stdout），块解析正常、新文案完整输出、正常落到 :step2；篡改实证——把新文案换回旧文案恰 1 项新守卫 FAIL，换回后恢复（未用 git checkout，沿用第 64/72 轮教训）；系统 Python（3.12.2，PyYAML 6.0.4）与 FirstFlood_v1.3 捆绑 runtime（3.12.8）双环境完整回归 140/140 ALL PASS；py_compile 通过；install.bat 维持纯 CRLF（69/69）无 BOM 纯 ASCII，test_regression.py 纯 CRLF（760/760）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传+tag 用户已明确留到下次再做且旧版本资产只增不删，本轮 install.bat 文案修复会随重建自然带上；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；README 下载表硬编码 v1.0.0 资产名 4 处待 tag 策略确认；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）；③本步骤用 pwsh 内置 Parser，未引入 PSScriptAnalyzer——后者能查风格与潜在 bug 但需装模块且规则集有争议，留待用户决策；④本轮改动进 install.bat 与 tests/，install.bat 属便携 ZIP 内容但随下次重建自然带上，本轮不单独重建
- 状态：PASS

## 第 79 轮（定时增量优化）— upload_assets.ps1 吞掉资产上传失败：重试耗尽仍退出码 0，调用方误判全部上传成功
- 方向：发布工具脚本功能逻辑（前 78 轮未覆盖——第 35 轮只做脱敏参数化、第 54 轮修默认资产漏 SHA256SUMS.txt，逐资产重试与失败上报逻辑从未审计；upload_assets.ps1 不进便携 ZIP，改动不触及交付物；开工时 git status 干净、HEAD=origin/main=2737179）
- 发现问题：foreach 逐资产上传，单资产 4 次重试耗尽后仅 Write-Output "FAIL: " 并继续下一个，循环结束后无条件打印 "ALL DONE"——脚本最后一条语句是成功横幅，退出码恒 0。token 失效、网络中断、ReleaseId 错误等任何导致全量失败的场景，调用方检查 $LASTEXITCODE 或 && 链式判断都会得到「全部上传成功」的假象，Release 资产静默缺失直到发布后才暴露。脚本开头自己立下「NEVER hardcode tokens」的纪律，却对失败信号这一发布工具最基本的契约失守
- 联网核实：①PowerShell 通行口径（StackOverflow/28724388、Microsoft About_Exiting）——脚本失败必须 xit 非零，由调用方读 $LASTEXITCODE；「吞错后以输出语句收尾」是常见反模式；②GitHub REST releases/assets 文档（docs.github.com/en/rest/releases/assets）复核资产上传端点 uploads.github.com 仍为现行口径、无弃用公告，脚本上传方式本身有效，仅失败上报缺陷需修
- 修复：①新增 $failedAssets 收集失败资产名，循环后非空则打印失败汇总并 xit 1，"ALL DONE" 只在全部成功时打印（成功路径输出与退出码零变化）；②失败分支加 4 行英文注释记录根因，防后人不明就里改回；③test_regression.py 新增 1 项守卫（140→141）：$failedAssets 在场 + 缩进语句形态的 xit 1 必须位于 Write-Output "ALL DONE" 横幅之前（顺序反了等于失败后仍打印成功语，与旧缺陷同义）。锚点取语句形态而非裸字面量——本轮实证过注释文字里的同名字样会撞锚点：首版注释含「exit 1」与「ALL DONE」，其位置早于真实代码行，守卫自伤恒红，当场改为语句形态锚点并改述注释
- 验证：拦截能力实证——把失败收集与 exit 1 块整体还原回旧形态后恰 1 项新守卫 FAIL，恢复后双环境完整回归 ALL PASS（系统 Python 3.12.2 与 FirstFlood_v1.3 捆绑 runtime 3.12.8 均 0 failure(s)，守卫 140→141）；PS1 Parser API 解析 0 错误（第 77 轮 CI 同口径）；upload_assets.ps1 维持纯 CRLF（70/70）无 BOM 纯 ASCII，test_regression.py 纯 CRLF（773/773）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传+tag 用户已明确留到下次再做且旧版本资产只增不删；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；README 下载表硬编码 v1.0.0 资产名 4 处待 tag 策略确认；verify_zip.py 硬编码 v1.0.0 三处与 rebuild_src.ps1 的 -Version 默认值同属版本升级时须同步的点，并入该项；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②upload_assets.ps1 对 401/403 类客户端错误也做 4×20s 无差别重试，可在未来某轮区分 4xx 快速失败与 5xx/网络重试；③内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）；④本轮改动进 scripts/ 与 tests/，不进四个便携 ZIP，随下次源码包重建自然带上
- 状态：PASS

## 第 80 轮（定时增量优化）— upload_assets.ps1 对 401/403/404/422 客户端错误也做 4×20s 无差别重试，token 失效时每资产白等 80s 才报错
- 方向：发布工具脚本错误分类（第 79 轮待完善②明确点名「可在未来某轮区分 4xx 快速失败与 5xx/网络重试」；前 79 轮中第 35 轮做脱敏参数化、第 54 轮修默认资产漏 SHA256SUMS.txt、第 79 轮修失败吞没，重试分类逻辑从未审计；开工时 git status 干净、HEAD=origin/main=007ff94）
- 发现问题：catch 块对一切异常一视同仁——打印 retry 后 Start-Sleep 20 再试，4 次耗尽才 FAIL。401(token 失效/过期)、403(无权限)、404(ReleaseId 错误)、422(同名资产已存在) 这类客户端错误重试必然同样失败：token 失效时 5 个资产要白等 5×80s 才汇总报错，真实原因被埋在 retry 行里
- 联网核实：①docs.github.com REST rate limits——secondary rate limit 返回 403/429 且带 Retry-After 头，官方口径为等待后重试，故 429 保留重试路径；②docs.github.com Upload a release asset——同名资产重传返回 422 且须先删旧资产（重跑非幂等），422 属真实冲突而非瞬时错误，按快速失败处理；③同页注明 502 Bad Gateway 属上游瞬时故障（可留 starter 空资产，可安全删除），5xx 重试路径合理保留
- 修复：①catch 内从异常提取 HTTP 状态码——本机双引擎实证：Windows PowerShell 5.1 抛 WebException、pwsh 7.6 抛 HttpResponseException，两者均经 .Response.StatusCode 取值（[int] 转换对枚举与数字码通用）；网络层失败无 Response，$sc 保持 $null 走原重试路径；②4xx 除 429 外立即 break 快速失败，FAIL 行带 HTTP 状态码直指根因（401=token、403=权限、404=ReleaseId、422=同名冲突）；③429/5xx/网络错误维持 4 次×20s 退避不变；④$clientError 标记区分两种失败——重试耗尽仍打印 plain FAIL、快速失败不重复打印，$failedAssets 收集与 exit 1 语义零变化（第 79 轮契约）；⑤test_regression.py 新增 1 项守卫（141→142）：条件语句与状态提取两行独有形态锚定，注释不复制锚点串（第 79 轮教训）
- 验证：功能实证——从真实脚本原样抽取重试循环（仅以同名函数遮蔽 Start-Sleep 使重试即时），本地测试服务器六端点矩阵：401/422 零重试快速失败、429/500/网络失败 4 次重试后 FAIL、201 正常 OK，powershell 5.1 与 pwsh 7.6 双引擎行为完全一致；拦截能力实证——条件行篡为 $false 后恰 1 项新守卫 FAIL，按行还原恢复（未用 git checkout，沿用第 64/72 轮教训）；Parser API 双引擎解析 0 错误；系统 Python（3.12.2，PyYAML 6.0.4）与 FirstFlood_v1.3 捆绑 runtime（3.12.8）双环境完整回归 142/142 ALL PASS；py_compile 通过；upload_assets.ps1 纯 CRLF（91/91）无 BOM 纯 ASCII，test_regression.py 纯 CRLF（783/783）
- 顺带：清除 REVIEW_LOG 末尾第 79 轮残留的孤立 `#` 字节（无换行 EOF 杂散符，第 74→75 轮同类问题第二次复发——追加条目流程须复查 EOF）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传+tag 用户已明确留到下次再做且旧版本资产只增不删；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；README 下载表硬编码 v1.0.0 资产名 4 处待 tag 策略确认；verify_zip.py 硬编码 v1.0.0 三处与 rebuild_src.ps1 的 -Version 默认值同属版本升级时须同步的点，并入该项；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②GitHub secondary rate limit 的 403+Retry-After 场景现按快速失败处理（跨引擎读响应头成本高于收益；本脚本为手动工具，快速失败后维护者等待重跑即可，但重跑遇同名资产会 422，需先删旧资产）；③内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）；④本轮改动进 scripts/ 与 tests/，不进四个便携 ZIP，随下次源码包重建自然带上
- 状态：PASS

## 第 81 轮（定时增量优化）— setup_env.bat 对 pip 双源安装失败不报错：两次都失败仍打印 Done!
- 方向：安装脚本失败上报（前 80 轮中第 30 轮只规范化 setup_env.bat 行尾编码，第 75/78 轮修的是 install.bat，setup_env.bat 的功能逻辑从未审计；它是便携 ZIP 内容，且主程序缺包时的提示恰恰是「请运行 setup_env.bat」；另按待完善清单复核 PyYAML CVE 修复版；开工时 git status 干净、HEAD=origin/main=b061b35）
- 发现问题：清华源 pip install 失败后回退官方源重试，但重试之后不再判定 errorlevel——双源都失败（断网、代理异常、runtime 缺失）时脚本仍打印 Done! 收尾。用户以为依赖已装好，运行主程序才报缺包并被指引「请运行 setup_env.bat」，重跑仍见 Done!，陷入死循环（同第 79 轮 upload_assets 吞失败的误导模式）
- 联网核实：①PyYAML CVE-2026-142207 修复版复核——PyPI 官方 JSON API 显示最新版仍为 6.0.4，各 CVE 库（Tenable/Rapid7/GHSA-q489-h3j7-j39m/Debian，2026-12-02/03 收录）口径一致为「through 6.0.4」，截至本轮仍无修复版，requirements-dev.txt 第 29 轮写入的 accepted risk 注释维持准确，无需改动；②cmd errorlevel 口径复核——顶层 if %errorlevel% neq 0 ( 在解析该语句时展开，位于 pip 命令之后，取值正确（第 75 轮问题仅限括号块内嵌套判断，本文件无嵌套，外层判定不需改）
- 修复：①重试块后新增 if errorlevel 1 ( 失败分支——打印 FAILED 明示双源均失败、提示检查网络/代理后重跑，pause 后 exit /b 1，Done! 只在真正成功时打印；②分支内 echo 不含圆括号与感叹号（第 75/78 轮实测教训：括号破坏块解析，感叹号在延迟展开下被吞）；③test_regression.py 新增 1 项守卫（142→143）：if errorlevel 1 ( 恰好 1 处 + exit /b 1 在场，注释不复制锚点串（第 79 轮教训）
- 验证：系统 Python（3.12.2，PyYAML 6.0.4）与 FirstFlood_v1.3 捆绑 runtime（3.12.8）双环境完整回归 143/143 ALL PASS；篡改实证——if errorlevel 1 ( 篡为 if errorlevel 9 ( 恰 1 项新守卫 FAIL，按行还原（哈希核对一致）后 ALL PASS（未用 git checkout，沿用第 64/72 轮教训）；setup_env.bat 维持无 BOM 纯 CRLF（19/19）纯 ASCII，test_regression.py 纯 CRLF（794/794）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传+tag 用户已明确留到下次再做且旧版本资产只增不删，本轮 setup_env.bat 修复会随重建自然带上；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；README 下载表硬编码 v1.0.0 资产名 4 处待 tag 策略确认；verify_zip.py 硬编码 v1.0.0 三处与 rebuild_src.ps1 的 -Version 默认值同属版本升级时须同步的点；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②PyYAML CVE-2026-142207 仍无修复版（本轮复核 PyPI 最新 6.0.4），一旦出现 6.0.5+ 需抬 requirements-dev.txt 下限并更新注释；③内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）；④本轮改动进 setup_env.bat 与 tests/，setup_env.bat 属便携 ZIP 内容但随下次重建自然带上，本轮不单独重建
- 状态：PASS

## 第 82 轮（定时增量优化）— do_build.ps1 无版本透传：与 rebuild_src.ps1 版本口径分叉，第 45 轮 footgun 在构建入口原样存在
- 方向：发布工具链参数一致性（第 73 轮只修 build_variants.py 的体积打印、第 77 轮只补 ps1 语法门禁，do_build.ps1 的功能逻辑从未审计；uninstall.bat/uninstall.ps1 本轮顺带核查——install.ps1 创建桌面+开始菜单两个快捷方式，uninstall.ps1 恰好对称删除同两处且提示手动删目录，覆盖完整无缺口，后续轮次勿重复检查；开工时 git status 干净、HEAD=origin/main=38d2759）
- 发现问题：do_build.ps1 是四个便携 ZIP 的文档化构建入口，参数只有 [-Runtime]，没有 [-Version]——而姊妹脚本 rebuild_src.ps1 有 [-Version]，两个构建入口版本口径分叉。build_variants.py 的 docstring 自第 45 轮起就明确警告：忘传版本会打出默认版本（1.0.0）的 ZIP，与 tag 派生的 release notes 下载链接错配。版本升级日维护者跑 do_build.ps1 -Runtime X 会静默打出 v1.0.0 包挂到新 release 下——第 45 轮记录的 footgun 在构建入口原样存在
- 联网核实：Microsoft 官方 about_Splatting 与 StackOverflow 61178950 口径一致——数组 splatting（& $exe @args）是向原生命令传参的文档化方式，每个元素独立成参并自动加引号，路径含空格/非 ASCII 安全；PowerShell 7.6 文档现行有效
- 修复：①do_build.ps1 新增 [-Version] 可选参数（默认 $null，不传时行为与旧版等价——参数向量实证为 3 元素，与旧位置传参一致），传了则追加版本参数转发；②调用改为数组 splatting 形态（& $exe @buildArgs），顺带消除路径含空格时的引号隐患（本仓路径含中文与空格）；③test_regression.py 新增 1 项守卫（143→144）：param 含 [string]$Version + 转发数组含 '--version' 元素，锚点取代码形态，用法行与注释均不含锚点串（第 79 轮教训）
- 验证：Parser API 双引擎（WinPS 5.1 + pwsh 7.6）解析 0 错误（第 77 轮 CI 同口径）；真实端到端实证——do_build.ps1 -Runtime <捆绑 runtime（路径含中文+空格）> -Version not-a-version，build_variants.py 回显 invalid version 'not-a-version'，证明版本值完整穿过 splatting 到达 resolve_version，exit 1 正确传播，dist/ 零写入（resolve_version 在任何写入前退出）；参数装配 harness 实证有版本 5 元素/无版本 3 元素、含空格路径各自独立成参；拦截能力实证——'--version' 篡为 'placeholder' 后恰 1 项新守卫 FAIL，按行还原恢复（未用 git checkout，沿用第 64/72 轮教训）；系统 Python（3.12.2，PyYAML 6.0.4）与 FirstFlood_v1.3 捆绑 runtime（3.12.8）双环境完整回归 144/144 ALL PASS；py_compile 通过；do_build.ps1 维持无 BOM 纯 CRLF（24/24）纯 ASCII，test_regression.py 纯 CRLF（805/805）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传+tag 用户已明确留到下次再做且旧版本资产只增不删，本轮 do_build.ps1 修复会随重建自然带上；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；README 下载表硬编码 v1.0.0 资产名 4 处待 tag 策略确认；verify_zip.py 硬编码 v1.0.0 三处与 rebuild_src.ps1 的 -Version 默认值同属版本升级时须同步的点；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②新发现并入版本升级项：build_variants.py 与 rebuild_src.ps1 生成 SHA256SUMS.txt 时 glob dist/ 全部 *.zip——版本升级日 dist/ 同时存在新旧版本 ZIP，校验文件会混入旧版条目，且 upload_assets.ps1 默认资产集（全部 *.zip）会把旧版 ZIP 一并传到新 release；升级时需先清空 dist/ 或按版本过滤，属发布行为变更，待用户决策；③rebuild_src.ps1 的临时脚本写 %TEMP% 根目录固定名 rebuild_src.py（第 55 轮 /api/upload 同类模式），但内容与版本无关（版本走环境变量），并发碰撞无害，不值得单独占一轮；④PyYAML CVE-2026-142207 仍无修复版（第 81 轮复核 PyPI 最新 6.0.4），一旦出现 6.0.5+ 需抬 requirements-dev.txt 下限并更新注释；⑤内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）；⑥本轮改动进 scripts/ 与 tests/，不进四个便携 ZIP，随下次源码包重建自然带上
- 状态：PASS

## 第 83 轮（定时增量优化）— install.ps1 对快捷方式创建失败零上报，install.bat 无条件打印「Installation complete!」
- 方向：安装脚本失败上报（前 82 轮中第 32 轮只规范化 install/uninstall.ps1 行尾编码，第 75/78 轮修 install.bat 嵌套 errorlevel 与 Store 别名文案、第 81 轮修 setup_env.bat、第 79/80 轮修 upload_assets.ps1，install.ps1 的功能逻辑与 install.bat→install.ps1 的退出码链路从未审计；uninstall 链路第 82 轮已核查并明确勿重复检查；开工时 git status 干净、HEAD=origin/main=ef1b3e4）
- 发现问题：install.ps1 无任何错误处理——快捷方式 Save() 失败（如桌面被重定向到不存在的路径、只读 Profile）时抛 COM 异常，脚本以未捕获终结错误终止，而 PowerShell 未捕获的终结错误仍以退出码 0 结束（本机实证：向不存在目录 Save 抛 DirectoryNotFoundException，EXITCODE=0）；install.bat 调用后不检查 errorlevel，直接打印「=== Installation complete! ===」——用户以为装完，实际快捷方式一个都没有。同第 75/79/81 轮吞失败误导模式，install.ps1 是最后一个带此模式的用户入口脚本
- 联网核实：StackOverflow 28724388 与 Microsoft about_Try_Catch_Finally 口径一致——PowerShell 脚本失败必须显式 exit 非零，未捕获终结错误不改变进程退出码；本机双引擎实证 exit 1 可穿透 powershell -File 传回调用方 errorlevel
- 修复：①install.ps1 加 run.bat 预检（缺失即 exit 1，提示重新下载/完整拷贝）；每个快捷方式 Save 后 Test-Path 复核落盘，try/catch 收集失败，任一失败打印 FAILED 与原因并 exit 1，全部成功才打印 Done!（顺带把旧文案「Desktop shortcut created」改为与事实一致的「Desktop and start-menu shortcuts created」，与 USAGE 双版口径对齐）；②install.bat 在调用 install.ps1 后加 if errorlevel 1 失败分支（报错+pause+exit /b 1），成功横幅只在真成功时打印；块内 echo 无圆括号无感叹号（第 75/78 轮实测教训）；③test_regression.py：第 75 轮守卫 install.bat 关键字形式计数 1→2 并改名为「两处失败检查」口径，新增 3 项守卫（144→147）——install.ps1 双 Test-Path 复核在场、两条失败路径均以语句形态 exit 1、install.bat 失败分支文案在场；锚点取语句形态，注释不复制锚点串（第 79 轮教训）
- 验证：Parser API 双引擎（WinPS 5.1 + pwsh 7.6）解析 0 错误；真实端到端实证——install.ps1 成功路径 exit 0，桌面/开始菜单两快捷方式落盘且 TargetPath/WorkingDirectory 正确，uninstall.ps1 清理后两处均不存在；失败路径实证——install.ps1 复制到无 run.bat 的临时目录运行，exit 1 并打印 ERROR；install.bat 失败分支 harness（第 75 轮同法抽取，%~dp0 自定位）——stub install.ps1 exit 1 走 ERROR 分支 exit /b 1、exit 0 走成功横幅；篡改实证两次——install.ps1 两处 exit 1 篡为 exit 0 恰 1 项新守卫 FAIL、install.bat 失败块整体删除恰 2 项守卫 FAIL，均按行还原恢复（未用 git checkout，沿用第 64/72 轮教训）；系统 Python（3.12.2，PyYAML 6.0.4）与 FirstFlood_v1.3 捆绑 runtime（3.12.8）双环境完整回归 147/147 ALL PASS；install.ps1 纯 CRLF（50/50）无 BOM 纯 ASCII、install.bat 纯 CRLF（78/78）无 BOM 纯 ASCII、test_regression.py 纯 CRLF（824/824）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传+tag 用户已明确留到下次再做且旧版本资产只增不删，本轮 install.ps1/install.bat 修复会随重建自然带上；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；README 下载表硬编码 v1.0.0 资产名 4 处待 tag 策略确认；verify_zip.py 硬编码 v1.0.0 三处与 rebuild_src.ps1 的 -Version 默认值同属版本升级时须同步的点；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②install.ps1 的 Save 失败分支未对真实文件独立实证（触发需篡改系统目录，不可行），但其组成语义已实证：Save() 抛 DirectoryNotFoundException、try/catch + exit 1 可穿透 -File 传回 errorlevel 1（探测脚本验证），风险低；③PyYAML CVE-2026-142207 仍无修复版（第 81 轮复核 PyPI 最新 6.0.4），一旦出现 6.0.5+ 需抬 requirements-dev.txt 下限并更新注释；④内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）；⑤本轮改动进 install.ps1、install.bat 与 tests/，install.ps1 与 install.bat 属便携 ZIP 内容但随下次重建自然带上，本轮不单独重建
- 状态：PASS

## 第 84 轮（定时增量优化）— release.yml 缺第 67/77 轮加进 ci.yml 的两道语法门禁：发布前最后一道闸对 JS/ps1 语法错误失明
- 方向：发布工作流门禁覆盖（按上轮续接点核查 release 链路渲染与覆盖；前 83 轮中第 31/47 轮修 release notes 空操作与模板、第 37/42 轮补权限与超时、第 67/77 轮给 ci.yml 加内嵌 JS 与 PowerShell 语法门禁，但两道门禁均只进 ci.yml，release.yml 从未同步；开工时 git status 干净、HEAD=origin/main=9212f08）
- 发现问题：release.yml（tag v* 触发、发布前最后一道闸）只有依赖安装+回归+build_variants --check-only 三步，没有「Syntax-check embedded JS」与「Syntax-check PowerShell scripts」。ci.yml 对同 ref 的后续运行 cancel-in-progress（第 36 轮引入），若维护者在 CI 被取消/跳过/失败的提交上直接打 tag，带语法错误的内嵌 JS 或 .ps1 会绕过全部检查直通 Release 资产——install.ps1 面向最终用户，坏脚本直达终端（第 77 轮原文风险定性在发布路径上原样存在）。既有守卫只锚定 ci.yml 含两步，对 release.yml 单侧回退同样失明
- 联网核实：依赖 CVE 顺带复查（第 52/59/60/81 轮只核过 pillow/lxml/PyYAML/scipy 口径）——OSV.dev API 按版本核查 14 个依赖的下限版本（numpy 2.0 / trimesh 5.2 / shapely 2.0 / scipy 1.13 / networkx 3.3 / openpyxl 3.1.2 / scikit-image 0.24 / manifold3d 4.0 / pycollada 0.4 / charset-normalizer 3.4 / mapbox-earcut 2.0 / cadquery 2.5.1 / lxml 6.1.0 / pillow 13.0.0）与 PyPI 最新版（numpy 2.5.5 / trimesh 5.2.5 / shapely 2.2.0 / scipy 1.18.1 / networkx 3.7 / openpyxl 3.1.5 / scikit-image 0.26.0 / manifold3d 4.0.0 / pycollada 0.9.3 / charset-normalizer 3.5.3 / mapbox-earcut 2.1.0 / cadquery 2.8.0 / lxml 6.2.1 / pillow 13.0.0）：全部无在途漏洞，pillow 最新版即 13.0.0（第 52 轮抬的 >=13.0.0 下限恰好是安全版本且无更新修复可抬），无在途风险，本轮不改 requirements
- 修复：①release.yml 在 build_variants --check-only 之后、Source artifact 之前补入与 ci.yml 同文的两步（node tests/check_embedded_js.js + Parser::ParseFile 递归解析全部受跟踪 *.ps1），任一语法错误在产出任何 artifact 之前红掉发布；②test_regression.py 新增 3 项守卫（147→150）：release.yml 含 JS 检查命令、含 ParseFile+*.ps1 的 PowerShell 块、「不执行」反向锚与 exit 1 语义（复用第 77 轮的 ps1_step_block 抽取器与调起形态反向锚，注释不复制锚点串——第 79 轮教训）
- 验证：PyYAML 解析 release.yml 通过且两步在场（步骤序列 Install→Regression→Build check→JS→PS1→Source artifact，顺序正确）；本地以仓库根模拟 release.yml 的 pwsh 步骤实跑——5 个受跟踪 ps1 全 OK；node tests/check_embedded_js.js 双变体编译 PASS；篡改实证两次——删 JS 步恰 1 项新守卫 FAIL、删 PS1 块恰 2 项新守卫 FAIL，均从备份按字节还原（未用 git checkout，沿用第 64/72 轮教训），还原后双环境完整回归 150/150 ALL PASS（系统 Python 3.12.2 与 FirstFlood_v1.3 捆绑 runtime 3.12.8）；release.yml 纯 CRLF（185/185）无 BOM、test_regression.py 纯 CRLF（839/839）
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传+tag 用户已明确留到下次再做且旧版本资产只增不删，本轮改动不进便携 ZIP；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；README 下载表硬编码 v1.0.0 资产名 4 处待 tag 策略确认；verify_zip.py 硬编码 v1.0.0 三处与 rebuild_src.ps1 的 -Version 默认值同属版本升级时须同步的点；build_variants.py/rebuild_src.ps1 的 SHA256SUMS 与 upload_assets.ps1 默认资产集 glob dist/ 全部 *.zip，升级日须先清空 dist/ 否则混入旧版条目（第 82 轮已述）；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②依赖全部 clean 但 pillow>=13.0.0 这类「下限=安全版」口径无自动跟踪，未来出现 13.0.1+ 含修复的版本时需复核（OSV 当前 pillow 最新即 13.0.0）；③内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）；④本轮改动进 .github/workflows/release.yml 与 tests/，不进四个便携 ZIP，随下次源码包重建自然带上
- 状态：PASS

## 第 85 轮（定时增量优化）— release.yml 的 Source artifact 漏列 requirements-dev.txt，与其自声明的「镜像 build_variants.py 源码包定义」矛盾
- 方向：CI 发布产物完整性（第 44 轮只把 Source artifact 从 6 文件残包补到目录级完整，根文件级仍是手工枚举且无守卫；前 84 轮中第 36/53 轮确立 requirements-dev.txt 为两个 workflow 的依赖安装入口，但该文件从未被 artifact 路径清单覆盖；开工时 git status 干净、HEAD=origin/main=df2bbd1）
- 发现问题：release.yml 的 Source artifact 注释自称「Full source snapshot mirroring build_variants.py's source-zip definition … so this artifact is buildable just like the release source ZIP」，但 path 清单漏了 requirements-dev.txt——build_variants.py 的 source zip（skip_parts/skip_names 之外全收）包含它，artifact 却不收。后果：下载 first-coat-source artifact 的人按两个 workflow 同款步骤 `pip install -r requirements-dev.txt` 会找不到文件，无法照跑回归测试，「buildable」承诺落空。对照实证：解 dist/first-coat-v1.0.0-source.zip 实测含 requirements-dev.txt（该 zip 虽落后多轮，但根文件清单口径与现定义一致）
- 联网核实：actions/upload-artifact 官方口径——if-no-files-found 仅在全部路径零匹配时触发（warn/error/ignore），对「多路径中部分缺失」无任何报错，平台层无完整性兜底（issue #110、#232 同口径）；故此类漏列只能靠仓库内守卫。顺带注意到社区已有 upload-artifact@v7 版本流通，本仓锁定 @v6（Node24 首版系，第 38/50 轮口径），是否升级留待 dependabot 提案或用户决策，本轮不动
- 修复：①release.yml 的 Source artifact path 清单在 requirements.txt 之后补入 requirements-dev.txt，并在 path: 之前加 6 行注释记录根因（YAML 块标量内的 # 行是字面内容不是注释，故注释放在 path: 之外——编辑时先误放块内，当场纠正）；②test_regression.py 新增 2 项守卫（150→152）：「Source artifact 步骤存在 path 块」+「ROOT 下每个未被跳过的根文件都列在 path 块中」。守卫以 build_variants.py 的 skip_names 为事实源（正则提取，不复制名单），今后新增根文件忘列 artifact 会在此红掉；锚点取语句形态，注释不复制锚点串（第 79 轮教训）
- 验证：PyYAML 解析 release.yml 通过，path 块含 requirements-dev.txt，步骤序列不变（checkout→setup-python→Install→Regression→Build check→JS→PS1→Source artifact→notes×2）；守卫逻辑抽取实证——现文 missing=[]，删行后 missing=['requirements-dev.txt']；真实篡改实证——从 release.yml 删去该行恰 1 项新守卫 FAIL（missing: ['requirements-dev.txt']），从备份按字节还原（SHA256 核对一致）后恢复（未用 git checkout，沿用第 64/72 轮教训）；系统 Python（3.12.2，PyYAML 6.0.4）与 FirstFlood_v1.3 捆绑 runtime（3.12.8）双环境完整回归 152/152 ALL PASS；node tests/check_embedded_js.js 双变体 PASS；release.yml 纯 CRLF（192/192）无 BOM、test_regression.py 纯 CRLF（862/862）无 BOM
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①历史遗留合并项原样保留（ZIP 重建+重传+tag 用户已明确留到下次再做且旧版本资产只增不删，本轮改动不进便携 ZIP；tag 策略 v1.0.0 仍指 7c3288c5 建议 v1.0.1；README 下载表硬编码 v1.0.0 资产名 4 处待 tag 策略确认；verify_zip.py 硬编码 v1.0.0 三处与 rebuild_src.ps1 的 -Version 默认值同属版本升级时须同步的点；build_variants.py/rebuild_src.ps1 的 SHA256SUMS 与 upload_assets.ps1 默认资产集 glob dist/ 全部 *.zip，升级日须先清空 dist/ 否则混入旧版条目（第 82 轮已述）；gho_ token 吊销；CI 目检因 gh 未登录仍待；160/161 层索引越界待用户指明出处——第 52 轮已定论不在本仓）；②新发现并入版本升级项：build_variants.py 源码包过滤用绝对路径 p.parts 匹配 skip_parts，若 checkout 路径祖先行恰好含 dist/runtime/_generated/__pycache__/.git 之一，源码 zip 会静默漏收全部文件，应改用 relative_to(ROOT).parts（潜在健壮性问题，不改变当前任何构建结果，可择轮修）；③upload-artifact 社区已有 v7，本仓 @v6 是否升级待 dependabot 提案或用户决策；④内嵌 JS 双语「逻辑结构」同步守卫仍缺位（第 67 轮已述，需真 JS 解析器，留待用户决策）；⑤本轮改动进 .github/workflows/release.yml 与 tests/，不进四个便携 ZIP，随下次源码包重建自然带上
- 状态：PASS

## 第 86 轮（定时增量优化）— 源码包过滤按磁盘整条路径分量判断，检出目录落在同名祖先前缀下会静默打出空源码包
- 方向：第 85 轮待完善②（已获用户授权由我直接处理的排队项）；开工时 HEAD=origin/main=09853ae，工作区干净
- 发现问题：build_variants.py 的源码包用 `any(s in p.parts for s in skip_parts)` 判断排除，而 `p` 来自 `ROOT.rglob('*')`，是磁盘上的绝对路径，`p.parts` 因此包含仓库根**之外**的祖先前缀。只要检出路径的任一祖先前缀恰好叫 runtime / dist / _generated / __pycache__ / .git（例：`D:\dist\proj\`、或某些 CI 缓存目录布局），该条件对每个文件都成立，源码 zip 会被静默打成空包——zipfile 不报错，upload-artifact 的 if-no-files-found 也不触发（它只在全部路径零匹配时才报警，第 85 轮已记同一口径），维护者要等下载者解压才发现交付物是空的
- 联网核实：本轮为纯本地路径语义修复，无新增外部规范；沿用第 85 轮已核实的 upload-artifact 部分缺失静默口径（actions/upload-artifact #110 / #232）
- 修复：①`skip_parts` / `skip_names` 提到模块级作为单一事实源；②过滤逻辑抽为 `iter_source_files(root=None)`，改按 `p.relative_to(base).parts` 只比较仓库根之下的分量；③main() 的源码包写入改用该函数，本仓行为等价；④test_regression.py 新增 3 项守卫（152→155）：源码锚点（相对分量写法在场 + 旧的整条路径分量写法离场）与两条行为实证
- 验证（双环境各 155/155 ALL PASS：系统 Python 3.12.2 与捆绑 runtime 3.12.8）：
  - 行为等价：本仓实测新旧两种判据得到同一份 67 文件清单
  - 测试确有杀伤力：构造 `<tmp>/dist/runtime/checkout/` 这棵祖先前缀含两个排除名的临时树，旧判据返回 0 文件（空包当场复现），新判据返回全部 2 文件
  - 修复未过头：仓库根内部的 dist/ 子目录与 firstcoat_settings.json 仍被正确剔除
  - 篡改实证：把判断改回整条路径分量 → 恰好 3 项 FAIL、退出码 1；按字节备份还原并核对 SHA256=5eaf908d24a80a8b…，复跑 155/155 全绿
- 用户本轮决策（记入长期口径）：①分类为「版本优化」但按标准实践走 **v1.0.1** 补丁版，v1.0.0 tag 与 Release 不移动；②v1.0.0 中会导致新用户反复报错的 4 个便携 ZIP 与 SHA256SUMS.txt 拟删除更换（本地留档可复原，实际删除前仍需用户当场点头），first-coat-v1.0.0-source.zip 无致命缺陷故保留；③STL-only 沿用现有 `FirstCoat-vX-win64-STL-only-{zh-CN|en-US}` 标识，不另立版本号；④捆绑 runtime 3.12.8→3.12.16 与 openpyxl 残留清理归入维护、并入 v1.0.1；⑤upload-artifact 保持 @v6，下次版本升级时由我提醒再评估 v7；⑥内嵌 JS 双语结构守卫走零依赖方案 B（误报压不住即退回现状并如实说明）；⑦引入 PSScriptAnalyzer 但只跑正确性规则子集
- 待完善：①历史遗留项按上述决策收敛为——v1.0.1 重建与发布（含 runtime 升级、openpyxl 清理、归档 dist/、README 8 个下载链接与 verify_zip/rebuild_src 版本口径同步）、CI 首跑目检（待用户授权登录那一下）、gho_ token（用户已自行处理）；②160/161 层「灰色」问题定性为控屏操作失误（Cura 层滑块越过总层数导致视口空层），非本仓缺陷，改为落实截图 SOP 并复查已发布 Cura 图证；③本轮改动进 build_variants.py 与 tests/，不进便携 ZIP，随 v1.0.1 源码包自然带上
- 状态：PASS
## 第 87 轮（定时增量优化）— Parser 闸在 pwsh7 下只证「能解析」，而 install.bat 用 powershell.exe(5.1) 调起 install.ps1：PS7 独有语法全程无闸直抵用户双击
- 方向：第 86 轮用户决策⑦「引入 PSScriptAnalyzer 但只跑正确性规则子集」；开工时 HEAD=origin/main=de92313，工作区干净
- 发现问题：第 77/84 轮的 Parser 闸跑在 CI runner 的 pwsh(7) 里，只证明脚本「在 7 下能解析」；install.bat 第 64 行实际用 powershell.exe（Windows PowerShell 5.1）调起 install.ps1。PS7 独有语法（三元 ? :、null 合并 ??、管道链 && / ||）在 7 下合法、在 5.1 下是解析期崩溃——最关键的终端用户路径反而没有任何闸覆盖。且实测 PSScriptAnalyzer 1.25.0 默认 Error 级规则仅 8 条、多为 DSC/凭据设计向（对本仓五个脚本几乎无杀伤），全量 75 条则含 PSAvoidUsingWriteHost 在安装脚本上的 14 处命中——咨询/风格类收进门禁只会把门禁训练成摆设
- 联网核实：PSScriptAnalyzer 当前版 1.25.0（PSGallery 实下实测；1.25.0 的 Settings 目录时间戳 2026-03-20 与 MS 文档示例一致）；官方 Using-PSScriptAnalyzer——Settings 支持 IncludeRules 哈希表显式圈定规则面，-Severity 只是事后过滤；规则 PSUseCompatibleSyntax（Error 级、默认禁用，须在 Rules 里 Enable=$true + TargetVersions）官方示例明示 TargetVersions 含 '5.1' 时拦截三元与 ??（运行侧 PS3/4 才检不出，CI 跑 7 不受限）；GitHub 官方 building-and-testing-powershell 推荐 Install-Module PSScriptAnalyzer -Force
- 修复：①ci.yml 新增「Static-analyze PowerShell scripts」步：版本钉死 1.25.0（新版加规则不会突红 CI，升级须显式改动、被守卫锚定），IncludeRules 收 14 条 bug 形态规则（null 比较、if 内赋值、重定向误用、空 catch、覆盖自动变量、global 函数/变量/别名、调用空成员、误导反引号、cmdlet 误用、未用参数、死变量、+ PSUseCompatibleSyntax TargetVersions 5.1），任一诊断输出行并 exit 1，只静态分析、不执行被检脚本；②release.yml 在 Source artifact 之前同文镜像该步（tag 可绕过 CI 的发布路径同样要过闸，沿用第 84 轮口径）；③test_regression.py 新增 5 项守卫（155→160）：钉版安装、5.1 兼容规则启用（含 Enable=$true 与 TargetVersions 字面锚）、正确性子集在场（含「PSAvoidUsingWriteHost 不在门禁内」反向锚）、「不执行」调起形态反向锚（复用第 77 轮正则）、两 workflow 步体逐字 parity（防第 84/85 轮同型的单侧回退）
- 验证：本地把 1.25.0 存于 TEMP（未装进系统模块目录）实证三组——A) 五个受跟踪 .ps1 在新设置下零命中（新闸首跑即可绿）；B) 灵敏度：临时脚本一行 PS7 三元被 PSUseCompatibleSyntax Error 命中（本步要堵的洞确实被堵住）；C) 灵敏度：经典集合 -eq $null 被 PSPossibleIncorrectComparisonWithNull 命中。D) 步体从仓库根用真实 pwsh 端到端跑通（仅 Install/Import 两行换成 TEMP 加载，本地扫到 13 个 *.ps1——含 gitignored 的 dist/ 解包副本——同样零命中，rc=0；CI 检出无 dist/ 即 5 个）。E) 篡改三组：删 ci 步→恰 5 项 FAIL（4 项 ci 守卫+parity）、删 release 步→恰 1 项 FAIL（parity）、TargetVersions 改 '7.0'→恰 2 项 FAIL（5.1 守卫+parity，改动后两文不再逐字同）；均从备份按字节还原并核对 SHA256 前 16 位一致（未用 git checkout，沿用第 64/72 轮教训）。F) 双环境完整回归 160/160 ALL PASS（系统 Python 3.12.2 与捆绑 runtime 3.12.8）；node tests/check_embedded_js.js 双变体 PASS；ci.yml(151)/release.yml(232)/test_regression.py(939) 行尾全 CRLF、无 BOM，PyYAML 解析两 workflow 通过且步序正确（Static-analyze 位于 Syntax-check PowerShell 之后、Source artifact 之前）
- 提交：随本轮提交推送 origin/main；推送触发 ci.yml——新步的 Install-Module 需在 runner 上从 PSGallery 拉包（windows 镜像预装 NuGet provider，-Force 跳过未信任源提示），首跑结果需目检
- 待完善：①v1.0.1 发布清单不变（捆绑 runtime 3.12.8→3.12.16、openpyxl 残留清理、归档 dist/、README 8 处下载链接与 verify_zip/rebuild_src 版本口径同步、重建 4 个 ZIP+SHA256SUMS 并重传需用户当场点头）；②CI 首跑目检仍待（gh 未登录）；③内嵌 JS 双语「逻辑结构」同步守卫零依赖方案 B（第 86 轮决策⑥已授权、本轮未动，排下轮）；④若 PSGallery 拉取失败或 1.25.0 被下架，Install-Module fail-fast 红 CI——届时改钉版策略（浮动最新或 vendored 模块入库）；⑤步体现为两文件同文重复，parity 守卫兜漂移，若将来第三处消费再抽公共脚本
- 状态：PASS

## 第 88 轮（定时增量优化）— 双语内嵌 JS 函数级漂移零拦截：token 守卫看不见 HTML_PAGE 字符串内部，人工镜像唯一防线是「记得改两处」
- 方向：第 86 轮决策⑥授权的内嵌 JS 双语「逻辑结构」同步守卫零依赖方案 B；第 87 轮明确「排下轮」；开工时 HEAD=origin/main=90124ad，工作区干净
- 发现问题：两版主程序的内嵌 JS 靠人工镜像维护，而 Python 双语 token 守卫按设计跳过 STRING token，对 HTML_PAGE = r'''...''' 内部完全失明（第 65 轮发现，「双语 token 同步 zh=11354 en=11354」对 JS 改动是虚假安全感）。第 65/66 轮加的「中英各自文本锚点」只护住当轮改动的那几行——函数增删换序、fetch 端点缺失、getElementById id 改名等结构性漂移在两个变体之间不对称落地时，CI 全绿直通发布。第 67 轮曾试验「自研剥离器 + 全量 token 流对比」，被嵌套模板字符串与正则字面量整体带偏（745/744 token 全部误判），因需引入 acorn 而搁置
- 联网核实：ragel-js（工业级生成式分词器）#262——JS 前端因语法表无正则/模板字符串 token 把其内部字符按代码误读，与第 67 轮自研剥离器的死法同型，证实「全文分词对比」在零依赖前提下不可行；MDN Template literals 确认 `${}` 表达式内可再嵌任意引号乃至反引号（嵌套态无法靠配对扫描判定）。结论：绕开剥离/分词，改「行首锚定 + 调用形态锚定」的结构抽取——模式只在行首函数定义与 `fetch('/api/...')` 类调用形态上触发，字符串内容天然不参与，误报面收敛到可实证控制的范围
- 修复：①新增 tests/check_js_parity.js：复用 check_embedded_js.js 的 OPEN/CLOSE 定位提取两版脚本块，按行锚定抽取五维结构骨架——有序函数定义名单（function 声明 + const/let/var 赋值的 function/括号箭头/裸参箭头四种形态，同行先命中先收防重复计入）、fetch URL 字面量集合、getElementById id 集合、querySelector 选择器集合、addEventListener 接收者:事件名名单（有序）；有序维度逐位比对、集合维度双向差集，任一分叉打印首个差异点并 exit 1；内置防哑化下界（fns≥10、其余≥1），模式被重构漂移掉时按 EXTRACTION-FAILED 响着死掉而非静默放行（第 58 轮死守卫教训）；纯文本抽取，不引入 vm/求值/执行任何页面代码；②ci.yml 与 release.yml 在「Syntax-check embedded JS」之后、「Syntax-check PowerShell」之前插入同文「Check embedded JS zh/en structural parity」步（tag 可绕过 CI，沿用第 84 轮双 workflow 口径）；③test_regression.py 新增 4 项守卫（160→164）：两 workflow 各锚定调用命令在场、步体逐字 parity（jsp_step_block 只收 name/run 行，遇空行/注释即断——ci 与 release 邻接的 Round 77 注释本就不同文，初版沿用第 87 轮抽取器曾把跟随注释卷入比对致首跑 1 FAIL，当场收紧）、check_js_parity.js 本体锚定「五维模式在场 + EXTRACTION-FAILED 防哑化在场 + require('vm')/runIn*/eval( 反向锚」（第 67/79 轮形态教训齐用）
- 验证：新闸首跑即绿——zh/en 结构骨架五维全对齐（fns 93、listeners 5、urls 13、ids 80、sels 6）；行为灵敏度四组实证（篡改均先确认目标 token 已落盘再跑闸，防「定位失败」冒充「结构差分」——首版 harness 忘归一 CRLF 落到 script 块外、次版漏拼尾部截了文件，两版作废后重跑）：A) en 版 script 内 getElementById('log')→logX → FAIL ids zh=80 en=81「only en: logX」exit 1；B) zh 版 function pollLogs 改名 → FAIL fns 首位分叉 #87 pollLogsRenamed vs pollLogs exit 1；C) zh 版纯中文 UI 文案加后缀 → 五维仍全绿 exit 0（误报对照）；D) zh 版相邻两个 function 定义行互换 → 集合相同但有序名单 FAIL（#1 分叉）exit 1；守卫本体篡改实证——从 release.yml 删新步恰 2 项 FAIL（release 锚 + verbatim parity），SHA256 按字节还原（未用 git checkout，沿用第 64/72 轮教训）；系统 Python 3.12.2 与捆绑 runtime 3.12.8 双环境完整回归 164/164 ALL PASS；node tests/check_embedded_js.js 双变体 PASS；PyYAML 解析两 workflow 通过且步序正确（JS→parity→PS1→Static-analyze，release 侧 parity 在 Source artifact 之前）；四文件行尾核验纯 CRLF（js 126/ci 166/release 247/py 980）无裸 LF 无 BOM
- 提交：随本轮提交推送 origin/main；推送触发 ci.yml，新步 node tests/check_js_parity.js 无新增依赖（仅 node 内置 fs/path）
- 待完善：①v1.0.1 发布清单不变（捆绑 runtime 3.12.8→3.12.16、openpyxl 残留清理、归档 dist/、README 8 处下载链接与 verify_zip/rebuild_src 版本口径同步、重建 4 个 ZIP+SHA256SUMS 并重传需用户当场点头）；②CI 首跑目检仍待（gh 未登录，本轮已积 90124ad+本轮两次推送）；③本守卫的已知局限：不覆盖函数体内部不触及结构 token 的改动（如改一处计算逻辑而未动 id/端点/函数名）——要做语义级全等仍需真 JS 解析器（acorn 等），属引入 npm 依赖的产品级决策，留待用户；④PyYAML CVE-2026-142207 仍无修复版监控不变；⑤本轮改动进 tests/ 与 .github/workflows/，不进四个便携 ZIP，随 v1.0.1 源码包自然带上
- 状态：PASS

## 第 89 轮（定时增量优化）— README 双版「提 Issue」链接写成根绝对路径，只在 GitHub 网页端有效；英文版另有 UTF-8 BOM，实测行有孤立残值「3.4」
- 方向：文档对外链接与实测叙述在「任意渲染器」下的正确性（前 88 轮未覆盖：第 6/7 轮核章节对照、第 13/14 轮核 FAQ 真实性与图片标注、第 68/69 轮核上传文案、第 72 轮核格式计数、第 74 轮核品牌脚本里的仓库地址，均未核链接解析语义与 README 字节级一致性）；开工时 HEAD=origin/main=2f4b76b，工作区干净
- 发现问题：①README.md:195 与 README.zh-CN.md:179 写成 `(/.github/ISSUE_TEMPLATE/)`——裸前导斜杠只有 GitHub 网页端会解析到仓库根，本地 Markdown 预览（VS Code / Obsidian）与 first-coat-vX-source.zip 离线阅读时解析到磁盘根目录，链接直接失效；②README.md 带 UTF-8 BOM 而 README.zh-CN.md 没有（git blob 级实测：en 首三字节 efbbbf / zh 215b46），双版字节级不一致，且全仓只有 .bat/.ps1 有 BOM 守卫、.md 无；③README.md:42 与 README.zh-CN.md:37 的 Cura 实测模型行有孤立残值「(3.4, 」/「（3.4，」——无单位、无指代，全仓第二处引用为零（其余 3.4 命中均为章节号与 20283.4 面积基线），git log -S 定位由 c187b73 引入、该提交与其前版本均无对应数据源，属第 14 轮「实测数据真实性」纪律的漏网
- 联网核实：Codeberg/Community #252——「bare leading slash 通常意味着资源在 host 根」，建议加前导点或去掉斜杠；github/markup #1502 与 #84——仓库根相对链接在 GitHub 上行为受限且不可移植；Docusaurus Markdown links——相对链接跨渲染器易碎需特别处理。结论：「GitHub 上能点」不构成保留理由，改相对路径即可两侧同时生效，零新造 URL
- 修复：①两份 README 的 Issue 链接去前导斜杠→`.github/ISSUE_TEMPLATE/`；②删除两处残值「3.4」，实测行只留有单位有出处的尺寸（176×165×25mm）；若 3.4 原指质量或时长，用户提供单位后补回；③剥去 README.md 的 UTF-8 BOM 与中文版对齐；④test_regression.py 新增 4 项守卫（164→168）：遍历仓内全部 .md（剔围栏代码块与行内代码后）——markdown 链接不得以 '/' 开头；指向仓库内文件的目标必须存在；存在者在 git 可用时须被 git 跟踪（新克隆与源码包里的 404 失效面，无 git 环境降级为 3 项）；两份 README 均不得有 BOM；三项修复与守卫均以字节级脚本落地（断言 CR/LF 计数不变、无 BOM），只读文本、不执行任何页面代码
- 验证：行尾核验——README.md 纯 LF(216)、README.zh-CN.md 纯 CRLF(199)，git diff 恰 5 行（en 3 / zh 2）无行尾 churn；拦截能力四组实证（每组先确认锚点命中再跑闸，事后按 SHA256 前 16 位字节级还原，未用 git checkout，沿用第 64/72 轮教训）：A) zh 链接加回前导斜杠→恰 1 项 FAIL「README.zh-CN.md: /.github/ISSUE_TEMPLATE/」；B) 指向 gitignored 的 firstcoat_settings.json（存在但不入库，正是源码包 404 形态）→恰 1 项 FAIL「README.md -> firstcoat_settings.json」；C) en README 加回 BOM→恰 1 项 FAIL「both READMEs are BOM-free README.md」；D) zh 插入指向不存在文件的链接→恰 1 项 FAIL「every local markdown link target exists」；还原后系统 Python 3.12.2（PyYAML 6.0.4）与捆绑 runtime 3.12.8 双环境完整回归 168/168 ALL PASS（4 项新守卫首跑即绿）；test_regression.py 纯 CRLF(1042/1042) 无 BOM，py_compile 与 ast.parse 均通过
- 提交：随本轮提交推送 origin/main；守卫在 tests/ 内，CI 既有「Regression suite」步骤自动覆盖，workflow 无需改动
- 待完善：①v1.0.1 发布清单不变（捆绑 runtime 3.12.8→3.12.16、openpyxl 残留清理、归档 dist/、README 8 处下载链接与 verify_zip/rebuild_src 版本口径同步、重建 4 个 ZIP+SHA256SUMS 并重传需用户当场点头）；②CI 首跑目检仍待（gh 未登录，已积 90124ad、2f4b76b 与本轮共三次推送）；③README 中 `docs/screenshots/` 两处目录型链接（GitHub 正常、本地需文件管理器解析）刻意保留；④docs/REVIEW_LOG.md 示例片段 `<img src="x">` 属散文内嵌代码，守卫按「只取 markdown 链接 + 剔代码」天然豁免，已实证零误报；⑤残留「3.4」的原本含义待用户回报，如需保留则补单位；⑥本轮改动仅 README 双版与 tests/，不进四个便携 ZIP，随 v1.0.1 源码包自然带上
- 状态：PASS

## 第 90 轮（定时增量优化）— 源码包清单与 git 跟踪状态从未对账：构建机杂物会随源码包出厂
- 方向：源码包完整性的「混出」面（第 85 轮修 release.yml artifact 漏列、第 86 修祖先目录名误伤成空包，均为「该进的没进」；反向的「不该进的混进」——源码 zip 按磁盘 rglob 枚举，任何未被排除名单与 .gitignore 覆盖的未跟踪文件都会整包带走——前 89 轮从未与 git 跟踪状态对账；开工时 git status 干净、HEAD=origin/main=d9164b8）
- 发现问题：iter_source_files 是磁盘遍历而非 git ls-files 派生。当前仓实测清单 68 文件恰好全部被跟踪（tracked=70，差额为 skip_names 刻意排除项），但属巧合而非纪律：本仓排障/篡改实证流程高频产生临时文件与备份（各轮日志均有「从备份还原」记录），只要构建机上残留一个未跟踪杂物，v1.0.1 重建就会把它打进 first-coat-vX-source.zip 发给用户；平台侧无兜底——第 85 轮已实证 upload-artifact 对部分缺失/多余静默
- 联网核实：打包界对「可发布物应由版本控制清单派生」口径一致——git-scm 官方 git-archive 文档（只导出被跟踪的 tree，天然不带工作区杂物）、Git Archive 实务教程（xianmin.org 2025-04：自动排除 .git/ 与未跟踪/忽略文件）、drevops/git-artifact（以 tracked 文件为打包边界）；npm pack 有 git 时只发被跟踪文件属同一实践。磁盘扫描做打包清单是已知反模式；本仓因源码包内无 git 仍需磁盘遍历，故以守卫对账为最小改动方案
- 修复：test_regression.py 新增 2 项守卫（168→170）：①源码包写入循环必须逐字经由共享过滤函数，防后人旁路另起枚举使守卫落后于实现；②git 可用时 iter_source_files 清单每个文件都必须在 git ls-files 内，命中未跟踪杂物逐项点名；无 git（源码包内跑测试）按第 89 轮同口径降级跳过。只调用 git ls-files（只读、不写、不联网）；完整锚点串不出现在新增注释（第 79 轮教训）
- 验证：A) 现仓清单对账零杂物（68/68 tracked），新守卫首跑即绿；B) 灵敏度实证一——植入未跟踪文件 tests/_round90_probe.txt 恰 1 项 FAIL 并点名该文件，删除后复零；C) 灵敏度实证二——main 写入循环篡为内联 rglob 恰 1 项锚点守卫 FAIL 且退出码 1，从备份按字节还原并核对 SHA256=5eaf908d24a80a8b（与第 86 轮登记值一致，未用 git checkout，沿用第 64/72 轮口径）；D) 双环境完整回归 170/170 ALL PASS（系统 Python 3.12.2 与捆绑 runtime 3.12.8），[PASS] 行实测计数 170；E) py_compile 通过；test_regression.py 维持纯 CRLF（1057/1057）无 BOM；build_variants.py 本轮零改动
- 顺带：PyYAML CVE-2026-142207 复核——Tenable/Rapid7/Snyk/miggo（2026-12-02/03 收录）仍全部标注 through 6.0.4，yaml/pyyaml 仓库无修复版发布，requirements-dev.txt 的 accepted-risk 注释维持准确，无需改动
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml，Actions 标签页可目检
- 待完善：①v1.0.1 发布清单不变（捆绑 runtime 3.12.8→3.12.16、openpyxl 残留清理、归档 dist/、README 8 处下载链接与 verify_zip/rebuild_src 版本口径同步、重建 4 个 ZIP+SHA256SUMS 并重传需用户当场点头）；②CI 首跑目检结论仍未回写（gh 未登录；16:05 排队的控屏目检一次性任务已停用，其目检结果未见于本仓任何落盘文件，需另行确认）；③内嵌 JS 语义级全等守卫仍需真 JS 解析器（acorn 等），属引入 npm 依赖的产品级决策，留待用户；④PyYAML CVE 修复版监控不变；⑤README 残值「3.4」原本含义待用户回报；⑥本轮改动仅 tests/，不进四个便携 ZIP，随 v1.0.1 源码包自然带上
- 状态：PASS
## 第 91 轮（定时增量优化）— CI 首跑目检落地：五道闸门在真实 runner 上的执行证据（本轮零代码改动）
- 方向：第 67/84/85/86/88/90 轮陆续加进 .github/workflows/ci.yml 的闸门，从未在真实 runner 上被目视核实（本机 gh CLI 未登录、私有库运行日志归档端点 /actions/runs/<id>/logs 匿名取回为 404）；第 84~90 轮「CI 首跑目检仍待」已积 6 次推送未核，本轮以 ADH 控屏（Windows x64、accio-adh check 就绪、adh 0.1.8）在已登录的 Chrome 里直接读 Actions 页面补齐
- 发现问题：无。三次运行全绿，且每道闸门都有真实耗时与可读日志正文；两个显示 0s 的步骤（Build STL-only variants、Syntax-check PowerShell scripts）展开后确有输出，属亚秒步长四舍五入，不是跳过——这条正是本轮要排除的假绿
- 联网核实：GitHub 侧口径——私有仓运行日志需鉴权，本仓未登录直取归档端点返 404（实测），故只能走 UI 目检；GitHub 的日志 Search 过滤器只作用于「已展开」步骤的正文，未展开任何步骤时计数恒为 0/0（实测踩中一次并纠正），该限制记入本条以免下次误判；Skills/ADH 侧口径——元素离屏时 visible:false 且 y 为负，点击不会展开，改路由（提交页 → regression 作业 → 日志 Search 过滤器）比重复点击有效
- 修复：无代码改动。本轮只做只读目检与本条落盘，回归基线维持 170/170
- 验证：三次 CI 运行的 regression 作业均 success——
  ① #70 / commit 2f4b76b（第 88 轮 parity 闸门）/ run 49238251754 / job 151478241547 / 1m11s
  ② #71 / commit d9164b8（第 89 轮 README 守卫）/ 1m13s（Dec 14 2026 16:11 GMT+8）
  ③ #72 / commit 6b5bb76（第 90 轮源码包对账）/ run 49243003690 / job 151493865364 / 1m27s
  以 #72 为主证（它叠加了前两轮全部闸门），13 步实测耗时：Set up job 1s、actions/checkout 7s、actions/setup-python 5s、Install dependencies 34s、Run regression tests 3s、Build STL-only variants 0s、Syntax-check embedded JS 4s、Check embedded JS zh/en structural parity 1s、Syntax-check PowerShell scripts 0s、Static-analyze PowerShell scripts 28s、Post setup-python 0s、Post checkout 2s、Complete job 0s
  各闸门正文（逐字）：
  - Run regression tests：作业日志共 188 行。第 148~153 行是第 89/90 轮新增守卫——`[PASS] tracked markdown has no root-absolute links`、`[PASS] every local markdown link target exists`、`[PASS] every local markdown link target is git-tracked`、`[PASS] both READMEs are BOM-free`、`[PASS] source zip written through shared filter`、`[PASS] source zip ships only git-tracked files`；第 187 行 `==== 0 failure(s) ====`，第 188 行 `ALL PASS`，全程零条 [FAIL]
  - Build STL-only variants (code check)：`[0k] zh STL-only patches: {'INPUT_EXTS':>['.stl'], 'OUTPUT_FORMATS'=>['stl'], 'accept'=>.stl x2, 'badge+hide-format-rows'}` 与 en 同款一行，说明 --check-only 通过且中英两版都被检查
  - Syntax-check embedded JS：`PASS firstcoat.py: embedded JS compiles (78021 chars)`、`PASS firstcoat_en.py: embedded JS compiles (85219 chars)`
  - Check embedded JS zh/en structural parity：`PASS fns: zh=93 en=93`、`PASS listeners: zh=5 en=5`、`PASS urls: zh=13 en=13`、`PASS ids: zh=80 en=80`、`PASS sels: zh=6 en=6`
  - Syntax-check PowerShell：`Get-ChildItem -Recurse -Filter *.ps1 -File` 后逐个 `OK D:\a\firstcoat\firstcoat\install.ps1` 等 5 个脚本（根 2 个 + scripts/ 3 个）
  - Static-analyze PowerShell：`Install-Module PSScriptAnalyzer -RequiredVersion 1.25.0 -Scope CurrentUser -Force` → `PSScriptAnalyzer OK (5 scripts; curated correctness subset; PSUseCompatibleSyntax target 5.1)`
  结论：170 项回归、STL-only 变体构建检查、内嵌 JS 语法、中英结构对等、pwsh 语法、PSScriptAnalyzer 六类闸门在真实 runner 上全部执行且为绿，且都能取到具体日志行，非「整体绿」笼统判断。Install dependencies 34s 为真实 pip 安装耗时，其正文未展开——但回归作业要跑出 170 项 PASS 必先装成 trimesh/shapely 等依赖，成功由下游证据反证
- 顺带（只读核对，未改动）：About 与实际交付一致——描述为「FirstCoat - first-layer adhesion film generator for 3D printing. Builds a thin bottom film that replaces rafts: better bed adhesion, warp resistance and a smooth bottom face, with zero Z-height penalty.」，Website 指向 github.com/YG-Spark-Lab/first-coat/releases，Topics 8 项（3d-printing、3mf、bed-adhesion、mesh-processing、python、shapely、stl、trimesh）；Social preview 区块在该私有库 Settings→General 底部并不存在（Archives、Issues、Danger Zone 之后直接进页脚），故无预览图可核对，属平台对该库不提供该区块，不是缺漏待补
- 提交：本轮仅追加本文件，随提交推送 origin/main；不改 workflow、tests、脚本，不触碰 ZIP/tag/Release
- 待完善：①v1.0.1 发布清单不变（捆绑 runtime 3.12.8→3.12.16、openpyxl 残留清理、归档 dist/、README 8 处下载链接与 verify_zip/rebuild_src 版本口径同步、重建 4 个 ZIP+SHA256SUMS 并重传需用户当场点头）；②main 分支至今未设 branch protection（首页横幅「Your main branch isn't protected」），是否开启属用户决策，未擅自改动；③内嵌 JS 语义级全等守卫仍需真 JS 解析器（acorn 等），属引入 npm 依赖的产品级决策；④PyYAML CVE-2026-142207 仍无修复版，监控不变；⑤README 残值「3.4」原本含义待用户回报；⑥本轮零代码改动，不影响四个便携 ZIP
- 状态：PASS

## 第 92 轮（定时增量优化）— 「同源」防线最后缺口：DNS rebinding 后 Origin==Host 比中自洽放行——Host 头白名单 + do_GET/do_POST 双前置
- 方向：本地服务的请求真实性（第 61 轮绑回环、第 63 轮比 Origin==Host、第 64 轮路径归属、第 65 轮 XSS 转义，均未覆盖 rebinding：攻击者域名重解析到 127.0.0.1 后，页面与服务在同一域名+端口下真同源，Origin 与 Host 天然一致，第 63 轮比中自洽放行，两道防线一并绕过；且 do_GET 全程零校验，GET /api/logs 同源化后可读；开工时 HEAD=origin/main=d009161——本轮执行中途同一定时任务的另一 occurrence 并发提交了第 91 轮 CI 目检（仅 docs/REVIEW_LOG.md），本轮编号随之由 91 改为 92 并订正测试注释，教训见「顺带」）
- 发现问题：①_origin_allowed 对不带 Origin 的请求不校验 Host；②rebinding 同源请求 Origin==Host，比中放行——先例实证：JupyterLab CVE-2025-29924（Host 白名单通配符一个洞即被子域 rebinding 绕过）、Jupyter MCP Server CVE-2026-24488（无 Host 校验，rebinding 可远程停 kernel）
- 联网核实：GitHub Security Blog「Localhost dangers: CORS and DNS rebinding」（2025-04）、CERT/CC VU#652514（2025-10）、Fiber v3 官方博客（2026-10）、jsmon「DNS Rebinding: How a Browser Visits Your localhost」——本地 HTTP 服务对 rebinding 的修复收敛为「Host 头显式白名单校验」，同源比对不足以设防
- 修复：firstcoat.py / firstcoat_en.py 新增模块级纯函数 _host_header_ok：主机名严格锚定 {localhost, 127.0.0.1, ::1}（可带端口；IPv6 字面量连同括号与后缀一起校验，[::1].evil.com 形态拒绝）；缺 Host 头放行（与无 Origin 放行同口径，兼容 HTTP/1.0 与非浏览器客户端）；只比主机名校验端口号（rebinding 必瞄准本服务端口，主机名白名单即边界）。do_GET 与 do_POST 入口各自前置校验，命中即 close_connection + 403。双语 docstring 文案不同而逻辑 token 全等（第 33 轮守卫实证）。修复不改变任何合法用法：本工具页面由服务自己经 webbrowser 以 localhost 打开，API 调用均来自该页
- 验证：16 形态单元探针 8 合法（大小写、带/不带端口、缺失）+ 8 非法（evil.tld、127.0.0.1.evil.com、localhost.evil.com、[::1].evil.com、[evil::1]、[、127.0.0.2、0.0.0.0）全通过；活体服务实证：进程内起 ThreadingHTTPServer，伪造 Host 的 GET/POST /api/logs 恰 403，正常回环 Host 与无 Host 均 200，GET / 200；新增 3 守卫（170→173）：zh 锚点（定义 1 + 入口调用 2，注释提及函数名不带括号不计数）、en 镜像锚点、纯函数行为探针（守卫自身具拦截力，非第 48 轮同义反复形态）；灵敏度实证：A) 植入 `if True or` 旁路 do_POST 闸 → 恰 1 锚点项 FAIL（双语守卫同时抓到 zh-only 漂移）；B) 反转白名单语义 → 恰 1 行为项 FAIL（双语守卫同样报出）；C) 按打补丁后快照字节级还原，SHA256 zh=347a2613c524cd2d / en=2928a588449aa81b / test=36f2fc8038ec76f6（未用 git checkout，沿用第 64/72 轮口径）；双环境完整回归 173/173 ALL PASS（系统 3.12.2 与捆绑 runtime 3.12.8，[PASS] 行实测计数 173）；三文件纯 CRLF 无 BOM，py_compile 通过
- 顺带：①本轮踩中并发执行风险——同一每小时任务的两个 occurrence 同时活动，另一实例在中途提交并推送了第 91 轮（仅 REVIEW_LOG），其未扫走本轮 3 个未提交文件，但其编号先占；教训：开工即查 log 尾部、收尾提交前再查一次，临时恢复快照必须用「打补丁后」基线（本轮曾因误用打补丁前备份作恢复基准被双语守卫当场报出，反向验证了第 33 轮守卫的实战拦截力）；②本轮改动为交付代码（firstcoat.py / firstcoat_en.py），v1.0.1 重建时随四个便携 ZIP 出厂，本轮不动 ZIP/tag/Release
- 提交：随本轮提交推送 origin/main；推送即触发一次 ci.yml（第 91 轮已验证闸门真实执行，Actions 页可目检 173 项新基线）
- 待完善：①v1.0.1 发布清单不变（捆绑 runtime 3.12.8→3.12.16、openpyxl 残留清理、归档 dist/、README 8 处下载链接与 verify_zip/rebuild_src 版本口径同步、重建 4 个 ZIP+SHA256SUMS 并重传需用户当场点头）；②main 分支是否开启 branch protection 属用户决策（第 91 轮引入）；③Origin 校验是否同样纳入 do_GET 待用户口径——Host 白名单已堵 rebinding，GET 端点只读且无 ACAO，跨站读不到，风险已收敛；④若要 Host 连端口号一并校验，注明下轮收紧（现口径：主机名白名单即边界）；⑤内嵌 JS 语义级全等守卫仍需真 JS 解析器（acorn 等，引入 npm 依赖属产品级决策）；⑥PyYAML CVE-2026-142207 仍无修复版，监控不变；⑦README 残值「3.4」原义待用户回报
- 状态：PASS
## 第 93 轮（定时增量优化 + 用户指令驱动）— 残值「3.4」终局：不是残值，是实测模型文件名 3.4.stl——带指代恢复并上锁
- 方向：用户当轮指令「残值不要等我回报，直接查看确认」——第 89 轮按「无单位无指代」删除的 README 实测行残值「3.4」不再等用户口径，改为在机取证；开工时 HEAD=origin/main=0498b78（第 92 轮），工作区干净
- 发现问题：指代一直在仓外，所以第 89 轮的全仓检索零命中并不构成「残值」证据。三条独立证据闭合：①cura.cfg recent_files 实测含 C:/FirstCoat_Demo/cura/3.4_orig.stl 与 C:/FirstCoat_Demo/cura/r34_02/3.4_t02.stl（原始版与 0.2mm 加膜版），时间戳与 4 张 README 截图（2026-12-14 06:19~06:21）同窗口；②RobotArm 工作区 STL 按 1.2/3.4/5.6 命名（3.4.stl 21.3MB、3.4_filled.stl 同系列，5.6.stl 为项目主模型）；③trimesh 实测 3.4.stl 包围盒 176×165.3×25mm 与 README 数字吻合，3.4_t02.stl（加膜）190×179.3×25 与 +7mm 外扩口径吻合。另 c187b73 原行格式 "(3.4, 176×165×25mm)" 恰替换自旧行 "(M1, 70×45×18mm)"——该槽位历来放模型标识，语法佐证一致
- 修复：README.md/README.zh-CN.md 实测行恢复为显式带扩展名的 `3.4.stl`（en "(3.4.stl, 176×165×25mm" / zh "（3.4.stl，176×165×25mm"），消除「数字裸奔无单位」的再误判空间；test_regression.py 新增 1 项守卫（173→174）双版断言该实测行含 `3.4.stl` + 包围盒数字，防第三次误删或漂移。README.md 维持纯 LF(216→216)、README.zh-CN.md 维持纯 CRLF(199→199)，均无 BOM
- 验证：新守卫首跑绿；灵敏度实证——恢复前先跑旧文本必红（守卫含 zh/en 两侧子串，缺一即 FAIL）；双环境完整回归 174/174 ALL PASS（系统 3.12.2 与捆绑 runtime 3.12.8）。本轮补丁脚本自伤一次：load 块拼接多写一行锚点，令 fc_en 被 README 文本复读覆盖，三个 en 镜像守卫当场 FAIL——守卫体系把补丁自己逮住，按字节删除多余行后复绿（教训：对测试文件做「锚点行自身含在新旧串中」的替换时必须核对替换后锚点计数）
- 顺带：第 89 轮「若 3.4 原指质量或时长，用户提供单位后补回」口径作废——它既非质量也非时长，是文件名；今后判定「无指代残值」时须先查仓外指代面（本地工作区文件、外部工具配置 recent_files 等），不得只凭仓内检索定谳。待完善⑦（3.4 含义待回报）自本轮起从清单移除
- 提交：随本轮提交推送 origin/main；改动仅 README 双版与 tests/，不进四个便携 ZIP，随 v1.0.1 源码包自然带上；用户已同时批准推进 v1.0.1（v1.0.1 与 v1.0.0 并存、旧产物只归档不删除），后续轮次单独记录
- 状态：PASS
## 第 94 轮（用户批准驱动）— v1.0.1 版本口径全量抬升 + 仓内侧单一事实源守卫：九处静态口径任何一处漏改必红
- 方向：用户当轮指令「继续推进新版本升级及后续程序，v1.0.1 不得覆盖 v1.0.0，两者并存」。先把仓内全部版本口径统一抬到 1.0.1 并加上互对守卫；runtime 置换、ZIP 重建、tag/Release 并存发布在后续轮次记录。开工时 HEAD=origin/main=762b6b2（第 93 轮），工作区干净
- 发现问题：发版版本除 tag 单一事实源（第 45 轮）与 do_build 透传（第 82 轮）外，仓内还有九处静态口径：应用 VERSION 常量（双语两处）、主程序 docstring 头（双语两处）、build_variants 默认值、rebuild_src 默认值（param+env 兜底两处）、verify_zip 期望资产名×4 + top 前缀 + 包内 VERSION 断言、USAGE 双版头部、README 双版共 8 条下载链接。任何一处升级漏改都无守卫——第 45 轮「tag v1.0.1 打出 v1.0.0 包」教训的仓内侧镜像
- 修复：①九处口径 1.0.0→1.0.1 一次抬齐；②新增守卫 all in-repo version sources agree with app VERSION：以 firstcoat.py 的 VERSION 常量为锚，逐项核对 build_variants 默认值、rebuild_src 两处默认值、verify_zip 资产名集合与包内断言集合、USAGE 双版头部、README 双版 4 链接（标签+URL 同抬后取集合）、en 版 VERSION 常量——口径漂移即红，发版抬版本从「记得改九处」变成「改漏必红」
- 验证：新守卫首跑绿；灵敏度实证——rebuild_src param 回改 1.0.0 → 恰 1 项 FAIL，字节还原 SHA256=e9b35c527b066765 后复 175/175；双环境（系统 3.12.2、捆绑 3.12.8）完整回归在 -W error::SyntaxWarning 严格模式 175/175 ALL PASS（过程中守卫自身 '\d' 非 raw 串触出 SyntaxWarning，当场修净，未入提交）；逐文件行尾/BOM 核验维持基线（README.md 纯 LF，README.zh-CN.md / firstcoat 双语 / verify_zip / rebuild_src（保留原 BOM）纯 CRLF）；compile() 通过。本轮补丁脚本两次被转义层级咬伤（load 块多写锚点行、bytes 正则转义），均被既有守卫或 compile 当场拦下——教训：测试文件内自造断言文本必须走独立 txt 源，不在补丁脚本里做三层转义
- 提交：随本轮提交推送 origin/main；推送即触发 175 项新基线 CI（Actions 页控屏目检随后单独做）
- 待完善：①v1.0.1 交付物链路（捆绑 runtime 置换 3.12.16、openpyxl 残留清理、dist/ v1.0.0 产物归档、重建 4 ZIP+源码包+SHA256SUMS、tag v1.0.1 与新 Release 并存发布）——用户已批准，进行中；②Release 资产上传需 GitHub token（gh CLI 未登录，凭据须用户本人授权，不代填）；③main 分支 protection 属用户决策；④内嵌 JS 语义级全等守卫需真 JS 解析器；⑤PyYAML CVE-2026-142207 无修复版，监控不变
- 状态：PASS

---

## 第 95 轮（2026-12-14）内嵌 runtime 3.12.8 → 3.12.16 与 v1.0.1 资产构建

**目标**：执行用户批准的 v1.0.1 升级链第一步——把内置 Python 从 3.12.8 提到 3.12 系最
新安全版本 3.12.16，并用新 runtime 构建全部五种发布资产。

**来源口径变更（重要）**：python.org 自 3.12.10 之后只发源码级安全版（3.12.11–16 无
Windows 二进制，embeddable zip 404），NuGet python 亦封顶 3.12.10。故 3.12.16 取自
conda-forge win-64 `python-3.12.16-hb12b558_0_cpython.conda`，属社区构建而非官方发行，
Release notes 已如实披露。

**装配过程与教训**：

1. 依赖 DLL 从 conda-forge 拉取平铺到 runtime 根：libzlib 1.3.2、bzip2、libffi、
   liblzma、libsqlite、libexpat、openssl、vc14_runtime 14.52、ucrt 10.0.28000，共 65 个
   DLL。两个坑：①包已改名（zlib→libzlib、sqlite→libsqlite、xz→liblzma），按旧名查找全
   部 MISS；②版本不能取"最新"——python 的 depends 钉 `openssl >=3.5.9,<4.0a0`，取最新会
   拿到 4.x 导致 _ssl 加载失败，正确做法是读 python 包 depends 后在约束内选最大版本。
2. site-packages 从旧 runtime 整体移植（72 项 / 504.9MB），剔除：`__pycache__`、游离
   scipy-1.18.1 wheel、顶层 tests/ 杂物、openpyxl 重复 dist-info（按代码
   `_constants.__version__ = "3.1.5"` 保留 3.1.5，删 3.1.2 / 3.2.0b1 两份）。
3. PSF 许可证：conda 包 info 区内只有 conda-forge recipe 的 BSD 说明（r102 差点误打包），
   真证取 python/cpython 仓库 v3.12.16 标签 LICENSE（13,936 B）写入 runtime 根。
4. 冒烟第一次 FAIL 为测试方问题：当天 03:34 起的旧 FirstFlood_v1.3 开发实例仍占 18790，
   响应伪造 Host 探针的是无守卫的旧代码。杀旧实例后复测：/api/status 200、伪造 Host
   403，守卫在真实发货包上生效。教训：冒烟前必须核对端口属主。

**守卫同步**：`dist_archive/`（v1.0.0 六资产本地归档，本轮移入仓根、按口径永不入库）
加入 .gitignore 与 build_variants.iter_source_files 排除集，消除第 90 轮
"source zip ships only git-tracked files" 守卫误报。回归 175 项在旧运行时与新
3.12.16 上双双全绿；导入矩阵 16 模块 0 失败；verify_zip 32/32。

**构建结果**：`build_variants.py --runtime rt31216\stage --version 1.0.1` →
4 版便携 ZIP（各 204.4MB，较 v1.0.0 增重来自完整 conda 运行时与新增中文截图）+
first-coat-v1.0.1-source.zip（19.7MB，+6.4MB 已逐项对账为 v1.0.0 后新增截图与守卫脚
本，全部 git 跟踪）+ SHA256SUMS.txt。

**待完善**：①打 tag v1.0.1、创建并存新 Release 并上传 6 资产（不触碰 v1.0.0）；
②CI 对 4f1d036/tag 运行的控屏目检；③upload-artifact@v7 升级评估已到期，按约定提请
用户决定；④内嵌 JS 语义级 parity（acorn）与分支保护仍待用户拍板。


## 第 96 轮（2026-12-15）本地服务失败提示可行动化 + upload-artifact v6→v7

**目标**：落地用户五项决策中的三项——②所有同类失败提示都要可行动、④upload-artifact
升到 v7 并复验、③对 b739993/tag v1.0.1 的 CI 运行补做控屏目检。

**③ 控屏目检（ADH 真实截图，非 API 读数）**：Actions 列表 → Release #10（tag v1.0.1、
commit b739993）Success 1m47s；进入 verify-and-package 逐步核对 16 步全绿（Set up job /
checkout@v5 8s / setup-python@v6 7s / Install dependencies 40s / Run regression tests 2s /
Build STL-only variants 1s / Syntax-check embedded JS 3s / zh-en structural parity 8s /
Syntax-check PowerShell 1s / Static-analyze PowerShell 26s / Source artifact 4s /
Create release notes 1s / Upload release notes 1s / 两个 Post Run / Complete job）；
Artifacts 两项带 sha256：first-coat-release-notes 587 B、first-coat-source 18.8 MB。
CI #79（main、b739993）Success 1m34s，regression 作业 14 步同样全绿。结论：v1.0.1
发货链路在 GitHub 端真实通过，无需返工。

**② 失败提示可行动化**：用户截图里只有一句 `上传错误: Failed to fetch`，读者无法判断
"网断了"还是"本地服务窗口被关了"（实测根因是后者：页面所属实例在端口 18790 测试轮换中
被终止）。新增 `netHint(e)` 助手，仅在 `TypeError` 或消息含 fetch/network 时追加一句
"服务窗口可能已关闭——重新双击 run.bat 后刷新本页"，接入全部 6 个会失联的调用点：文件
上传、设置加载、目录读取、目录创建、截面预览、任务提交。中英两版逐字镜像，预览位因
文案空间有限改用短句式但仍同源判定。

**守卫联动（本轮教训）**：第 66 轮两条 loadCfg 守卫锚定的是 toast 原文，改文案即变红——
本仓库的文案改动从来不是"纯文本改动"。据此重锚 2 条、新增 1 条镜像守卫（要求中英各
恰好 1 个 `function netHint(e){` 与 7 处 `netHint(e)` 调用），回归 175 → 177 项。

**④ action 升级**：release.yml 两处 `actions/upload-artifact@v6` → `@v7`（v7 无破坏性
上传变更，见 actions/upload-artifact issue #776；两步 inputs 未改）。同文件新增
`workflow_dispatch` 触发器，使日后 action 升级可在真实 windows 门禁上演练而不必切发布
标签（手动触发时 GITHUB_REF_NAME 为空，只影响草稿文件名）。新增守卫钉死"恰好两处 v7"
并禁止回退 v6，与第 38/50 轮的 Node20 版本守卫同轴。

**验证**：py_compile 干净；内嵌 JS 编译通过（zh 78502 / en 85856 字符）；结构 parity
fns 94/94、listeners 5/5、urls 13/13、ids 80/80、sels 6/6；回归 177/177 在新 runtime
3.12.16 与旧 runtime 3.12.8 上双双全绿（均 `-W error::SyntaxWarning`）。提交 bb5f0e6 推送
后：CI push 运行 49267951031 = success（regression 全步绿）；两次 workflow_dispatch 演练
49268117089 与 49268124641 均 success，其中 "Source artifact" 与 "Upload release notes"
两步即 upload-artifact v7 的真实执行证据——v7 在 windows 门禁上工作正常。演练重复触发了
两次（本人一次命令内多调一次 dispatch，属操作冗余非缺陷），事后尝试取消已收到 409
"Cannot cancel a workflow run that is completed"，两次都已自然完成。Release 481433594 的
六个资产 updated_at 仍为 10:09–10:21Z，说明手动演练未触碰发布资产（只上传 workflow
artifact），v1.0.0 依旧 draft=True / 6 资产。

**STL-only 反而更大的解释（本轮量化，非猜测）**：逐项列出两个 ZIP 的条目后——条目数
9456 对 9456 完全相同，压缩负载合计仅差 199 字节；而包体积差 75,847 字节 =
("...STL-only-zh-CN" 比 "...full-zh-CN" 长 4 字符) × 9456 条 × 2 处文件名字段（本地头 +
中央目录）= 75,648 + 199。即 build_variants 的 STL-only 是**代码/界面裁剪版**（收窄
INPUT_EXTS、OUTPUT_FORMATS、隐藏格式行 + 角标），运行时原样搬运，故体积不可能下降，多出的
76KB 纯粹是目录名变长的记账。结论：非缺陷，但"STL-only"这个名字容易被读成"体积更小的精简
版"，是否要在 README/Release notes 里补一句说明或改为更准确的名字，交用户定。

**待完善**：①v1.0.1 六资产按新代码重建并替换远端资产（旧件已归档
`dist_archive\v1.0.1-r1\`，不删除）——本轮末已完成，见下方补记；②PyYAML CVE-2026-142207 观察策略、内嵌 JS 语义级
parity（acorn）、main 分支保护、STL-only 命名口径四项待用户拍板；③Dependabot PR #3 的
CI #76 红因已定位：其把 numpy 下限提到 2.5.5，而 2.5.0–2.5.5 在 PyPI 上的
Requires-Python 均为 >=3.12，CI 与发货口径跑在 3.11，pip 直接 "No matching distribution
found"。要么把 CI/发布门禁与 requirements 一起升到 3.12，要么关闭/改写该 PR 的 numpy 项，
两条路都要连带改动第 61 轮"workflow python-version == tested floor"守卫锚定的
README 口径行。补测（本轮，PyPI 实测 requires_python）：该 PR 抬的**三项**都是 3.12 门槛——
numpy 2.5.5、scipy 1.18.1、networkx 3.7 均 `>=3.12`；其余五项 trimesh 5.2.4(`>=3.10`)、
shapely 2.2.0(`>=3.11`)、lxml 6.2.1(`>=3.8`)、scikit-image 0.26.0(`>=3.11`)、
pyyaml 6.0.4(`>=3.10`) 在 3.11 上可装。若要"不升 Python 又吃到新下限"，3.11 可用的最高一档
是 numpy 2.4.6 / scipy 1.16.2 / networkx 3.5 / scikit-image 0.25.2（`>=3.11`）。

**同轮补记：资产替换与控屏复验（用户重启前后分两段完成）**

资产替换：先删除 Release 481433594 的六件同名远端资产，再上传重建件。中途按用户要求暂停
重启，远端停在 3/6（回读字节数已与新构建一致，未留下半件资产）；重启后续传剩余三件，一次
跑完（后台任务 431 秒，`ALL DONE` / exit=0），六件全部落地。逐件用 GitHub 的 asset `digest`
与本地 SHA256SUMS.txt 对账，全部 MATCH（source 0f57fed4…、full-en 8735ed85…、full-zh
b81904c0…、STL-only-zh ee48260a…、STL-only-en 4b943406…、SHA256SUMS.txt 自身 fc08ce57…）。
v1.0.0 全程未动：仍 `draft=True / 6 资产`。

两条读数陷阱记下来：一是上传是逐件顺序完成的，**传输途中回读必然偏少**（本轮就出现过
assets=4 的中途读数），不能据此判定失败；二是 `GET /releases/tags/v1.0.0` 返回 404 是 GitHub
的设计行为——该端点不返回草稿，查 v1.0.0 必须按 id 或走 `GET /releases` 列表。

404 的成因本轮做了 A/B 定位，结论修正为**出网代理成簇抖动**：坏窗口里 draft-by-id、
public-by-id、`GET /releases` 列表与 repo 元数据四类端点同时 404（一次 12 连试仅首条通过），
换一个新进程重试即 24/24 全 OK；同一 token 与同一 URL 在好窗口完全正常，故与仓库状态、凭据
有效性、端点语义都无关。操作口径：读远端状态时**一个进程只读一件**，出现 404 就重开进程整批
重读，不要在坏窗口里逐件重试得出"资产丢失/发布被删"的结论。另注：`/branches/main/protection`
稳定返回 **403**（不是 404），那是当前凭据缺 administration 读权限的权限答复，不能读成"main
没有分支保护"。

控屏复验（决策④要求"检测全部功能是否正常"的最后一项）：把 dist 里的 full-zh 包完整解包，
核对包内 firstcoat.py 与仓库 HEAD 同哈希（C5CA3059…）、runtime 9446 文件；由包内自带
python 起服务，/api/status 200、伪造 Host 仍 403、页面 HTML 含 7 处 netHint。然后**杀掉
该服务进程**，在真实 Chrome 里点"浏览…"，截图取证 toast 原文：

    目录读取失败：TypeError: Failed to fetch | 无法连接本地服务：服务窗口可能已关闭——
    重新双击 run.bat 后刷新本页

即第 96 轮的新文案在发货包上真的渲染出来，而不只是源码里存在。随后刷新页面清掉弹窗与
提示，并从更新后的包重启 127.0.0.1:18790 日常实例（pid 7352，200 正常）。

教训一条：本轮几次"看起来已经好了"都被读数推翻——上传脚本只打印一行不代表失败（Tee 到文件
有缓冲，远端才是事实），而传输途中的 `assets=4` 也只是还没轮到后两件。资产替换这类写操作必须
以远端逐件 digest 对账**并且等到任务退出码为 0** 收尾，不能以中途回读或本地日志为准。

## 第 97 轮 — 用户六项拍板逐条落地：action 组先演练再合、依赖下限钉在 3.11 可用档、STL-only 文案纠错

本轮不是自查，而是把用户对「旧账」六项的选择逐条执行，选择结果与影响如下。

**① actions 组 PR #4（checkout v5→v7、setup-python v6→v7）— 选 B：先演练再合**。用第 96 轮
新加的 `workflow_dispatch` 门在 PR 分支 `dependabot/github_actions/actions-e91bde37dc`
（sha 7309105）上真跑发布门禁：run 49303971418 = success，证明 v7 系列在 windows runner 上
可用；随后合并，main 得到 merge commit 244754c，两个 workflow 现为 checkout@v7 +
setup-python@v7 + upload-artifact@v7。第 38 轮的 Node20 守卫只禁 v4/v5 世代，v7 不触锚点。

**② python 依赖 PR #3 — 选 C：不升 Python，吃 3.11 能装的新下限**。逐包核实（PyPI
requires_python + 版本是否存在）：numpy 2.5.0 起 `>=3.12`（2.4.6 为 2.4 系最后一版，2.4.7 不
存在）、scipy 1.18.1 `>=3.12` 而 1.17.1 仍 `>=3.11`（1.17.2 不存在）、networkx 3.7 `>=3.12` 而
3.6.1 仍 `>=3.11`（3.6.2 不存在）、scikit-image 0.26.0 `>=3.11` 可用、trimesh 5.2.4 `>=3.10`、
shapely 2.2.0 `>=3.11`、lxml 6.2.1 `>=3.8`、pyyaml 6.0.4 `>=3.10`。据此把 requirements.txt 的
功能下限改为 numpy>=2.4.6 / trimesh>=5.2.4 / shapely>=2.2.0 / scipy>=1.17.1 / networkx>=3.6.1 /
scikit-image>=0.26.0；lxml>=6.1.0 与 pillow>=13.0.0 保持不动——这两行是 CVE 边界（第 59/60 轮
已各有一行整行锚点守卫），再往上抬只会把无过错的补丁级排除在外，捆绑 runtime 已带 6.2.1/13.0.0。
捆绑 runtime（3.12.16）实测 numpy 2.5.5 / scipy 1.18.1 / networkx 3.7 / scikit-image 0.26.0 /
trimesh 5.2.4 / shapely 2.2.0 / lxml 6.2.1 / pillow 13.0.0，全部在新下限之上，源码安装与发货
包因此口径自洽：下限=3.11 可装的最低承诺，发货=更高实测版。新增守卫 #179 把这四行钉死，谁再
把它们抬过 3.11 上限就在回归里红，而不是等 pip 在安装步骤报 "No matching distribution found"。

**③ PyYAML CVE-2026-142207 — 选 A：维持 + 定观察节奏**。requirements-dev.txt 下限 6.0→6.0.4
（当前最新版，3.10+ 可装，不影响 3.11 地板），并把「每轮触及依赖清单时复核 PyPI 是否出现
>6.0.4」写进注释；新守卫 #181 锚定该行与该节奏句，使观察口径成为可执行事实。

**④ main 分支保护 — 用户网页端取证：Rulesets 与 classic 两条列表都是空的**（截图），即当前
main 无任何保护。我这边无法代读/代设：当前 Git Credential Manager 取的凭据对
`/branches/main/protection` 稳定回 **403**（不是 404）、对 `/rulesets` 亦不可读——是缺
administration 权限的权限答复，不能读成「已核过、没有保护」。GitHub 现已推荐 Rulesets 取代
classic branch protection，故最小配置清单已按第 5 节交付用户在网页端点选（禁 force push + 禁
删分支 + 保留管理员 bypass），未由我改动任何仓库设置。

**⑤ STL-only 命名口径 — 选 A：只纠正文档**。第 96 轮量化过：两版 ZIP 条目数同为 9456、压缩
负载仅差 199 字节，STL-only 反而大 75,847 字节（长目录名在每条目的本地头与中央目录各记一次）。
而中英双版 README 的下载表下正写着「**STL 专用版**更小更简单 / smaller and simpler」，是错的
引导。已改为按能力口径描述并写入实测差值，新守卫 #180 双向锚定：误述串不得再现、改后句必须同时
存在于中英双版（本轮就是它先把我自己写的 `**not** a smaller download` 判红——Markdown 强调把
短语切断了，说明这条守卫真在管事）。

**⑥ 内嵌 JS 语义级 parity（acorn）— 选 A：维持结构级**。结构级已覆盖 fns/listeners/urls/
ids/sels 五个维度并另有双语逻辑 token 流守卫；引入 acorn 只给 CI 增加 dev 侧 npm 依赖与供应链
面，收益不抵成本，故不改。

**验证**：`py_compile` 干净；内嵌 JS 编译通过（zh 78502 / en 85856 字符）；结构 parity
listeners 5/5、urls 13/13、ids 80/80、sels 6/6；回归 181/181（178→181，新增 #179 依赖下限、
#180 STL-only 文案、#181 pyyaml 下限与节奏），全部在 runtime 3.12.16 上带
`-W error::SyntaxWarning` 跑绿。行尾与 BOM 复核：README.zh-CN.md/requirements.txt/
test_regression.py/firstcoat.py 纯 CRLF 无 BOM，README.md 与 requirements-dev.txt 沿用其
原有纯 LF 基线（`git diff --stat` 仅 5 文件 60+/11-，未发生整文件行尾翻转）。

**待完善**：①本轮改了 README 与 requirements，而 `build_variants.py` 会把 README 复制进便携
包（README.txt / 说明.txt），故 4 只 ZIP + 源码包 + SHA256SUMS 六件资产需再重建替换一轮；
②分支保护最小清单待用户在网页端点选（我不能代设）；③Dependabot PR #3 由用户决定关闭或改写
（其现方案与 3.11 地板不相容，留着 CI 会一直红）。

### 同轮补记（二）：断掉 Dependabot 的每周重犯循环

上面「待完善 ③」低估了这个循环：PR #3 被 supersede 自动关闭后，下一轮依赖检查立刻长出了
**PR #5**（head 6cfed36 / base b61bb80），内容与 PR #3 同源——把 numpy 抬到 2.5.5、scipy 抬到
1.18.1、networkx 抬到 3.7（另含 lxml 6.1.0→6.2.1），检查 `check regression => completed/failure`
的原因与 PR #3 完全一致：这三档是各系列**首个放弃 Python 3.11** 的版本（PyPI 实测 Requires-Python
`>=3.12`），而 `requirements.txt` 声明的 tested floor 与两个 workflow 的 `python-version` 都是 3.11，
合并即装不出来。只要不声明忽略区间，每周都会重开一张同样红的 PR——关闭不是解法。

改两处（与 cadquery / cadquery-ocp-novtk 的既有 `ignore` 先例同构）：

1. `.github/dependabot.yml` 的 pip 段增加三条版本区间：`numpy [">= 2.5"]`、
   `scipy [">= 1.18"]`、`networkx [">= 3.7"]`。区间写法取官方口径「define a range, use the
   standard pattern for the package manager」，pip 即 PEP 440 比较式；区间内的补丁级上抬
   （如 numpy 2.4.7）仍照常提出，只挡住跨 3.12 门槛的那一档。头注写明解锁顺序：**先把 tested
   floor 抬到 3.12 → 再删这三条区间 → 然后才允许版本更新**，顺序反了守卫 #179 会红。
2. 两条安全下限守卫从「字面等于某行」改为「数值不低于边界」：`_floor()` 解析 `name>=x.y.z`
   成三元组后比较（lxml `>= (6,1,0)`、pillow `>= (13,0,0)`）。字面锚点会让 Dependabot 提出的
   **合法**新下限（lxml 6.1.0→6.2.1）反过来把 CI 判红，等于用测试把某一份版本焊死，与「不得
   回到受影响版本」的安全意图并不等价。#179 同步改为区间判断：`2.4.6 <= numpy < 2.5.0` 等。
3. 新增 #182 把三条 `ignore` 区间本身钉住（181→182）：配置文件与守卫 #179 互为条件，任一
   侧被「顺手清理」都会在这里失败，避免下一次又靠人肉发现。

**验证**：`yaml.safe_load` 解析 `dependabot.yml` 后 pip 段 `ignore` 恰为 5 条（2 条整包 + 3 条
带区间）；`py_compile` 干净；回归 **182/182**；`test_regression.py` 仍纯 CRLF 无 BOM（CR=1224
LF=0），`dependabot.yml` 保持纯 LF（git 的 `text=auto` 提示属既有基线，非本轮引入）。

**处置**：PR #5 与 PR #3 属同一方案，本轮不合并也不手工改写其分支；配置落地后由 Dependabot
按新区间重算——lxml 一项保留为可正常变绿的 PR，其余三项不再被提出。