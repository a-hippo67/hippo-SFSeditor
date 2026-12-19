# hippo-SFSeditor

航天模拟器（SFS）蓝图编辑与渲染工具。左边图形化编辑，右边实时 JSON，附带编译预览、模组浏览、资料库扫描和批量建造。

当前版本写在 `version.txt`（现为 `0.4.3`），标题栏每次刷新都会重新读取。**改版本号只改这个文件，不用重新打包 exe。**

---

## 1. 运行

| 方式 | 命令 |
| --- | --- |
| 可执行文件 | 双击 `hippo-SFSeditor.exe`，或运行 `run.bat` |
| 源码 | `py -3.14 run.py` |
| 指定工作目录 | `hippo-SFSeditor.exe --print-app-dir` |
| 冻结版自检 | `hippo-SFSeditor.exe --selftest=<报告路径>` |

依赖只有 `PySide6>=6.8,<7`（见 `requirements.txt`）。资源在 `assets/`，版本在 `version.txt`，两者都必须和 exe 放同一目录。

---

## 2. 界面

右上角三个下拉框：

- **工作模式**：`蓝图编辑` / `世界 / 快照` / `模组编辑` / `应用配置`。资料库按模式过滤，只列当前模式相关文件，单层展示，不再套多级目录。
- **布局**：`横向排布` / `纵向排布` / `分屏` / `单屏` / `多窗口` / `实时浮窗`。
  - `多窗口` 是主窗口内部的 MDI 子窗口 + 底部任务栏：可移动、缩放、最大化、最小化，但不可关闭（关掉会让页面丢失，所以禁用）。
- **页面**：`编辑` / `编译 / 预览` / `帮助`。
- **禁用适应变形**：右上角勾选框，对应游戏 `AdaptModule.disableAdaptation`。关闭后画布不再预测共轴贴合变形，按蓝图已保存的 `width_a/width_b` 原样显示。这是运行时开关，**不写进蓝图**。

左上角 `＋ 新建元素` 打开图片网格，按游戏分类显示**贴图 + 中文名**，选中后在画布上左键落点。`Ctrl+B` 绑定 SFS 安装目录，`Ctrl+,` 改设置。

---

## 3. 鼠标操作

| 操作 | 效果 |
| --- | --- |
| 左键**点击**零件 | 选中它；`Ctrl+左键` 追加/移除 |
| 左键**按住拖动**零件 | 移动选中零件（按 0.25 吸附）；**拖动不改选择集**，拖完仍保持按下时的选择 |
| 左键拖空白处 | 平移画布；若在空白处只是点击（无位移）则清空选择 |
| 右键拖动 | 矩形框选，**只有包围盒完全落在矩形内**的零件才入选；`Ctrl+右键` 追加 |
| 中键拖动 / `Shift+左键`拖动 | 平移画布 |
| 滚轮 | 以光标为中心缩放 |
| 拖到右下角垃圾桶 | 删除拖动的零件 |

放置状态下左键即落点。修改坐标后可回到画布检查：选中零件的属性树会同步更新。

---

## 4. 快捷键

文件：

| 键 | 功能 |
| --- | --- |
| `Ctrl+N` | 新建空白蓝图 |
| `Ctrl+Shift+N` | 复制当前蓝图（未落盘，保存时另存） |
| `Ctrl+O` / `Ctrl+S` | 导入 / 保存 |
| `Ctrl+Shift+S` | 另存为 |
| `Ctrl+E` / `Ctrl+Shift+E` | 导出 JSON / `.sfs` 包 |
| `Ctrl+B` | 绑定 SFS 目录 |
| `Ctrl+,` | 设置 |
| `Ctrl+Q` | 退出 |

编辑：

