"""Dynamic link model: a link set contains parallel chains.

Example: two copies of a 3-part module are stored as
    [[0, 1, 2], [3, 4, 5]]
and displayed as ``0&3;1&4;2&5``. Editing part 1 updates part 4 only.
Legacy ``link_groups`` (flat lists) are migrated to one chain per group.
"""
from __future__ import annotations

import copy
from typing import Any

from .core import Document, SfsFormatError


def _size(document: Document) -> int:
    if document.kind == "blueprint":
        return len(document.data.get("parts", [])) if isinstance(document.data, dict) else 0
    if document.kind == "rockets" and document.data:
        index = document.rocket_index if document.rocket_index is not None else 0
        if 0 <= index < len(document.data) and isinstance(document.data[index], dict):
            return len(document.data[index].get("parts", []))
    return 0


def clean_link_sets(document: Document) -> list[list[list[int]]]:
    """Validate, migrate and return canonical ``link_sets``."""
    raw = document.metadata.get("link_sets")
    legacy = document.metadata.get("link_groups") or []
    if legacy and (raw is None or not raw):
        raw = [[list(group)] for group in legacy if isinstance(group, (list, tuple)) and group]
    sets: list[list[list[int]]] = []
    limit = _size(document)
    for item in raw or []:
        chains: list[list[int]] = []
        candidates = [item] if isinstance(item, (list, tuple)) and all(isinstance(v, int) for v in item) else (item if isinstance(item, (list, tuple)) else [])
        for chain in candidates:
            indexes = list(chain) if isinstance(chain, (list, tuple)) else [chain]
            clean = []
            for value in indexes:
                if isinstance(value, int) and 0 <= value < limit and value not in clean:
                    clean.append(value)
            if len(clean) >= 2 and clean not in chains:
                chains.append(clean)
        if chains:
            sets.append(chains)
    document.metadata["link_sets"] = sets
    return sets


def clean_link_groups(document: Document) -> list[list[int]]:
    """Compatibility view: every chain as a flat linked group."""
    return [sorted({i for chain in chains for i in chain}) for chains in clean_link_sets(document)]


def linked_chains(document: Document, indices: list[int]) -> list[list[int]]:
    wanted = set(indices)
    return [chain for link_set in clean_link_sets(document) for chain in link_set if wanted.intersection(chain)]


def linked_indices(document: Document, indices: list[int]) -> list[int]:
    result = set(indices)
    for chain in linked_chains(document, indices):
        result.update(chain)
    return sorted(i for i in result if 0 <= i < _size(document))


def create_chain(document: Document, indices: list[int]) -> list[int]:
    """Link selected parts into one chain, extending any chain they touch."""
    wanted = sorted(set(int(i) for i in indices if isinstance(i, int)))
    if len(wanted) < 2:
        raise SfsFormatError("至少选中两个零件才能建立关联。")
    sets = clean_link_sets(document)
    touched: list[tuple[int, int]] = []
    for s, chains in enumerate(sets):
        for c, chain in enumerate(chains):
            if set(chain).intersection(wanted):
                touched.append((s, c))
    if not touched:
        sets.append([wanted])
        document.metadata["link_sets"] = sets
        return wanted
    s, c = touched[0]
    merged = sorted(set(sets[s][c]) | set(wanted))
    sets[s][c] = merged
    # Merge any other touched chains in the same set into the first one.
    for other in sorted({ci for si, ci in touched if si == s and (si, ci) != (s, c)}, reverse=True):
        merged = sorted(set(merged) | set(sets[s][other]))
        sets[s].pop(other)
    sets[s][c] = merged
    for group in sets[:]:
        sets_out = [chain for chain in group if len(chain) >= 2]
        if not sets_out:
            sets.remove(group)
    document.metadata["link_sets"] = [group for group in sets if group]
    document.metadata.pop("link_groups", None)
    return merged


