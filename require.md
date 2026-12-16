# require.md — 需要你帮忙下载的资料
（见resource\README.txt的说明）

放这里的原因：这些站点要么要登录，要么本机的代理对 `fandom.com` / `discord.com` 的 CONNECT 隧道返回 502，我抓不到。你用浏览器下载后放进 `SFSeditor/resource/`，把对应行改成 `[x]`，我会在每轮工作开始时检查一次。

**命名规则：严格用下面给的「目标文件名」，不要改。** 目录不存在就自己建 `SFSeditor/resource/`。

---

## 优先级 1 — 新版真实存档（决定格式规则正确性）

现在的 bundled 样本是 **0.5.5.7**，太老：`stages`、`density`、`B.engine_on`、`T.color_tex` 的非默认值全都没有。1.5/1.6 的规则我只能靠社区文字描述推断，没有真实文件佐证。

- [x] **1.5.x 或 1.6.x 的 `Blueprint.txt` 一份（中等复杂度，10~60 个零件，含燃料箱/引擎/分离器/整流罩）**
  - 来源：自己的新存档，或 Steam 创意工坊 / Reddit r/spaceflightsimulator 分享的蓝图
  - 目标文件名：`resource/blueprint_1_6/Blueprint.txt`
  - 同目录一起放：`resource/blueprint_1_6/Version.txt`
  - 备注：如果有 `Skins` 或 `.png` 贴图也一起放进这个目录

- [x] **1.5.x 或 1.6.x 的世界存档（含 Rockets.txt / Branches.txt / WorldState.txt）**
  - 目标文件名：`resource/world_1_6/Persistent/Rockets.txt`、`resource/world_1_6/Persistent/Branches.txt`
  - 备注：选一个有 2 个以上火箭、有分级（stages）和 joints 的世界，我要验证索引重映射

- [x] **1.6 的 Planet Data 一份（有 Rings / Oceans / Front clouds 任一新模块）**
  - 来源：Planets Expansion DLC 的 `Custom Solar Systems/<名字>/Planet Data/*.txt`
  - 目标文件名：`resource/planet_1_6/<星球名>.txt`

## 优先级 2 — 零件渲染参考图（决定预览像不像游戏）

- [half] **SFS Wiki 零件页的 sprite 图（PNG，透明底优先）**
  - 来源：`https://spaceflight-simulator.fandom.com/wiki/Parts` 及子页，右键图片"另存为"
  - 需要的零件（按重要性）：`Fuel Tank`、`Capsule`、`Engine`、`Strut`、`Separator`、`Fairing`、`Parachute`、`Landing Leg`、`Docking Port`、`RCS`、`Probe`、`Heat Shield`
  - 目标文件名：`resource/wiki_parts/<零件名>.png`（例如 `resource/wiki_parts/Fuel Tank.png`）
  - 备注：能下多少下多少，不用凑齐。我不直接把这些图贴进 UI，只用来校准自绘形状的比例和配色

- [x] **Wiki 上"蓝图编辑"页面的示例截图（展示游戏里零件怎么连、分级怎么显示）**
  - 来源：`https://spaceflight-simulator.fandom.com/wiki/Blueprint_Editing`
  - 目标文件名：`resource/wiki_parts/blueprint_editing.png`

## 优先级 3 — 需要登录的讨论 / 逆向资料

- [x] **Discord 官方服务器里关于 mod loader / custom parts 的格式讨论**
  - 来源：SFS 官方 Discord（需登录），找 #modding / #blueprint-editing 频道
  - 形式：把相关消息**复制成纯文本**贴进 txt 即可，不用截图
  - 目标文件名：`resource/discord/modding.txt`
  - 备注：重点找 `.pack` 目录结构、`Part Data` 字段、自定义贴图命名规则

- [half] **SFS UNIVERSE 上自定义零件 / 太阳系教程**
  - 来源：`https://sfsunivers.com/` 或你知道的镜像（需登录）
  - 形式：网页另存为 HTML（含图片），或复制正文为 txt
  - 目标文件名：`resource/sfsuniverse/custom_parts.html`

## 优先级 4 — 可选，有就更好

- [x] **1.6 的自定义零件包 `.pack` 文件（小一点，< 20 MB）**
  - 目标文件名：`resource/mods/<名字>.pack`
  - 备注：我只读目录结构与 JSON 配置，不改文件本体

- [x] **任意 1.6 的 `solar system` 完整目录（Planet Data 多星球）**
  - 目标文件名：`resource/solar_system/<星球名>.txt`（多文件直接放同一目录）

---

## 我这边会做什么

- 每轮任务开始时检查 `require.md` 的 `[x]` 与 `resource/` 是否真有文件（只看勾选不算，文件要在）。
- 对新样本跑解析、字段统计、渲染验证；把证实的规则写进 `sfseditor/semantics.py` 与帮助文本，把猜的标成"社区资料，未证实"。
- 渲染图只用于校准，不会把 wiki 图片直接打包进 `hippo-SFSeditor.exe`（版权与体积原因）。
- 你不需要下载 "Spaceflight Simulator.exe" 本体——本机已有旧版，路径我知道。