| 键 | 功能 |
| --- | --- |
| `Ctrl+C` / `Ctrl+X` / `Ctrl+V` | 复制 / 剪切 / 粘贴（粘贴时可选关联） |
| `Ctrl+Shift+V` | 关联粘贴：改一个，其余对应项同步 |
| `Ctrl+D` / `Delete` | 原地复制 / 删除选中零件 |
| `Ctrl+Shift+C` | 区域批量复制 |
| `Ctrl+Shift+L` | 锁定 / 解除选择（锁定后点击不改批量目标） |
| `Ctrl+Shift+K` / `Ctrl+Shift+U` | 建立 / 解除动态关联 |
| `Ctrl+L` | 聚焦命令栏 |
| `Ctrl+Return` | 应用右侧 JSON |

视图：

| 键 | 功能 |
| --- | --- |
| `F` | 适应图形 |
| `0` | 重置缩放 |
| `Ctrl+1` / `Ctrl+2` | 编译预览 / 编辑页 |
| `F1` | 帮助 |

---

## 5. 命令栏

`Ctrl+L` 聚焦，回车执行。批量操作的主力：

```
select Fuel Tank        # 按名称选零件（留参列出全部）
copyn 20 10 0 link      # 选区复制 20 遍，每遍 X+10，并建立动态关联
move 0.5 0              # 移动选中零件（含关联副本），半格写 0.25
fuel 0.5                # 设置燃料
set N.fuel_percent 0.5  # 批量设字段
align x 平均值          # 对齐：平均值 / 最小值 / 最大值 / 具体数值
sort x [desc]
normalize               # 角度规范到 [0,360)
link / unlink
add / delete / duplicate / replace
```

**动态关联**：关联合集内可有多条链，属性栏显示形如 `关联合集1: 475&476;477&478`；改一个只同步同一行的对应项。位置按位移同步并保留相对位置，其他字段按相同值同步。

---

## 6. 需求库 `resource/`

`resource/README.txt` 是原始需求清单：用户给的蓝图/世界/截图路径、SFS 版本约束（至少 1.5.10、不到 1.6）、Wiki 与论坛教程链接、Mod 样例来源。这个目录不进 git，需要自行从 SFS 安装目录复制。

| 子目录 | 内容 |
| --- | --- |
| `blueprints/` | 蓝图纸条，含 `blue-example`、`blue-example3` |
| `world/` | 世界存档（20+ 飞船与空间站） |
| `solar/` | 自定义太阳系（Planet Data / Texture Data / Heightmap） |
| `mods_sources/`、`unpacked/` | Mod 源码、Custom Parts 教程与 Modding Toolkit |
| `screenshots/` | 游戏内参考截图 |
| `standard/` | **归档的标准件**：标准蓝图、example3–6 参考截图、`catalog_v2.json` 贴图索引 |

`standard/` 是关键：工具脚本（`tools/render_compare.py`、`tools/rebuild_catalog.py`）**优先从这里读**截图和基准，清空系统截图目录不影响渲染比对。如果自己重建贴图，先备份这个目录。

`example_codes/use_apk` 是 1.6 版 APK 与 jadx 反编译结果，`use_dll` 是 C# 源码（715 个文件）。规则从这里取：**适应变形、方向、包围盒、网格吸附**都已在源码核对。零件贴图不能从这里替换——APK 解出的 265 张 Texture2D 是行星和 UI，148 张 Sprite 是编辑器菜单小图标；游戏零件由 `PolygonData` 多边形实时渲染，没有独立贴图。所以零件图仍用游戏截图裁切，原件备份在 `resource/standard/sprites/catalog2_backup/`。

资料库面板只列文件，点击即可打开；要加扫描根目录用 `Ctrl+B` 或在设置里绑定。

---

## 7. 实现方式

### 模块职责

