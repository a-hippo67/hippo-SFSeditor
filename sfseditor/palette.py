"""Part palette categories, mirroring the in-game editor tabs."""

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
