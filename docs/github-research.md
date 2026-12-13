# GitHub 同类仓库调研报告 & FirstCoat 建仓建议

> **存档说明**：本文为建仓前的调研与计划存档。文中出现的 v1.3.0 为本地预研版本号，firstflood 为项目旧代号；GitHub 上实际发布的版本为 **v1.0.0**（仓库 YG-Spark-Lab/first-coat），主程序文件名为 `firstcoat.py`。下文计划细节以实际仓库为准。

> 调研时间：2026-12-12 ｜ 样本：5,139 个去重仓库（元数据）+ 9 个高星代表仓库（深度抽样）
> 数据源：GitHub Search API（24 组查询：3d-printing / stl / slicer / mesh-processing / bed-adhesion / raft / brim / cura plugin 等）

---

## 一、大盘统计（5,139 仓库）

| 维度 | 数据 |
|---|---|
| 主语言 | Python 29.3%、C++ 16.7%、Jupyter Notebook 3.1%、JavaScript 2.7% |
| Star 分层 | <10 ⭐ 占 81.6%；10-100 占 16%；100-1000 占 2.1%；>1000 占 0.3% |
| 近 6 个月活跃 | 48.5% |
| 许可证 | 29.6% 无许可证；MIT 31.9%、GPL 系 13.7%、AGPL 6.9%、LGPL 4.9%、BSD 4.2% |

**关键结论**：这个领域 8 成仓库是小型项目；头部工具（Cura/OrcaSlicer/FreeCAD/MeshLab）全部带完整工程化设施。**许可证建议选 MIT**——3D 打印工具圈最主流（text-to-cad、pmp-library 都是 MIT），对单人项目最友好。

## 二、代表仓库深度抽样（9 个）

样本：FreeCAD(36k⭐)、text-to-cad(28k⭐)、OrcaSlicer(16k⭐)、Cura(7k⭐)、MeshLab(5.9k⭐)、bambuddy(3.5k⭐)、mayo(2.3k⭐)、icraft(1.5k⭐)、pmp-library(1.5k⭐)

### 1. 目录结构惯例（抽样命中率）

| 文件/目录 | 命中率 | 说明 |
|---|---|---|
| README.md | 9/9 | 必备，首屏放效果对比图 + 一键下载链接 |
| LICENSE | 9/9 | 必备 |
| .gitignore | 9/9 | 必备 |
| .github/ | 8/9 | ISSUE_TEMPLATE + PULL_REQUEST_TEMPLATE + workflows |
| CONTRIBUTING.md | 6/9 | 贡献指南 |
| SECURITY.md | 3/9 | 头部项目才有 |
| CHANGELOG.md | 2/9 | 有 Release 的项目建议加 |
| tests/ | 7/9 | 测试 |

### 2. Release 与打包惯例

- **8/9 有 GitHub Releases**，其中 7/9 附二进制资产
- **Tag 命名**：`vX.Y.Z` 主流（text-to-cad `v0.11.25`、bambuddy `v1.4.1b1`、mayo `v0.10.0`）；大型项目加日期（FreeCAD `weekly-2026.12.09`）
- **资产命名**：`{项目名}-{版本}-{平台}.{扩展名}`，例：`OrcaSlicer-Linux-flatpak_nightly_x86_64.flatpak`、`UltiMaker-Cura-5.14.1-macos-ARM64.dmg`
- **资产类型**：Windows 便携 zip / 安装包 exe、Linux AppImage/tar.gz、macOS dmg/pkg、源码 tar.gz、校验文件 `.sha256` / `.asc`
- **nightly + stable 双通道**：OrcaSlicer/FreeCAD 都有 nightly 构建

### 3. Commit 规范

主流是 **Conventional Commits 变体**：

```
Scope: 动词开头的描述 (#PR号)          ← FreeCAD/Cura/OrcaSlicer 风格
type(scope): description              ← bambuddy/mayo 风格
docs: update releaseNote              ← icraft 风格
```

- 常见 type：`feat` / `fix` / `docs` / `refactor` / `test` / `ci`
- 常见 scope：模块名（`CAM:`、`Measure:`、`Tests:`、`CI:`）
- 频率：活跃项目每天数次到数十次，PR 合并自动生成 merge commit