| 文件 | 作用 |
| --- | --- |
| `core.py` | `Document` 模型、JSON 读写、校验、版本诊断 |
| `storage.py` | 路径解析、按模式扫描、备份、原子写；冻结路径兼容 `_MEIPASS` / `SFSEDITOR_APP_DIR` |
| `commands.py` | 命令解析执行；增删替换时同步重映射 joints 索引 |
| `links.py` | 集合-链关联模型、剪贴板、join/unlink/dissolve |
| `footprint.py` | 占位尺寸表，0.5 网格上取整 |
| `part_size.py` | 按真实蓝图字段算尺寸：油箱 `width_original×height`、连接器本体固定、Strut 按 `N.size` |
| `catalog_sprite.py` | `catalog2` 贴图索引与变体选择（`lookup(part)`） |
| `adaptive.py` | 适应变形规则预测 |
| `part_visual.py` / `widgets.py` | 图形项、贴图绘制、拖动/框选/平移、属性树 |
| `main_window.py` | 主窗口、四种工作模式、六种布局、多窗口 MDI、菜单 |
| `modding.py` | 只读扫描 `.pack` / 贴图包 / 太阳系 / DLL，内置 3 个示例零件 |
| `render_compare.py` | 蓝图离屏渲染 PNG，与参考截图并排比对 |
| `palette.py` | 零件分类与中文名映射 |

### 数据链

`导入 → core.Document → 画布（widgets）+ 属性树 / JSON 编辑器 → commands + links 改模型 → 保存（原子写）`。画布拖动只发 `partsMoved` 信号，主窗口统一改文档并刷新；刷新**不再**调用 `fitInView`，所以拖动不会重置视图。

### 坐标与尺寸规则

- 蓝图中 **y 越大越靠上**；画布用 `-y` 映射。
- 1 个位置单位 = 2 个网格格；0.5 格吸附对应 0.25 位置单位。
- 游戏的 `p` 是零件 collider 包围盒中心按 0.5 取整后的结果（`PartSave.position = transform.localPosition`，
  `HoldGrid` 放置时写 `-rect.center.Round(0.5)`），不是贴图可见中心。差额按零件逐项校准。
- 锚点表在 `assets/anchors.json`：`贴图可见中心 y = p.y + 表值`。`o.y=-1` 时自动取反。
  放置零件时从点击位置反推 `p.y`，所以放下后视觉位置等于点击位置。改 JSON 重启即生效，不用重打包。
- 方向按游戏 `OrientationModule`：localScale = `(o.x, o.y)`，localEuler.z = `o.z`。
  GUI 与离屏渲染都支持四方向镜像 + 旋转，不只是上/右两个方向。
- 零件占位按 SFS 的规则向上取整到 0.5 格；重叠只提示，不阻断保存。
- `width_a` 是顶半径、`width_b` 是底半径；蓝图里 `width_b` 存的已是适应后半径，a=b 用柱形贴图，a≠b 才画梯形。
- 连接器本体固定 0.5 高，膜长度单独按 `height` 画；`height=0` 是薄环。
- Strut 按 `N.size` 选真实变体（ex4_31/32/33/37/40，0.5→6 格），不是把单斜杠拉伸。

### 适应变形触发

- 油箱：控制舱 / 气动头 / 油箱本身可触发，**双向**；
- 整流罩：只有整流罩可触发，**双向**；
- 连接器：油箱 / 连接器本身 / 控制舱 / 气动头可触发，**单向**。

`example3` 本身没有触发条件（`adaptive.compute` 返回 0）；以前看起来"有变形"是柱形油箱被错贴了梯形贴图，不是引擎误判。

---

## 8. 开发

```bash
# 测试（当前 44 项，1 skipped）
QT_QPA_PLATFORM=offscreen py -3.14 -m unittest discover -s tests

# 标准蓝图渲染验证（输出 data/render_compare/standard_test.png）
QT_QPA_PLATFORM=offscreen py -3.14 tools/diag_render.py

# 全部参考图比对总览
QT_QPA_PLATFORM=offscreen py -3.14 tools/render_compare.py

# 重建贴图索引与图鉴
py -3.14 tools/rebuild_catalog.py
py -3.14 tools/build_catalog_html.py

# 打包 onefile exe（输出 hippo-SFSeditor.exe）
py -3.14 tools/build_exe.py
```

打包后把 `version.txt`、`assets/`、`resource/` 放在 exe 同目录。GitHub 发布仓库：`a-hippo67/hippo-SFSeditor`。
