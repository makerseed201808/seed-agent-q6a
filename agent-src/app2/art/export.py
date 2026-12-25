"""把 mascot.svg 按图层导出成透明 PNG（用本机 Chrome 渲染，阴影和高光才完整）。用法：python3 export.py 输出目录"""
import json, pathlib, subprocess, sys, tempfile
CH = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
HERE = pathlib.Path(__file__).parent

def shot(html, out, w, h, scale=1):
    with tempfile.TemporaryDirectory() as d:
        f = pathlib.Path(d) / "a.html"
        f.write_text(html, encoding="utf-8")
        subprocess.run([CH, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={d}/p", f"--force-device-scale-factor={scale}",
                        "--default-background-color=00000000", f"--window-size={w},{h}", f"--screenshot={out}", f.as_uri()],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)

def page(svg, css=""):
    return f"<!doctype html><meta charset=utf-8><style>html,body{{margin:0;background:transparent}}{css}</style>{svg}"

if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    svg = (HERE / "mascot.svg").read_text(encoding="utf-8")
    ids = ["shadow", "body", "armL", "armR", "sprout", "cap", "face"]
    from concurrent.futures import ThreadPoolExecutor
    jobs = {"mascot_all": []} | {f"m_{i}": [x for x in ids if x != i] for i in ids if i != "face"}
    jobs["mascot_noface"] = ["face"]
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(lambda kv: shot(page(svg, "".join(f"#{x}{{display:none}}" for x in kv[1])), out / f"{kv[0]}.png", 1000, 1390), jobs.items()))
    # 每层裁掉透明边，把位置写进 layers.js，QML 按位置拼回去
    from PIL import Image
    rows, pos = [], {}
    for i in ids[:-1]:
        im = Image.open(out / f"m_{i}.png").convert("RGBA"); b = im.getbbox(); im.crop(b).save(out / f"m_{i}.png", optimize=True)
        pos[i] = b[:2]
        rows.append(f'    {i}: {{x: {b[0]}, y: {b[1]}, w: {b[2]-b[0]}, h: {b[3]-b[1]}}}')
    (out / "layers.js").write_text("// 由 art/export.py 生成：种子菌各图层在 1000x1390 画布里的位置\n.pragma library\nvar L = {\n" + ",\n".join(rows) + "\n}\n", encoding="utf-8")
    (out / "layers.json").write_text(json.dumps(pos))
