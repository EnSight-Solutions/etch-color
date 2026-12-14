# DXF Line Recolor Tool

A web page that allows you to modify the line colors of a DXF file by layer name and color. It also flags any blue lines outside the ETCH layer.

- ETCH → red is the default. You can choose any layer and any color (a standard AutoCAD color, an AutoCAD color number from 1 to 255, or a custom RGB color), and recolor several layers at once.
- Runs entirely in the browser. Files are never uploaded anywhere.
- Handles many files at once, or a whole folder, and downloads them as a ZIP.
- Shows a preview of each part with the etch lines in red.
- Only the color codes in each file change. Geometry, layers, units and file names stay the same.

## Files

| File | What it is |
|---|---|
| `index.html` | The whole web page. No build step. |
| `assets/grid-bg.png` | Background image for the drop area. Keep it next to `index.html`. |
| `etch_to_red.py` | The same conversion and check as a Python script, for batch runs on your own computer. Needs `pip install ezdxf`. |

## GitHub Page Edition

You can go to https://ensight-solutions.github.io/etch-color to access this converter.

## Run the Python version

If you'd like to run this locally, download `etch_to_red.py`, then run the following command:
```
pip install ezdxf
python etch_to_red.py "path/to/dxf_folder"
```

Converted copies go to a `converted` subfolder. The originals are never changed.

To recolor a different layer, or use a different color, add `--set LAYER=COLOR` (repeat it for more layers). COLOR can be a name (`red`, `yellow`, `green`, `cyan`, `blue`, `magenta`, `white`, `gray`, `lightgray`), an AutoCAD color number (`1` to `255`), or an RGB color (`#00A0FF` or `0,160,255`):

```
python etch_to_red.py "path/to/dxf_folder" --set ETCH=red --set SCRIBE=#00A0FF
```