def add_to_chains(document: Document, set_index: int, indices: list[int]) -> None:
    sets = clean_link_sets(document)
    if not 0 <= set_index < len(sets):
        raise SfsFormatError("关联合集不存在。")
    target = set(indices)
    chains = sets[set_index]
    hits = [i for i, chain in enumerate(chains) if set(chain) & target]
    if hits:
        for chain_index in hits:
            for index in target:
                if index not in chains[chain_index]:
                    chains[chain_index].append(index)
    else:
        chains.append(sorted(target))
    sets[set_index] = [sorted(set(chain)) for chain in chains]
    document.metadata["link_sets"] = sets


def unlink_indices(document: Document, indices: list[int]) -> int:
    wanted = set(indices)
    sets = clean_link_sets(document)
    kept_sets = []
    removed = 0
    for chains in sets:
        kept_chains = []
        for chain in chains:
            before = len(chain)
            new = [i for i in chain if i not in wanted]
            removed += before - len(new)
            if len(new) >= 2:
                kept_chains.append(new)
        if kept_chains:
            kept_sets.append(kept_chains)
    document.metadata["link_sets"] = kept_sets
    document.metadata.pop("link_groups", None)
    return removed


def dissolve_set(document: Document, set_index: int) -> None:
    sets = clean_link_sets(document)
    if not 0 <= set_index < len(sets):
        raise SfsFormatError("关联合集不存在。")
    sets.pop(set_index)
    document.metadata["link_sets"] = sets


def reindex(document: Document, mapping: dict[int, int]) -> None:
    sets = clean_link_sets(document)
    updated = []
    for chains in sets:
        new_chains = []
        for chain in chains:
            new = sorted({mapping[i] for i in chain if i in mapping and mapping[i] >= 0})
            if len(new) >= 2:
                new_chains.append(new)
        if new_chains:
            updated.append(new_chains)
    document.metadata["link_sets"] = updated


def display_sets(document: Document) -> list[str]:
    """Render one line per parallel link, e.g. ``475&476;477&478``."""
    lines = []
    for chains in clean_link_sets(document):
        rows = ["&".join(str(i) for i in chain) for chain in chains if len(chain) >= 2]
        if rows:
            lines.append(";".join(rows))
    return lines


# --- clipboard -----------------------------------------------------------
_clipboard: list[dict[str, Any]] = []
_clipboard_source: list[int] = []


def copy_parts(document: Document, cut: bool = False) -> int:
    from .commands import _parts_container, _selected_indices  # local import avoids cycle

    parts = _parts_container(document)
    global _clipboard, _clipboard_source
    source = [i for i in _selected_indices(document) if 0 <= i < len(parts)]
    _clipboard = [copy.deepcopy(parts[i]) for i in source]
    _clipboard_source = source
    if cut and _clipboard:
        from .commands import execute_command

        execute_command(document, "delete")
    return len(_clipboard)


def clipboard_size() -> int:
    return len(_clipboard)


def paste_parts(document: Document, link: bool = False, dx: float = 0.0, dy: float = 0.0) -> int:
    from .commands import _parts_container

    if not _clipboard:
        raise SfsFormatError("剪贴板为空。")
    container = _parts_container(document)
    originals = []
    for part in _clipboard:
        item = copy.deepcopy(part)
        pos = item.setdefault("p", {})
        pos["x"] = float(pos.get("x", 0)) + dx
        pos["y"] = float(pos.get("y", 0)) + dy
        originals.append(len(container))
        container.append(item)
    if link and len(originals) >= 2:
        chains = []
        for i, pasted in enumerate(originals):
            source = _clipboard_source[i] if i < len(_clipboard_source) else pasted
            chain = sorted({source, pasted})
            if len(chain) >= 2:
                chains.append(chain)
        if chains:
            sets = clean_link_sets(document)
            sets.append(chains)
            document.metadata["link_sets"] = sets
    document.metadata["selected_parts"] = originals if not document.metadata.get("selection_locked", False) else document.metadata.get("selected_parts", [])
    document.touch()
    return len(originals)
