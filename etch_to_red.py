#!/usr/bin/env python3
"""
Batch-convert the ETCH layer to red in DXF files, and scan for stray blue.

Usage:
    python etch_to_red.py <input_folder> [output_folder]

Reads every .dxf in <input_folder> (and subfolders) and writes converted
copies to [output_folder] (default: <input_folder>/converted). Originals are
never modified.

For each file it:
  1. Makes everything on the ETCH layer red: the layer's own color, and every
     item on it (lines, arcs, circles, text, ...) including inside blocks.
  2. Checks the converted file as it would be drawn, and warns about:
       - blue items that are NOT on the ETCH layer (left unchanged, so you
         can decide what they are)
       - items on ETCH that still would not show up red
     "Blue" here is a broad check: any blue shade, not only pure blue.

The layer name match ignores upper/lower case ("ETCH", "Etch", "etch").
At the end it lists every file that needs a look.

Requires: pip install ezdxf
"""
import sys
from pathlib import Path

import ezdxf
from ezdxf.colors import aci2rgb

ETCH_LAYER = "ETCH"
RED_ACI = 1
BYBLOCK, BYLAYER = 0, 256


def is_etch(layer_name):
    return layer_name.upper() == ETCH_LAYER


# --------------------------------------------------------------- convert ---
def convert(doc):
    """Make the ETCH layer and everything on it red. Returns (items, layers)."""
    layers = 0
    for layer in doc.layers:
        if is_etch(layer.dxf.name):
            if layer.dxf.hasattr("true_color"):
                del layer.dxf.true_color
            # negative color means the layer is switched off: keep that state
            layer.color = -RED_ACI if layer.color < 0 else RED_ACI
            layers += 1

    items = 0
    for block in doc.blocks:  # model space, paper space and block definitions
        for e in block:
            if not is_etch(e.dxf.get("layer", "0")):
                continue
            if e.dxf.hasattr("true_color"):
                del e.dxf.true_color
            # Explicit red, so software that ignores layer colors still sees it.
            e.dxf.color = RED_ACI
            items += 1
    return items, layers


# ------------------------------------------------------------------ scan ---
def rgb_of(aci_or_rgb):
    if isinstance(aci_or_rgb, tuple):
        return aci_or_rgb
    if aci_or_rgb is None or not 1 <= abs(aci_or_rgb) <= 255:
        return None
    return tuple(aci2rgb(abs(aci_or_rgb)))


def is_blue(rgb):
    if rgb is None:
        return False
    r, g, b = rgb
    return b - max(r, g) >= 100  # blue clearly dominates


def is_red(rgb):
    if rgb is None:
        return False
    r, g, b = rgb
    return r - max(g, b) >= 100


def layer_color(doc, name):
    layer = doc.layers.get(name) if doc.layers.has_entry(name) else None
    if layer is None:
        return 7
    return tuple(layer.rgb) if layer.rgb is not None else layer.color


def scan(doc):
    """Walk every drawn item as it appears on screen, resolving BYLAYER,
    BYBLOCK and items inside blocks. Returns a list of problem strings."""
    problems = []

    def walk(entities, where, parent_layer, parent_color, depth):
        if depth > 20:  # guard against circular block references
            return
        for e in entities:
            layer = e.dxf.get("layer", "0")
            if layer == "0" and parent_layer is not None:
                layer = parent_layer  # layer-0 items in a block take the insert's layer
            if e.dxf.hasattr("true_color"):
                color = tuple(e.rgb)
            else:
                c = e.dxf.get("color", BYLAYER)
                if c == BYLAYER:
                    color = layer_color(doc, layer)
                elif c == BYBLOCK:
                    color = parent_color if parent_color is not None else 7
                else:
                    color = c

            if e.dxftype() == "INSERT":
                block = doc.blocks.get(e.dxf.name)
                if block is not None:
                    walk(block, f"{where} > block '{e.dxf.name}'", layer,
                         color, depth + 1)
                continue

            rgb = rgb_of(color)
            desc = f"{e.dxftype()} on layer '{layer}' in {where} (handle {e.dxf.handle})"
            if is_etch(layer):
                if not is_red(rgb):
                    problems.append(f"ETCH item not red (color {color}): {desc}")
            elif is_blue(rgb):
                problems.append(f"BLUE outside ETCH (color {color}): {desc}")

    for layout in doc.layouts:
        walk(layout, layout.name, None, None, 0)
    return problems


# ------------------------------------------------------------------ main ---
def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else src / "converted"

    files = sorted(p for p in src.rglob("*") if p.suffix.lower() == ".dxf"
                   and dst not in p.parents)
    if not files:
        sys.exit(f"No .dxf files found in {src}")

    failed, flagged, no_etch = [], [], []
    for path in files:
        out = dst / path.relative_to(src)
        try:
            doc = ezdxf.readfile(path)
            n_items, n_layers = convert(doc)
            problems = scan(doc)
            out.parent.mkdir(parents=True, exist_ok=True)
            doc.saveas(out)
        except Exception as exc:  # keep going on a bad file
            failed.append(path.name)
            print(f"FAIL  {path.name}: {exc}")
            continue

        status = "WARN " if problems else "OK   "
        etch = (f"{n_items} ETCH items -> red" if n_layers
                else "no ETCH layer")
        print(f"{status} {path.name}: {etch}")
        for p in problems:
            print(f"        {p}")
        if problems:
            flagged.append(path.name)
        if not n_layers:
            no_etch.append(path.name)

    print(f"\nDone: {len(files) - len(failed)} converted, {len(failed)} failed."
          f" Output: {dst}")
    print(f"Files with no ETCH layer: {len(no_etch)}")
    if flagged:
        print(f"\nCHECK THESE {len(flagged)} FILE(S) - blue outside ETCH, or ETCH not red:")
        for name in flagged:
            print(f"  {name}")
    if failed:
        print(f"\nCOULD NOT READ {len(failed)} FILE(S):")
        for name in failed:
            print(f"  {name}")
    sys.exit(1 if (flagged or failed) else 0)


if __name__ == "__main__":
    main()
