#!/usr/bin/env python3
"""
Batch-recolor DXF layers (default: ETCH to red), and scan for stray blue.

Usage:
    python etch_to_red.py <input_folder> [output_folder] [--set LAYER=COLOR ...]

Reads every .dxf in <input_folder> (and subfolders) and writes converted
copies to [output_folder] (default: <input_folder>/converted). Originals are
never modified.

--set chooses a layer and its new color; repeat it for more layers. Without
it the script uses --set ETCH=red. COLOR can be:
    a name:                 red, yellow, green, cyan, blue, magenta, white,
                            gray, lightgray
    an AutoCAD color number: 1 to 255
    an RGB color:           #00A0FF or 0,160,255
RGB colors are saved with the nearest AutoCAD color alongside, for software
that only reads AutoCAD colors. DXF files older than AutoCAD 2004 can't store
RGB, so they get the nearest AutoCAD color.

Examples:
    python etch_to_red.py parts
    python etch_to_red.py parts out --set ETCH=blue
    python etch_to_red.py parts --set ETCH=red --set SCRIBE=#00A0FF

For each file it:
  1. Sets each chosen layer to its color: the layer's own color, and every
     item on it (lines, arcs, circles, text, ...) including inside blocks.
  2. Checks the converted file as it would be drawn, and warns about:
       - blue items that are NOT on a chosen layer (left unchanged, so you
         can decide what they are)
       - items on a chosen layer that still would not show the new color
     "Blue" here is a broad check: any blue shade, not only pure blue.

Layer name matches ignore upper/lower case ("ETCH", "Etch", "etch").
At the end it lists every file that needs a look.

Requires: pip install ezdxf
"""
import argparse
import sys
from pathlib import Path

import ezdxf
from ezdxf.colors import aci2rgb, rgb2int

BYBLOCK, BYLAYER = 0, 256
COLOR_NAMES = {"red": 1, "yellow": 2, "green": 3, "cyan": 4, "blue": 5,
               "magenta": 6, "white": 7, "black": 7, "gray": 8, "grey": 8,
               "lightgray": 9, "lightgrey": 9}


# ----------------------------------------------------------------- rules ---
class Rule:
    """One layer and the color it should become."""

    def __init__(self, layer, aci, rgb, true_color, label):
        self.layer = layer
        self.aci = aci                # AutoCAD color number written to group 62
        self.rgb = rgb                # what the item should look like
        self.true_color = true_color  # True: also write the RGB (group 420)
        self.label = label

    def for_doc(self, doc):
        """True color needs DXF R2004 (AC1018) or later; fall back to ACI."""
        if self.true_color and doc.dxfversion < "AC1018":
            return Rule(self.layer, self.aci, tuple(aci2rgb(self.aci)), False,
                        f"color {self.aci}")
        return self


def nearest_aci(rgb):
    """Closest AutoCAD color, skipping 7 (shown black or white by background)."""
    best, best_d = 1, None
    for i in range(1, 256):
        if i == 7:
            continue
        c = aci2rgb(i)
        d = sum((a - b) ** 2 for a, b in zip(c, rgb))
        if best_d is None or d < best_d:
            best, best_d = i, d
    return best


def parse_rule(text):
    layer, sep, color = text.partition("=")
    layer, color = layer.strip(), color.strip()
    if not sep or not layer or not color:
        raise argparse.ArgumentTypeError(f"expected LAYER=COLOR, got '{text}'")
    c = color.lower().replace(" ", "")
    if c in COLOR_NAMES:
        aci = COLOR_NAMES[c]
        return Rule(layer, aci, tuple(aci2rgb(aci)), False, c)
    if c.isdigit():
        aci = int(c)
        if not 1 <= aci <= 255:
            raise argparse.ArgumentTypeError(f"color number must be 1-255, got {aci}")
        return Rule(layer, aci, tuple(aci2rgb(aci)), False, f"color {aci}")
    try:
        if c.startswith("#") and len(c) == 7:
            rgb = tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))
        else:
            rgb = tuple(int(v) for v in c.split(","))
            if len(rgb) != 3 or not all(0 <= v <= 255 for v in rgb):
                raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"unknown color '{color}': use a name, 1-255, #RRGGBB or R,G,B")
    label = f"RGB {','.join(map(str, rgb))}"
    exact = next((i for i in range(1, 256) if i != 7 and tuple(aci2rgb(i)) == rgb), None)
    if exact:
        return Rule(layer, exact, rgb, False, label)
    return Rule(layer, nearest_aci(rgb), rgb, True, label)


def rule_for(rules, layer_name):
    return rules.get(layer_name.strip().upper())


def set_color(entity_dxf, rule, keep_off=False):
    if entity_dxf.hasattr("true_color"):
        del entity_dxf.true_color
    if entity_dxf.hasattr("color_name"):
        del entity_dxf.color_name
    # negative layer color means the layer is switched off: keep that state
    off = keep_off and entity_dxf.get("color", 7) < 0
    entity_dxf.color = -rule.aci if off else rule.aci
    if rule.true_color:
        entity_dxf.true_color = rgb2int(rule.rgb)


