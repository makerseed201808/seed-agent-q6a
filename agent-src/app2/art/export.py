"""用本机 Chrome 把 SVG 渲染成透明 PNG，阴影和高光才完整（stickers.py 用）。"""
import pathlib, subprocess, tempfile
CH = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

def shot(html, out, w, h, scale=1):
    with tempfile.TemporaryDirectory() as d:
        f = pathlib.Path(d) / "a.html"
        f.write_text(html, encoding="utf-8")
        subprocess.run([CH, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={d}/p", f"--force-device-scale-factor={scale}",
                        "--default-background-color=00000000", f"--window-size={w},{h}", f"--screenshot={out}", f.as_uri()],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)

def page(svg, css=""):
    return f"<!doctype html><meta charset=utf-8><style>html,body{{margin:0;background:transparent}}{css}</style>{svg}"
