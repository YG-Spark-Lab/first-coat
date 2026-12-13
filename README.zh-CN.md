<p align="center">
  <img src="assets/banner.png" alt="FirstCoat — 首层附着膜生成器" width="900">
</p>

<p align="center">
  <strong>FirstCoat — 首层附着膜生成器</strong><br>
  在模型底面自动生成一层薄薄的附着膜，替代筏层：底面光滑、Z 向零增加、抗翘曲、支撑不倒。
</p>

<p align="center">
  <a href="README.zh-CN.md">🇨🇳 中文</a> · <a href="README.md">🇺🇸 English</a> ·
  <a href="docs/USAGE.zh-CN.md">📖 详细说明书</a> ·
  <a href="docs/DESIGN.zh-CN.md">💡 设计思路</a>
</p>

---

## 我为什么做这个项目

我是一个 3D 打印爱好者，也是个编程新手。

刚接触打印机的时候，我怎么调参数都打不好 ABS——无论怎么调，打印件都会翘曲；尤其是带支撑的件，材料收缩会把支撑拉倒。我研究了很久，都没有找到好的解决办法。

<p align="center">
  <img src="docs/images/concept_warping_zh-CN.png" alt="翘曲与支撑倒塌示意" width="600"><br>
  <sub>概念示意图：ABS 收缩导致底部翘曲，支撑被拉倒</sub>
</p>

最后我用了一个"笨办法"：在整个模型下方加一个厚厚的筏层（raft）打印。它确实解决了附着问题，但缺点很明显：

- 筏层很难完整剥离；
- 即使剥下来，模型底面也会变得粗糙、不美观；
- 如果没剥干净，整个模型在 Z 轴方向会偏高。

这个方法我用了很久。直到有一天我突然想到：**既然筏层能解决附着，为什么不直接用一层"首层附着膜"替代它？**

于是有了 FirstCoat（"第一层涂层"）——它把我和无数打印同行试错几个月的经验，固化成了一个工具。

<p align="center">
  <img src="docs/images/concept_raft_pain_zh-CN.png" alt="筏层痛点示意" width="600"><br>
  <sub>概念示意图：厚筏层难以剥离，底面粗糙，残留还会让模型 Z 向偏高</sub>
</p>

### 首层附着膜比筏层好在哪

1. **薄**：默认只有 0.1mm，Z 向高度精准零增加；
2. **抗翘曲**：受力时膜可以对称地向四周拉扯，模型不容易偏移、不容易翘曲；
3. **护支撑**：支撑下方有膜承接，材料不容易倒塌；
4. **底面光滑**：膜与模型是一个整体，无需剥离，底面保持光滑。

<p align="center">
  <img src="docs/images/concept_film_principle_zh-CN.png" alt="首层附着膜原理示意" width="600"><br>
  <sub>概念示意图：薄膜在模型底面下方，受力时对称拉扯，底面保持光滑、高度精准</sub>
</p>

## 效果对比

左：原始模型的首层投影（蓝）。右：叠加附着膜后的首层（绿色为膜区域）。

<p align="center">
  <img src="docs/screenshots/zh-CN_04_preview_layers_off.png" alt="加膜前" width="420">
  <img src="docs/screenshots/zh-CN_03_preview_layers.png" alt="加膜后" width="420"><br>
  <sub>首层预览：上为仅模型投影，下为叠加附着膜（四图层全开）</sub>
</p>

生成后的模型可以直接拖进 Cura / PrusaSlicer / Bambu Studio 等切片软件：首层沿整片膜的轮廓走一圈再填充内部，附着行为与筏层一致，但没有筏层的任何缺点。

## 切片软件实测（Cura 5.13）

同一模型（M1，70×45×18mm）加膜前后的首层切片对比：

以下截图均为 Cura 5.13 分层视图第 1 层（0.2mm 层高，官方 Fast - 0.2mm 配置）实测：

| 原始模型 | FirstCoat 加膜后 |
|---|---|
| <img src="docs/images/slicer_firstlayer_original_zh-CN.png" width="440"> | <img src="docs/images/slicer_firstlayer_filled_zh-CN.png" width="440"> |
| 首层仅覆盖模型底面（70×45mm） | 首层覆盖整片附着膜（84×59mm，外扩 7mm） |
| 约 55 分钟 / 12g / 4.50m 耗材 | 约 55 分钟 / 12g / 4.50m 耗材（膜仅增加约 0.5g） |

近距离特写（Cura 软件层缩放，第 1 层）：

| 原始模型首层 | 加膜后首层 |
|---|---|
| <img src="docs/images/slicer_firstlayer_original_closeup_zh-CN.png" width="440"> | <img src="docs/images/slicer_firstlayer_filled_closeup_zh-CN.png" width="440"> |
| 黄色首层填充只到模型轮廓，孔洞无覆盖 | 黄色首层填充覆盖整片膜，孔洞被膜填实，外圈青色为膜轮廓 |

注意 Z 向尺寸都是 18.0mm——膜只有 0.1mm 且位于模型底面之内，**Z 向高度零增加**。

## 特性

