"""Part palette categories, mirroring the in-game editor tabs."""

# 中文显示名：新建模块对话框里与贴图一起显示，避免纯英文看不懂。
NAME_ZH: dict[str, str] = {
    "Capsule": "载人控制舱",
    "CapsuleNew": "载人控制舱（新）",
    "Probe": "探测头",
    "Big Probe": "大型探测头",
    "Fuel Tank": "燃料箱",
    "Docking Port": "对接端口",
    "Strut": "支撑桁架",
    "Separator": "级间连接器",
    "Side Separator": "侧向连接器",
    "Base": "底座",
    "Base Small": "小型底座",
    "Cone": "锥形头",
    "Cone Side": "侧向锥",
    "Fairing": "整流罩",
    "Fairing Cone": "整流罩锥顶",
    "Heat Shield": "隔热罩",
    "Heat Shield Hollow": "空心隔热罩",
    "Parachute": "降落伞",
    "Parachute Side": "侧向降落伞",
    "Engine Kolibri": "蜂鸟发动机",
    "Engine Hawk": "鹰号发动机",
    "Engine Valiant": "勇敢号发动机",
    "Engine Titan": "泰坦发动机",
    "Engine Frontier": "边境号发动机",
    "Placeholder ION": "离子推进器",
    "RCS": "姿态控制喷口",
    "Side Fuselage": "侧向整流段",
    "Solar Array 2": "太阳能板 2",
    "Solar Array 3": "太阳能板 3",
    "Landing Leg": "着陆腿",
    "Landing Leg Big": "重型着陆腿",
    "Wheel Big": "大轮",
    "Wheel Medium": "中轮",
}


def display_name(name: str) -> str:
    """中文名 + 英文原名，便于对照蓝图里的 n 字段。"""
    zh = NAME_ZH.get(name)
    return f"{zh} · {name}" if zh else name

PART_CATEGORIES: dict[str, list[str]] = {
    "Basics": ["Capsule", "Probe", "Fuel Tank", "Docking Port", "Strut", "Separator", "Base", "Base Small"],
    "6 Wide": ["Fuel Tank", "Cone", "Fairing", "Heat Shield", "Engine Kolibri"],
    "8 Wide": ["Fuel Tank", "Fairing Cone", "Heat Shield Hollow", "Engine Hawk"],
    "10 Wide": ["Fuel Tank", "Side Fuselage", "Side Separator", "Engine Valiant"],
    "12 Wide": ["Fuel Tank", "Engine Titan", "Engine Frontier"],
    "Engines": ["Engine Kolibri", "Engine Hawk", "Engine Valiant", "Engine Titan", "Engine Frontier", "Placeholder ION", "RCS"],
    "Aerodynamics": ["Cone", "Cone Side", "Fairing", "Fairing Cone", "Heat Shield", "Heat Shield Hollow"],
    "Fairings": ["Fairing", "Fairing Cone", "Parachute", "Parachute Side"],
    "Structural": ["Strut", "Separator", "Side Separator", "Base", "Base Small", "Docking Port"],
    "Other": ["Solar Array 2", "Solar Array 3", "Landing Leg", "Landing Leg Big", "Wheel Big", "Wheel Medium"],
}


def parts_for(category: str) -> list[str]:
    return PART_CATEGORIES.get(category, [])
