"""SFS field semantics and conservative compatibility metadata.

The game ships no public schema. Descriptions here are based on community
sources and the bundled 0.5.5.7 samples. Unknown fields are never discarded.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FieldSpec:
    label: str
    description: str
    unit: str = ""
    minimum: float | None = None
    maximum: float | None = None


FIELD_SPECS: dict[str, FieldSpec] = {
    "parts": FieldSpec("零件数组", "蓝图或火箭中的全部零件。顺序会影响部分级间与连接逻辑。"),
    "n": FieldSpec("零件名称", "游戏内部零件类型名。改名可能变成另一零件或导致加载失败。"),
    "p": FieldSpec("位置", "建造坐标系。1 个位置单位 = 2 个网格格；半格为 0.25。"),
    "p.x": FieldSpec("位置 X", "左右坐标，单位不是网格格。"),
    "p.y": FieldSpec("位置 Y", "上下坐标，单位不是网格格。"),
    "o": FieldSpec("方向与拉伸", "x/y 为拉伸，z 为旋转。燃料箱尺寸优先改 N。"),
    "o.x": FieldSpec("拉伸 X", "水平拉伸倍率。旧版本可能只接受整数。"),
    "o.y": FieldSpec("拉伸 Y", "垂直拉伸倍率。旧版本可能只接受整数。"),
    "o.z": FieldSpec("旋转", "0~360 度，逆时针；30° 写作 330。"),
    "N": FieldSpec("零件参数", "尺寸、燃料、动画等零件专属数据。"),
    "N.width_original": FieldSpec("原始宽度", "影响零件重量与连接判定。"),
    "N.width_a": FieldSpec("左侧宽度", "燃料箱左侧宽度，0.5 约等于一格。"),
    "N.width_b": FieldSpec("右侧宽度", "燃料箱右侧宽度，0.5 约等于一格。"),
    "N.height": FieldSpec("高度", "燃料箱应修改这里，不要用 o.y 代替。"),
    "N.fuel_percent": FieldSpec("燃料比例", "1.0 = 100% 满燃料。", minimum=0.0, maximum=1.0),
    "N.deploy_state": FieldSpec("部署开关", "降落伞等部件的部署状态。"),
    "N.animation_state": FieldSpec("动画状态", "降落伞：1 部分展开、2 完全展开、3 切断。"),
    "T": FieldSpec("外观贴图", "颜色与形状贴图。"),
    "T.color_tex": FieldSpec("颜色贴图", "_ 为默认；常见值 Color_White/Gray/Black/Orange、Metal~Metal_4、Nozzle_2/3、Array、Strut_Gray、Gold_Foil、R/USA 等。"),
    "T.shape_tex": FieldSpec("形状贴图", "_ 为默认；常见值 Flat Smooth、Rivets、Edges、Interstage、Nozzle_4、Strut 等，控制阴影/形状。"),
    "t": FieldSpec("温度", "零件温度/耐热状态。-Infinity 表示不产生热效应；社区实测 NaN 可免疫再入烧毁。"),
    "f": FieldSpec("状态标志", "旧样本中常见为 0；语义无权威定义，保留原值。"),
    "N.size": FieldSpec("结构尺寸", "Strut / Cone / Side Fuselage 等结构件的尺寸字段；不要只用 o.x 拉伸。"),
    "N.force_percent": FieldSpec("分离力度", "分离器、整流罩的分离力比例，常见 0.5。"),
    "N.density": FieldSpec("密度", "1.6 起零件新增密度属性，低版本可能忽略。"),
    "B": FieldSpec("行为开关", "发动机、热能等零件行为状态。"),
    "B.engine_on": FieldSpec("发动机开关", "true 表示发动机启动。1.5.x 世界存档中大量为 false，不要和 creative heat 开关混淆。"),
    "B.heat_on__for_creative_use": FieldSpec("创意模式加热", "1.5.x 实际拼写为双下划线；表示创意模式下的加热状态，不控制点火。"),
    "B.heat_on_for_creative_use": FieldSpec("创意模式加热", "部分样本使用单下划线变体。"),
    "B.wheel_on": FieldSpec("轮子开关", "起落架轮子展开状态。"),
    "B.occupied_a": FieldSpec("占用端 A", "整流罩/分离器是否坐在零件上；false 表示悬空。"),
    "B.detach_edge": FieldSpec("分离边", "整流罩 detach 边缘标记。"),
    "burns": FieldSpec("烧蚀状态", "世界快照中零件的运行时烧蚀/损伤数据，包含大型 top/bottom 数据表；不要手工编辑，保存时原样保留。"),
    "burns.angle": FieldSpec("烧蚀角度", "运行时烧蚀角度。"),
    "burns.intensity": FieldSpec("烧蚀强度", "运行时烧蚀强度。"),
    "N.state": FieldSpec("动画状态", "起落架、太阳能板等的展开状态。"),
    "N.state_target": FieldSpec("目标动画状态", "展开动画的目标状态。"),
    "N.width": FieldSpec("宽度", "分离器、整流罩等零件的宽度字段。"),
    "N.height_max": FieldSpec("最大高度", "分离器可拉伸的高度上限。"),
    "N.fragment": FieldSpec("整流罩碎片", "取半整流罩时使用的碎片标记。"),
    "T.fragment": FieldSpec("整流罩碎片", "空字符串为完整整流罩。"),
    "atmosphere": FieldSpec("大气数据", "Planet Data 的大气配置。"),
    "rotation": FieldSpec("建造视图旋转", "蓝图建造视图角度，不是单个零件旋转。"),
    "offset": FieldSpec("建造视图偏移", "建造视图中心偏移。"),
    "center": FieldSpec("建造中心", "旧版蓝图中的建造中心坐标。"),
    "stages": FieldSpec("级间", "火箭分级配置；stages[].partIndexes 是 parts 数组下标，增删/排序零件时必须同步偏移。"),
    "stages.partIndexes": FieldSpec("分级零件下标", "指向 parts 的下标；本工具在删除、排序、文本替换后自动重映射。"),
    "interstage": FieldSpec("级间分离", "级间分离相关开关。"),
    "rocketName": FieldSpec("火箭名称", "世界中火箭的显示名称。"),
    "branch": FieldSpec("分支编号", "必须与 Branches.txt 中的字符串键对应。"),
    "joints": FieldSpec("连接关系", "零件连接索引。修改零件数组时不要破坏索引。"),
    "solarSystem": FieldSpec("太阳系", "世界使用的太阳系包。"),
    "solarSystem.name": FieldSpec("太阳系名称", "自定义太阳系包名称；空字符串通常为原版。"),
    "difficulty": FieldSpec("难度", "世界难度配置。"),
    "cheats": FieldSpec("作弊选项", "无限燃料、无重力、无敌等配置。"),
    "worldTime": FieldSpec("世界时间", "存档内的模拟时间。"),
    "playerAddress": FieldSpec("玩家地址", "当前控制对象，例如 Rocket:28。"),
    "version": FieldSpec("数据版本", "Planet Data 通常写 1.5 或 1.6，不要写完整补丁号。"),
    "BASE_DATA": FieldSpec("基础物理与视觉", "半径、重力、时间加速高度、地图颜色等。"),
    "BASE_DATA.radius": FieldSpec("半径", "星球表面到中心的距离。", "m", 0.0),
    "BASE_DATA.gravity": FieldSpec("表面重力", "表面重力加速度。", "m/s²", 0.0),
    "BASE_DATA.timewarpHeight": FieldSpec("时间加速高度", "允许时间加速的最低高度。", "m", 0.0),
    "BASE_DATA.mapColor": FieldSpec("地图颜色", "r/g/b/a 均为 0~1。"),
    "BASE_DATA.significant": FieldSpec("重要天体", "false 会隐藏该天体。"),
    "ATMOSPHERE_PHYSICS_DATA": FieldSpec("大气物理", "大气高度、密度、降落伞倍率等。"),
    "ATMOSPHERE_PHYSICS_DATA.height": FieldSpec("大气高度", "大气层厚度。", "m", 0.0),
    "ATMOSPHERE_PHYSICS_DATA.parachuteMultiplier": FieldSpec("降落伞倍率", "影响降落伞工作的高度范围。"),
    "ATMOSPHERE_PHYSICS_DATA.density": FieldSpec("地面密度", "海平面大气密度；社区实验公式为 rho(h)=density*exp(-curve*h/height)，非官方规范。"),
    "ATMOSPHERE_PHYSICS_DATA.curve": FieldSpec("密度衰减", "控制大气密度随高度衰减的快慢；完整语义未获官方确认。"),
    "ATMOSPHERE_PHYSICS_DATA.upperAtmosphere": FieldSpec("高层大气", "影响高层大气与成就判定；具体语义以游戏测试为准。"),
    "TERRAIN_DATA": FieldSpec("地形与纹理", "地形公式、纹理和细节等级。"),
    "TERRAIN_DATA.terrainFormulaDifficulties": FieldSpec("地形公式", "按难度存储 AddHeightMap 等地形公式。"),
    "ORBIT_DATA.parent": FieldSpec("母天体", "围绕运行的天体名称，必须与太阳系中的名称一致。"),
    "ORBIT_DATA.orbitHeight": FieldSpec("轨道高度", "天体表面到母天体表面的距离。", "m", 0.0),
    "ORBIT_DATA.multiplierSOI": FieldSpec("SOI 倍率", "引力影响范围倍率。"),
    "thrust": FieldSpec("推力", "自定义零件或配置中的推力字段；具体单位取决于所在文件。"),
    "mass": FieldSpec("质量", "自定义零件或配置中的质量字段。"),
    "weight": FieldSpec("重量", "自定义零件或配置中的重量字段。"),
    "ORBIT_DATA": FieldSpec("轨道数据", "母天体、轨道高度、SOI 倍率等。"),
}


# Only well-known compatibility facts are encoded. Unknown parts stay unknown.
PART_MIN_VERSION: dict[str, str] = {
    "Fuel Tank": "1.0",
    "Capsule": "1.0",
    "Engine": "1.0",
    "Engine Hawk": "1.0",
    "Engine Titan": "1.0",
    "Engine Kolibri": "1.0",
    "Engine Valiant": "1.0",
    "RCS": "1.0",
    "Separator": "1.0",
    "Side Separator": "1.0",
    "Strut": "1.0",
    "Parachute": "1.0",
    "Landing Leg": "1.0",
    "Docking Port": "1.0",
    "Fairing": "1.0",
    "Fairing Cone": "1.0",
    "Heat Shield": "1.0",
    "Probe": "1.0",
    "Cone": "1.0",
    "Cone Side": "1.0",
    "Wheel Big": "1.0",
    "Base": "1.0",
    "Placeholder ION": "1.0",
    "Big Probe": "1.4",
    # Confirmed present in the bundled 1.5.10 blueprints / world snapshots.
    "Engine Frontier": "1.0",
    "Solar Array 2": "1.0",
    "Solar Array 3": "1.0",
    "Wheel Medium": "1.0",
    "Landing Leg Big": "1.0",
    "Base Small": "1.0",
    "Parachute Side": "1.0",
    "Side Fuselage": "1.0",
    "Heat Shield Hollow": "1.0",
}

FIELD_MIN_VERSION: dict[str, str] = {
    "density": "1.6",
    "DENSITY": "1.6",
    "RINGS": "1.6",
    "OCEANS": "1.6",
    "FRONT_CLOUDS": "1.6",
}


def version_key(value: str) -> tuple[int, ...]:
    import re
    numbers = re.findall(r"\d+", value or "")
    return tuple(int(n) for n in numbers[:4]) or (0,)


def compare_versions(left: str, right: str) -> int:
    a = version_key(left)
    b = version_key(right)
    size = max(len(a), len(b))
    a += (0,) * (size - len(a))
    b += (0,) * (size - len(b))
    return (a > b) - (a < b)


def field_label(path: str) -> str:
    spec = FIELD_SPECS.get(path)
    if spec:
        return spec.label
    return path.rsplit(".", 1)[-1]


def walk_fields(value, prefix: str = ""):
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            yield path, child
            yield from walk_fields(child, path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            path = f"{prefix}[{index}]"
            yield from walk_fields(child, path)