### 4. 文件格式

- Python 工具：`pyproject.toml` 或 `setup.py` + `requirements.txt`（2/9 头部样本用，小型项目常省略）
- C++ 工具：CMakeLists.txt 为主
- 文档：README 双语（`README.md` + `README.zh-CN.md`，icraft 模式）

---

## 三、FirstCoat 建仓可执行清单

### 仓库基本信息

- **仓库名**：`first-coat`（已核验 GitHub 无同名仓库）
- **描述**：`First-layer adhesion film generator for 3D printing — adds a thin membrane to your model's first layer for better bed adhesion. STL / 3MF / OBJ / PLY...`
- **Topics**：`3d-printing` `stl` `3mf` `bed-adhesion` `mesh-processing` `python` `trimesh` `shapely`
- **许可证**：MIT

### 目录结构

```
first-coat/
├── firstcoat.py              # 主程序（单文件，内置 HTTP 服务 + 内嵌页面）
├── README.md                 # 英文为主，首屏：效果对比图 + 下载链接 + 用法
├── README.zh-CN.md           # 中文版
├── LICENSE                   # MIT
├── .gitignore                # 见下
├── requirements.txt          # 内置 runtime 的依赖清单（trimesh/shapely/manifold3d/openpyxl...）
├── .github/
│   ├── ISSUE_TEMPLATE/
│   │   ├── bug_report.md     # 复现步骤/模型文件/日志
│   │   └── feature_request.md
│   ├── PULL_REQUEST_TEMPLATE.md
│   └── workflows/
│       └── release.yml       #打 tag 自动构建便携 ZIP 并发布 Release
├── tests/
│   └── test_regression.py    # 现有回归基线（film_area=20283.4 / 39 regions / 115168 面 / 174.6 cm³）
├── docs/
│   └── screenshots/          # 页面截图、薄膜效果对比
└── dist/                     # 便携 ZIP 构建输出（不入库，Release asset 上传用）
```

### .gitignore

```
__pycache__/
*.pyc
runtime/                  # 内置 runtime 不入库，CI 构建时打入 ZIP（约 85MB，超 GitHub 单文件友好限制）
firstcoat_settings.json   # 本机运行记忆
out/
*.stl
*.3mf
```

> 注意：`runtime/` 不入库——85MB 的 Python runtime 会让仓库膨胀。两种惯例：
> ① CI 构建时下载嵌入式 Python + pip install 依赖，打进 Release ZIP（推荐，Cura/bambuddy 模式）
> ② 如果坚持用户开箱即用，可用 Git LFS 存 runtime（不推荐，LFS 流量有限额）

### Commit 规范（建议 Adopt）

```
feat: 输出文件名格式自定义
fix: 批量模式下单文件 output_dir 不生效
refactor: 并行并集分桶
docs: README 补充效果对比图
```

- 中文描述可以，type 用英文（feat/fix/docs/refactor/test/chore）
- 每次功能完成后即提交，一天多次；大功能拆 PR

### Release 策略

- **Tag**：`v1.3.0`（语义化版本）
- **Release 资产**：
  - `FirstCoat-v1.3.0-win64-portable.zip`（便携版，内置 runtime）
  - `FirstCoat-v1.3.0-source.zip`（源码）
  - `SHA256SUMS.txt`（校验和，头部项目惯例）
- **Release Notes**：功能列表 + 截图 + 已知问题
- 后续可加 nightly 通道（GitHub Actions 每日构建）

### 建仓执行步骤（待你确认后执行）

1. 用你的 GitHub 账号（YG-Spark-Lab）创建 `first-coat` 仓库（Private 先开发，发布时转 Public）
2. 初始化：README（中英）、LICENSE、.gitignore、.github 模板
3. 迁入 `firstcoat.py`（当前 firstflood.py 改名）+ `tests/` + `requirements.txt`
4. 首次 commit：`chore: initial import from local v1.3`
5. 打 tag `v1.3.0`，发布首个 Release（便携 ZIP 作为 asset）
6. 仓库设置：Topics、描述、首页构建按钮

---

*调研原始数据（5139 仓库元数据 + 12 个抽样深挖 JSON）留档于作者本地*
