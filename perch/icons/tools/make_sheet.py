import re, pathlib, sys, cairosvg
icons = sorted(pathlib.Path("icons").glob("perch-*-symbolic.svg"))
cw, ch, cols = 150, 190, 6
rows = -(-len(icons)//cols)
W, H = cols*cw, rows*ch
o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="sans-serif">',
     f'<rect width="{W}" height="{H}" fill="#fafafa"/>']
for i, f in enumerate(icons):
    d = re.search(r' d="([^"]+)"', f.read_text()).group(1)
    x, y = (i%cols)*cw, (i//cols)*ch
    name = f.stem.replace("perch-","").replace("-symbolic","")
    o.append(f'<g transform="translate({x},{y})">')
    o.append(f'<rect x="6" y="6" width="138" height="178" rx="10" fill="#fff" stroke="#ddd"/>')
    o.append(f'<rect x="19" y="14" width="112" height="112" rx="8" fill="#242424"/>')
    o.append(f'<g transform="translate(27,22) scale(6)"><path fill="#bebebe" fill-rule="evenodd" d="{d}"/></g>')
    o.append(f'<rect x="19" y="134" width="53" height="24" rx="4" fill="#242424"/><g transform="translate(37,138)"><path fill="#bebebe" fill-rule="evenodd" d="{d}"/></g>')
    o.append(f'<rect x="78" y="134" width="53" height="24" rx="4" fill="#f6f5f4" stroke="#ddd"/><g transform="translate(97,138)"><path fill="#2e3436" fill-rule="evenodd" d="{d}"/></g>')
    o.append(f'<text x="75" y="175" font-size="11" text-anchor="middle" fill="#333">{name}</text></g>')
o.append('</svg>')
pathlib.Path("preview/icon-sheet.svg").write_text("\n".join(o))
cairosvg.svg2png(url="preview/icon-sheet.svg", write_to="preview/icon-sheet.png", scale=1.5)
