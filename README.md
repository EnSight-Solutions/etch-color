# DXF Etch Converter

A web page that sets everything on a DXF file's **ETCH** layer to red, so cutting software reads it as etch rather than cut. It also flags any blue lines outside the ETCH layer.

- Runs entirely in the browser. Files are never uploaded anywhere.
- Handles many files at once, or a whole folder, and downloads them as a ZIP.
- Shows a preview of each part with the etch lines in red.
- Only the color codes in each file change. Geometry, layers, units and file names stay the same.

## Files

| File | What it is |
|---|---|
| `index.html` | The whole web page. No build step and no other files needed. |
| `etch_to_red.py` | The same conversion and check as a Python script, for batch runs on your own computer. Needs `pip install ezdxf`. |

## Publish on GitHub Pages

1. Create a new repository on GitHub, for example `dxf-etch-converter`. It must be **public** for free GitHub Pages. Private repositories need a paid GitHub plan.
2. Upload `index.html`, `etch_to_red.py` and this `README.md` to the repository (**Add file › Upload files**, then **Commit changes**).
3. Go to **Settings › Pages**. Under **Build and deployment**, set **Source** to **Deploy from a branch**, choose the `main` branch and the `/ (root)` folder, and click **Save**.
4. After a minute or two the page is live at `https://<your-github-account>.github.io/dxf-etch-converter/`. Send that link to suppliers.

To update the page later, upload a new `index.html` to the repository. GitHub republishes it automatically.

## Run the Python version

```
pip install ezdxf
python etch_to_red.py "path/to/dxf_folder"
```

Converted copies go to a `converted` subfolder. The originals are never changed.
