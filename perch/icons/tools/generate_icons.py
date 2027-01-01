#!/usr/bin/env python3
"""Convert Tabler outline glyphs (stroke-based, 24 grid) into GNOME symbolic
SVGs (single fill #bebebe, 16 grid, strokes expanded to filled outlines).

GTK recolours symbolic icons by forcing `fill` on every path, so open stroked
paths would render as blobs. Hence every stroke is outlined with shapely.

usage: generate_icons.py <tabler_outline_dir> <out_dir>
"""
import sys, pathlib
import numpy as np
from shapely.geometry import LineString, Polygon, MultiPolygon
from shapely.ops import unary_union
from svgelements import SVG, Shape, Path as SPath, Move

SCALE = 16 / 24
DEFAULT_W = 1.5          # stroke width in 16-grid units (~2.25 on Tabler's 24 grid)

# key -> (tabler glyph, stroke width in 16-grid units)
ICONS = {
    "perch-cpu":            ("cpu", DEFAULT_W),
    "perch-image":          ("photo", DEFAULT_W),
    "perch-start":          ("player-play", DEFAULT_W),
    "perch-stop":           ("player-stop", DEFAULT_W),
    "perch-pause":          ("player-pause", DEFAULT_W),
    "perch-unload-all":     ("eraser", DEFAULT_W),
    "perch-free":           ("brush", DEFAULT_W),
    "perch-open-external":  ("external-link", DEFAULT_W),
    "perch-restart":        ("refresh", DEFAULT_W),
    "perch-cancel":         ("circle-x", DEFAULT_W),
    "perch-expand":         ("chevron-down", 1.75),
    "perch-collapse":       ("chevron-up", 1.75),
    "perch-close":          ("x", 1.75),
    "perch-chat":           ("message-circle", DEFAULT_W),
    "perch-vision":         ("eye", DEFAULT_W),
    "perch-embed":          ("hierarchy-2", DEFAULT_W),
    "perch-tts":            ("volume", DEFAULT_W),
    "perch-asr":            ("microphone", DEFAULT_W),
    "perch-unreachable":    ("plug-connected-x", DEFAULT_W),
    "perch-paused-banner":  ("player-pause", 1.75),   # own file; heavier for ~13 px use
    "perch-warning":        ("alert-triangle", DEFAULT_W),
    "perch-terminal":       ("terminal", DEFAULT_W),
    "perch-settings":       ("settings", DEFAULT_W),
}

def sample(sub, per_seg=48):
    pts = []
    for seg in sub:
        if isinstance(seg, Move):
            continue
        for t in np.linspace(0, 1, per_seg):
            p = seg.point(t)
            pts.append((p.x * SCALE, p.y * SCALE))
    return pts

def glyph_geometry(svg_file, width):
    svg = SVG.parse(str(svg_file), reify=True)
    parts = []
    for el in svg.elements():
        if not isinstance(el, Shape):
            continue
        stroked = el.stroke is not None and el.stroke.value is not None
        filled = el.fill is not None and el.fill.value is not None
        path = SPath(el)
        path.approximate_arcs_with_cubics()
        for sub in path.as_subpaths():
            pts = sample(SPath(sub))
            if len(pts) < 2:
                continue
            if filled and len(pts) > 2:
                parts.append(Polygon(pts).buffer(0))
            if stroked:
                parts.append(LineString(pts).buffer(width / 2, quad_segs=12,
                                                    cap_style="round", join_style="round"))
    return unary_union(parts).simplify(0.01)

def ring_d(coords):
    c = list(coords)[:-1]
    return "M" + "L".join(f"{x:.2f} {y:.2f}" for x, y in c) + "Z"

def to_path_d(geom):
    polys = geom.geoms if isinstance(geom, MultiPolygon) else [geom]
    d = []
    for p in polys:
        d.append(ring_d(p.exterior.coords))
        d += [ring_d(i.coords) for i in p.interiors]
    return "".join(d)

def svg_text(d):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">'
            f'<path fill="#bebebe" fill-rule="evenodd" d="{d}"/></svg>\n')

if __name__ == "__main__":
    src, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    for key, (glyph, w) in ICONS.items():
        g = glyph_geometry(src / f"{glyph}.svg", w)
        (out / f"{key}-symbolic.svg").write_text(svg_text(to_path_d(g)))
        b = g.bounds
        print(f"{key:24s} <- {glyph:16s} bounds {b[0]:.1f},{b[1]:.1f} → {b[2]:.1f},{b[3]:.1f}")