- **13 种输入格式**：STL / 3MF / OBJ / PLY / GLTF / GLB / OFF / DAE / BINVOX / STEP / IGES
- **7 种输出格式**：STL / 3MF / OBJ / PLY / GLTF / OFF / DAE
- **首层预览**：模型投影 / 薄膜 / 底层截面 / 孔洞四个图层可独立开关，实时显示面积统计
- **两种轮廓模式**：凸包全覆盖 / 沿边缘等距外扩
- **填充孔洞**：整片覆盖或环形膜，可跳过指定大小的孔（保护螺丝孔）
- **布尔并集**：膜与模型合并为单个 Body（manifold3d 引擎）
- **批处理**：一次处理多个文件，每个文件可单独覆盖参数
- **拼图式文件名**：11 个占位符自由拼接输出文件名
- **仅格式转换模式**：不生成膜，只做格式转换
- **打印朝向预设**：无旋转 / 翻转 180° / 绕 X·Y 轴 ±90°
- **批量汇总表**：参数、面积、耗时一表汇总，可导出 XLSX
- **记忆 & 配置**：参数记忆、配置导出/导入
- **便携版**：内置 Python runtime，解压双击即用

## 界面截图

<p align="center">
  <img src="docs/screenshots/zh-CN_02_files_loaded.png" alt="主界面" width="900">
</p>

<p align="center">
  <img src="docs/screenshots/zh-CN_09_filename_builder.png" alt="拼图式文件名" width="600">
  <img src="docs/screenshots/zh-CN_10_batch_summary.png" alt="批量汇总表" width="600">
</p>

更多截图见 [docs/screenshots/](docs/screenshots/)。

## 工作原理

```
加载模型 → 底面截面提取（三角面投影并集）→ 外扩轮廓（凸包/沿边）
→ 薄膜挤出 → 布尔并集（单 Body）→ 导出
```

底层技术：trimesh（网格）+ shapely（多边形）+ manifold3d（布尔引擎）。详见[技术实现简介](docs/USAGE.zh-CN.md#17-技术实现简介how-it-works)。

## 支持的格式

| 方向 | 格式 |
|---|---|
| 输入 | STL / 3MF / OBJ / PLY / GLTF / GLB / OFF / DAE / BINVOX / STEP / IGES |
| 输出 | STL / 3MF / OBJ / PLY / GLTF / OFF / DAE |

说明：STEP/IGES 为 CAD 实体格式，内部以 0.1mm 直线偏差网格化；BINVOX 为体素重建，有半个体素以内的固有量化误差。

## 下载

| | 完整版（13 种输入格式） | STL 专用版（只收 STL） |
|---|---|---|
| **🇨🇳 中文** | [FirstCoat-v1.0.0-win64-full-zh-CN.zip](releases/latest) | [FirstCoat-v1.0.0-win64-STL-only-zh-CN.zip](releases/latest) |
| **🇺🇸 English** | [FirstCoat-v1.0.0-win64-full-en-US.zip](releases/latest) | [FirstCoat-v1.0.0-win64-STL-only-en-US.zip](releases/latest) |

> 大多数人下载**完整版**即可；如果你只需要 STL → STL，**STL 专用版**更小更简单。

## 快速上手

1. 下载对应的 zip 并解压；
2. 双击 `run.bat`（英文版 `run_en.bat`），浏览器自动打开 `http://127.0.0.1:18790`；
3. 拖入模型 → 调整参数 → 点「🚀 开始生成」；
4. 把生成的文件拖进切片软件，照常打印。

完整参数说明见 [详细说明书](docs/USAGE.zh-CN.md)。

## 常见问题 / 已知问题

- **端口被占用 / 打不开页面？** 默认端口 18790。最常见原因是上次的命令行窗口没关、服务还在跑——先看任务栏有没有另一个 FirstCoat 窗口，有就直接用；确实冲突时设置环境变量 `FF_PORT` 换个端口再启动。
- **BINVOX 模型精度？** 体素格式有半个体素的固有误差；当体素仅边/角相邻（非流形）时，工具自动用 marching_cubes 重建并裁回精确包围盒，误差 ≤ 半个体素，属格式固有限制。
- **STEP/IGES 精度？** CAD 实体经 OCC 内核以 0.1mm 直线偏差网格化（与切片软件常用精度一致），体积误差 ±0.5% 以内；IGES 松散面会先自动缝合。
- **生成失败提示"未找到截面"？** 模型可能太小（归一化单位）或朝向不对——换个打印朝向预设再试，或先检查模型是否水密。
- **仅支持 Windows？** 目前便携包内置的是 win64 runtime；代码本身跨平台，Linux/macOS 支持在路线图上。

## 路线图

- [ ] nightly 自动构建通道
- [ ] 更多输出格式（STEP 导出等）
- [ ] Linux / macOS 支持
- [ ] 批量定向（auto-orient）集成

（只列我真正会做的；做不完的不会画饼。）

## 参与贡献

我是新手开发者，代码里一定有不少可以改进的地方。欢迎：

- 提 [Issue](/.github/ISSUE_TEMPLATE/) 报告问题（请附模型文件与日志）
- 提 Pull Request（先跑 `tests/` 里的回归测试）

开发环境：Python 3.10+，`pip install -r requirements.txt`，然后 `python firstcoat.py`。

## 致谢

- [trimesh](https://github.com/mikedh/trimesh)、[shapely](https://github.com/shapely/shapely)、[manifold3d](https://github.com/elalish/manifold3d)、[cadquery](https://github.com/cadquery/cadquery) —— 本工具的几何引擎
- 3D 打印社区多年的筏层/翘曲经验讨论
- 所有愿意包容一个新手作品的 Issue 与 PR

## 许可证

[MIT](LICENSE) — Copyright (c) 2026 YG-Spark-Lab

联系：[YG-Spark-Lab](https://github.com/YG-Spark-Lab)（GitHub 站内 Issue，或邮箱 296967331+YG-Spark-Lab@users.noreply.github.com）

---

> 我是一个还在学习路上的新手。这个项目有不完美的地方，请大家多多包涵；
> 也欢迎大家一起把它变好。🙏
