"""Opt-in classical semantic grouping of outlined lettering into named SVG groups.

Runs strictly post-trace without altering path geometry, primitives, colours, or
relative paint order within each group. Off by default (``Config.group_text=False``,
CLI ``--group-text``) so existing control contracts and golden SVGs stay unchanged.
"""
from __future__ import annotations

import numpy as np

from ..scene import Node, Shape


def _node_bbox(node: Node, shapes: list[Shape]) -> tuple[float, float, float, float] | None:
    if node.shape_id is None or node.shape_id >= len(shapes):
        return None
    s = shapes[node.shape_id]
    if s.full.empty():
        return None
    y0, x0, y1, x1 = s.full.bbox
    return (float(x0), float(y0), float(x1), float(y1))


def _color_dist(a: tuple[int, int, int] | None, b: tuple[int, int, int] | None) -> float:
    if a is None or b is None:
        return 999.0
    return float(np.linalg.norm(np.array(a, float) - np.array(b, float)))


def _cluster_text_siblings(
    nodes: list[Node],
    shapes: list[Shape],
    img_hw: tuple[int, int],
) -> tuple[list[Node], int]:
    H, W = img_hw
    items: list[tuple[int, Node, tuple[float, float, float, float]]] = []
    for idx, n in enumerate(nodes):
        if n.kind == "group" or n.grad is not None or n.stroke_width is not None or n.color is None:
            continue
        if n.shape_id is None or n.shape_id >= len(shapes) or shapes[n.shape_id].is_background:
            continue
        bb = _node_bbox(n, shapes)
        if bb is None:
            continue
        x0, y0, x1, y1 = bb
        w, h = x1 - x0, y1 - y0
        if h < 4.0 or w < 2.0 or h > 0.32 * H or w > 0.35 * W:
            continue
        if w / max(1.0, h) > 5.0:
            continue
        items.append((idx, n, bb))

    if len(items) < 3:
        return nodes, 0

    parent = list(range(len(items)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(items)):
        _, ni, (ax0, ay0, ax1, ay1) = items[i]
        ah = ay1 - ay0
        acy = 0.5 * (ay0 + ay1)
        for j in range(i + 1, len(items)):
            _, nj, (bx0, by0, bx1, by1) = items[j]
            if _color_dist(ni.color, nj.color) > 18.0:
                continue
            bh = by1 - by0
            if max(ah, bh) / max(1.0, min(ah, bh)) > 2.2:
                continue
            h_ref = max(ah, bh)
            bcy = 0.5 * (by0 + by1)
            # Baseline or vertical-centre alignment within ~0.45 * height.
            if abs(acy - bcy) > 0.45 * h_ref and abs(ay1 - by1) > 0.35 * h_ref:
                continue
            gap_x = max(0.0, max(ax0, bx0) - min(ax1, bx1))
            if gap_x > 1.25 * h_ref:
                continue
            ri, rj = find(i), find(j)
            if ri != rj:
                parent[rj] = ri

    clusters: dict[int, list[int]] = {}
    for pos in range(len(items)):
        clusters.setdefault(find(pos), []).append(pos)

    valid_clusters = [sorted(c) for c in clusters.values() if len(c) >= 3]
    if not valid_clusters:
        return nodes, 0

    # Replace each cluster's member nodes with one named group at its topmost member slot.
    member_to_cluster: dict[int, int] = {}
    for cid, positions in enumerate(valid_clusters):
        for pos in positions:
            member_to_cluster[items[pos][0]] = cid

    grouped_nodes: dict[int, list[Node]] = {cid: [] for cid in range(len(valid_clusters))}
    last_slot: dict[int, int] = {}
    for idx, n in enumerate(nodes):
        if idx in member_to_cluster:
            cid = member_to_cluster[idx]
            grouped_nodes[cid].append(n)
            last_slot[cid] = idx

    out: list[Node] = []
    created = 0
    for idx, n in enumerate(nodes):
        if idx in member_to_cluster:
            cid = member_to_cluster[idx]
            if last_slot[cid] == idx:
                created += 1
                label = "Text group" if created == 1 else f"Text group {created}"
                out.append(Node(label, "group", None, children=grouped_nodes[cid]))
            continue
        out.append(n)
    return out, created


def group_outlined_text(tree: list[Node], shapes: list[Shape], img_hw: tuple[int, int]) -> tuple[list[Node], int]:
    """Recursively group collinear same-colour sibling glyph shapes into named groups."""
    total = 0

    def walk(nodes: list[Node]) -> list[Node]:
        nonlocal total
        updated = []
        for n in nodes:
            if n.kind == "group" and n.children:
                n.children = walk(n.children)
            updated.append(n)
        updated, added = _cluster_text_siblings(updated, shapes, img_hw)
        total += added
        return updated

    return walk(tree), total
