"""Derive the adaptation rule table from the real blue-example6 blueprints.

The screenshots show every combination the game supports. Anything absent is
NOT supported and must render unchanged. Output: assets/adaptive_rules.json
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BP = Path(r"D:/高晨旭/I=hippo=gcx/all my app/SFS/Spaceflight Simulator1/Saving/Blueprints")
OUT = ROOT / "assets" / "adaptive_rules.json"


def load(sub: str) -> list[dict]:
    path = BP / sub / "Blueprint.txt"
    return json.loads(path.read_text(encoding="utf-8-sig")).get("parts", [])


def main():
    rules: dict = {"version": 1, "tank": [], "fairing": [], "separator": []}

    # Tank: width_a is the BOTTOM radius, width_b is the TOP radius after the
    # tank is placed against a coaxial neighbour with radius = width_b.
    pairs: set[tuple] = set()
    for folder in ("blue-example6_small-on-big", "blue-example6_big-on-small"):
        for part in load(folder):
            n = part.get("N", {})
            a = n.get("width_original")
            b = n.get("width_b")
            h = n.get("height")
            if a is None or b is None:
                continue
            pairs.add((int(a), int(b), float(h), folder.split("_")[-1]))
    for a, b, h, direction in sorted(pairs):
        rules["tank"].append({"source_radius": a, "target_radius": b, "height": h,
                              "direction": direction, "delta": abs(a - b)})

    # Fairing: top radius widens to the neighbour; order independent.
    fset: set[tuple] = set()
    for part in load("blue-example6_fairings"):
        n = part.get("N", {})
        a = n.get("width_original")
        b = n.get("width_b")
        h = n.get("height")
        if a is None or b is None:
            continue
        fset.add((int(a), int(b), float(h)))
    for a, b, h in sorted(fset):
        rules["fairing"].append({"source_radius": a, "target_radius": b, "height": h,
                                 "delta": abs(a - b)})

    # Separator: width is the radius, height is the deployed film length.
    # height=0 is the thin "shape holder" ring shown in the sheet.
    sset: set[tuple] = set()
    for part in load("blue-example6_connector"):
        n = part.get("N", {})
        w = n.get("width")
        h = n.get("height")
        if w is None or h is None:
            continue
        sset.add((int(w), float(h)))
    for w, h in sorted(sset):
        rules["separator"].append({"radius": w, "height": h})

    OUT.write_text(json.dumps(rules, ensure_ascii=False, indent=1), encoding="utf-8")
    print("tank", len(rules["tank"]), "fairing", len(rules["fairing"]),
          "separator", len(rules["separator"]), "->", OUT)
    # Sanity: tanks must never bridge r=2 and r=6 (delta 4).
    bad = [r for r in rules["tank"] if r["delta"] == 4]
    print("tank delta-4 entries", bad)
    fair_bad = [r for r in rules["fairing"] if r["delta"] == 4]
    print("fairing delta-4 entries", fair_bad)


if __name__ == "__main__":
    main()