# --------------------------------------------------------------- convert ---
def convert(doc, rules):
    """Recolor each chosen layer and everything on it.
    Returns {layer key: [items, layers]}."""
    counts = {k: [0, 0] for k in rules}
    for layer in doc.layers:
        rule = rule_for(rules, layer.dxf.name)
        if rule:
            set_color(layer.dxf, rule, keep_off=True)
            counts[rule.layer.upper()][1] += 1

    for block in doc.blocks:  # model space, paper space and block definitions
        for e in block:
            rule = rule_for(rules, e.dxf.get("layer", "0"))
            if not rule:
                continue
            # Explicit color, so software that ignores layer colors still sees it.
            set_color(e.dxf, rule)
            counts[rule.layer.upper()][0] += 1
    return counts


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


def layer_color(doc, name):
    layer = doc.layers.get(name) if doc.layers.has_entry(name) else None
    if layer is None:
        return 7
    return tuple(layer.rgb) if layer.rgb is not None else layer.color


def scan(doc, rules):
    """Walk every drawn item as it appears on screen, resolving BYLAYER,
    BYBLOCK and items inside blocks. Returns a list of problem strings."""
    problems = []
    if len(rules) == 1:
        outside = f" outside {next(iter(rules.values())).layer}"
    else:
        outside = " outside the chosen layers" if rules else ""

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
            rule = rule_for(rules, layer)
            if rule:
                if rgb != rule.rgb:
                    problems.append(f"{rule.layer} item not {rule.label} (color {color}): {desc}")
            elif is_blue(rgb):
                problems.append(f"BLUE{outside} (color {color}): {desc}")

    for layout in doc.layouts:
        walk(layout, layout.name, None, None, 0)
    return problems


# ------------------------------------------------------------------ main ---
def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    ap = argparse.ArgumentParser(
        description="Recolor DXF layers (default: ETCH to red) and scan for stray blue.")
    ap.add_argument("input_folder")
    ap.add_argument("output_folder", nargs="?")
    ap.add_argument("--set", dest="rules", action="append", type=parse_rule,
                    metavar="LAYER=COLOR",
                    help="layer and new color: a name (red), 1-255, #RRGGBB or R,G,B. "
                         "Repeat for more layers. Default: ETCH=red")
    args = ap.parse_args()
    chosen = {}
    for r in args.rules or [parse_rule("ETCH=red")]:
        chosen.setdefault(r.layer.upper(), r)  # first one wins for a repeated layer
    src = Path(args.input_folder)
    dst = Path(args.output_folder) if args.output_folder else src / "converted"
    print("Recoloring: " + ", ".join(f"{r.layer} -> {r.label}" for r in chosen.values()))

    files = sorted(p for p in src.rglob("*") if p.suffix.lower() == ".dxf"
                   and dst not in p.parents)
    if not files:
        sys.exit(f"No .dxf files found in {src}")

    failed, flagged, no_match = [], [], []
    for path in files:
        out = dst / path.relative_to(src)
        try:
            doc = ezdxf.readfile(path)
            rules = {k: r.for_doc(doc) for k, r in chosen.items()}
            counts = convert(doc, rules)
            problems = scan(doc, rules)
            out.parent.mkdir(parents=True, exist_ok=True)
            doc.saveas(out)
        except Exception as exc:  # keep going on a bad file
            failed.append(path.name)
            print(f"FAIL  {path.name}: {exc}")
            continue

        hit = [(rules[k], n) for k, n in counts.items() if n[0] or n[1]]
        status = "WARN " if problems else "OK   "
        done = ("; ".join(f"{n[0]} {r.layer} items -> {r.label}" for r, n in hit)
                if hit else "no matching layer")
        print(f"{status} {path.name}: {done}")
        for r, _ in hit:
            if r.label != chosen[r.layer.upper()].label:
                print(f"        Note: this DXF version can't store RGB, so {r.layer} "
                      f"got the nearest AutoCAD color, {r.aci}.")
        for p in problems:
            print(f"        {p}")
        if problems:
            flagged.append(path.name)
        if not hit:
            no_match.append(path.name)

    print(f"\nDone: {len(files) - len(failed)} converted, {len(failed)} failed."
          f" Output: {dst}")
    print(f"Files with no matching layer: {len(no_match)}")
    if flagged:
        print(f"\nCHECK THESE {len(flagged)} FILE(S) - stray blue, or a chosen layer "
              f"not showing its new color:")
        for name in flagged:
            print(f"  {name}")
    if failed:
        print(f"\nCOULD NOT READ {len(failed)} FILE(S):")
        for name in failed:
            print(f"  {name}")
    sys.exit(1 if (flagged or failed) else 0)


if __name__ == "__main__":
    main()
