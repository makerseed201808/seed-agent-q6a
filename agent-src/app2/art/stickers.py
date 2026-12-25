"""魔镜贴纸。坐标约定：两眼中心在 (500,560)，两瞳孔相距 150，头顶约 y=275，嘴约 y=715，下巴约 y=820；导出的图片上方多留 160，所以图里两眼中心在 (500,720)。
用法：python3 stickers.py 输出目录   （用本机 Chrome 渲染成透明 PNG）"""
import json, math, pathlib, sys
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from export import page, shot

DEFS = """<defs>
<filter id="b4" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="4"/></filter>
<filter id="b10" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="10"/></filter>
<filter id="drop" x="-30%" y="-30%" width="160%" height="170%"><feDropShadow dx="0" dy="8" stdDeviation="8" flood-color="#0b2236" flood-opacity="0.32"/></filter>
<linearGradient id="fur" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffb25c"/><stop offset="1" stop-color="#f0852b"/></linearGradient>
<linearGradient id="pink" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffc2cc"/><stop offset="1" stop-color="#ff8fa3"/></linearGradient>
<linearGradient id="white" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#dfe6f0"/></linearGradient>
<radialGradient id="hat" cx="0.36" cy="0.18" r="0.95"><stop offset="0" stop-color="#ffe88a"/><stop offset="0.45" stop-color="#ffc62e"/><stop offset="1" stop-color="#e79a00"/></radialGradient>
<radialGradient id="red" cx="0.36" cy="0.2" r="0.95"><stop offset="0" stop-color="#ff7a6b"/><stop offset="0.45" stop-color="#e8372c"/><stop offset="1" stop-color="#a81414"/></radialGradient>
<radialGradient id="nose" cx="0.35" cy="0.28" r="0.8"><stop offset="0" stop-color="#ff9a8a"/><stop offset="0.5" stop-color="#ee3427"/><stop offset="1" stop-color="#a81414"/></radialGradient>
<linearGradient id="gold" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe98c"/><stop offset="0.5" stop-color="#ffc42e"/><stop offset="1" stop-color="#d98d00"/></linearGradient>
<linearGradient id="steel" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f6fafd"/><stop offset="0.5" stop-color="#c4d1dc"/><stop offset="1" stop-color="#8496a6"/></linearGradient>
<linearGradient id="glass" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#bfe9ff" stop-opacity="0.55"/><stop offset="0.5" stop-color="#62c4f5" stop-opacity="0.18"/><stop offset="1" stop-color="#0079c8" stop-opacity="0.30"/></linearGradient>
<radialGradient id="dome" cx="0.5" cy="0.5" r="0.5"><stop offset="0.72" stop-color="#9fdcff" stop-opacity="0"/><stop offset="0.93" stop-color="#7cc9fb" stop-opacity="0.30"/><stop offset="1" stop-color="#e6f6ff" stop-opacity="0.55"/></radialGradient>
</defs>"""


def gear(R, r, n):
    st = 2 * math.pi / n
    pts = [(a * st + d * st, q) for a in range(n) for d, q in ((-.30, r), (-.20, R), (.20, R), (.30, r))]
    return "M" + " L".join(f"{q * math.sin(a):.1f} {-q * math.cos(a):.1f}" for a, q in pts) + " Z"


def star(R, r, n=5):
    return "M" + " L".join(f"{(R if i % 2 == 0 else r) * math.sin(i * math.pi / n):.1f} {-(R if i % 2 == 0 else r) * math.cos(i * math.pi / n):.1f}" for i in range(2 * n)) + " Z"


def mirror(s):
    return s + f'<g transform="translate(1000 0) scale(-1 1)">{s}</g>'


CAT = mirror('''<g filter="url(#drop)"><path d="M322 372 C300 290 296 196 322 142 C330 126 348 126 360 138 C408 184 448 238 470 292 C420 302 366 330 322 372 Z" fill="url(#fur)"/></g>
<path d="M346 326 C334 272 332 218 344 184 C378 218 408 256 426 292 C396 298 370 310 346 326 Z" fill="url(#pink)"/><path d="M326 340 C312 280 310 210 328 158" fill="none" stroke="#ffd9a8" stroke-width="9" stroke-linecap="round" opacity="0.9" filter="url(#b4)"/>
<g fill="none" stroke="#3a2a20" stroke-width="7" stroke-linecap="round" opacity="0.85"><path d="M424 668 C380 652 330 646 284 650"/><path d="M424 688 C380 688 330 696 286 710"/><path d="M428 706 C392 718 350 738 318 762"/></g>''') + \
    '''<path d="M470 632 C478 622 522 622 530 632 C532 648 512 668 500 670 C488 668 468 648 470 632 Z" fill="#ff7f95" stroke="#d95672" stroke-width="4"/><ellipse cx="490" cy="636" rx="10" ry="5" fill="#fff" opacity="0.8"/>'''

RABBIT = '''<g filter="url(#drop)"><path d="M392 372 C336 270 308 120 344 34 C356 8 388 8 404 34 C446 108 470 240 470 330 C446 342 414 356 392 372 Z" fill="url(#white)"/>
<path d="M608 372 C630 300 652 236 700 168 C742 112 806 98 862 122 C890 134 884 164 856 176 C790 206 720 252 690 330 C672 352 636 366 608 372 Z" fill="url(#white)"/></g>
<path d="M404 336 C366 250 344 140 364 74 C404 140 430 236 438 318 Z" fill="url(#pink)"/><path d="M640 338 C660 268 694 200 744 164 C776 142 810 138 836 144 C770 172 704 230 670 318 Z" fill="url(#pink)"/>
<path d="M472 636 C480 626 520 626 528 636 C530 650 512 668 500 670 C488 668 470 650 472 636 Z" fill="#ff8fa3" stroke="#e0687f" stroke-width="4"/>''' + \
    mirror('<g fill="none" stroke="#ffffff" stroke-width="7" stroke-linecap="round" opacity="0.95"><path d="M430 668 C390 658 340 656 300 662"/><path d="M430 688 C390 692 340 704 304 720"/></g>')

ENGINEER = f'''<g filter="url(#drop)"><path d="M296 392 C290 246 372 146 500 146 C628 146 710 246 704 392 Z" fill="url(#hat)"/>
<path d="M452 152 C444 220 444 310 450 392 L550 392 C556 310 556 220 548 152 C520 142 480 142 452 152 Z" fill="#ffd857"/><path d="M466 160 C460 230 460 310 464 386" fill="none" stroke="#fff3bd" stroke-width="10" stroke-linecap="round" opacity="0.8"/>
<path d="M262 396 C300 366 400 356 500 356 C600 356 700 366 738 396 C750 420 726 432 700 426 C640 410 580 404 500 404 C420 404 360 410 300 426 C274 432 250 420 262 396 Z" fill="url(#hat)"/></g>
<path d="M330 300 C340 240 376 200 420 184" fill="none" stroke="#fff" stroke-width="16" stroke-linecap="round" opacity="0.6" filter="url(#b4)"/>
<g transform="translate(500 300)"><circle r="56" fill="#0079c8"/><circle r="56" fill="none" stroke="#fff" stroke-width="7"/><path d="{gear(38, 29, 8)}" fill="#fff" stroke="#fff" stroke-width="4" stroke-linejoin="round"/><circle r="13" fill="#0079c8"/></g>
<g><path d="M300 548 C330 536 340 534 352 536 M700 548 C670 536 660 534 648 536" stroke="#2b3947" stroke-width="26" stroke-linecap="round"/>
<g filter="url(#drop)"><circle cx="424" cy="560" r="76" fill="none" stroke="url(#steel)" stroke-width="20"/><circle cx="576" cy="560" r="76" fill="none" stroke="url(#steel)" stroke-width="20"/></g>
<circle cx="424" cy="560" r="67" fill="url(#glass)"/><circle cx="576" cy="560" r="67" fill="url(#glass)"/>
<path d="M380 530 C390 512 406 502 424 500 M532 530 C542 512 558 502 576 500" fill="none" stroke="#fff" stroke-width="10" stroke-linecap="round" opacity="0.85"/></g>'''

SANTA = '''<g filter="url(#drop)"><path d="M322 356 C330 214 420 92 560 84 C690 78 776 156 800 268 C806 300 786 312 768 296 C736 266 704 246 676 246 C690 280 694 318 690 356 Z" fill="url(#red)"/>
<path d="M676 246 C640 214 600 200 560 204" fill="none" stroke="#8e1010" stroke-width="8" stroke-linecap="round" opacity="0.5"/>
<path d="M292 366 C286 330 312 318 340 322 C380 300 440 294 500 294 C560 294 620 300 660 322 C688 318 714 330 708 366 C712 398 688 410 660 402 C610 388 560 384 500 384 C440 384 390 388 340 402 C312 410 288 398 292 366 Z" fill="url(#white)"/>
<circle cx="788" cy="312" r="44" fill="url(#white)"/></g><path d="M372 250 C392 186 440 142 500 124" fill="none" stroke="#fff" stroke-width="16" stroke-linecap="round" opacity="0.42" filter="url(#b4)"/>
<circle cx="500" cy="644" r="40" fill="url(#nose)" filter="url(#drop)"/><ellipse cx="487" cy="629" rx="12" ry="8" fill="#fff" opacity="0.85"/>'''

ASTRO = '''<g filter="url(#drop)"><path d="M250 846 C330 902 670 902 750 846 L786 922 C700 984 300 984 214 922 Z" fill="url(#white)"/><path d="M232 890 C330 946 670 946 768 890" fill="none" stroke="#0079c8" stroke-width="18"/></g>
<circle cx="500" cy="560" r="332" fill="url(#dome)"/><circle cx="500" cy="560" r="332" fill="none" stroke="url(#white)" stroke-width="36"/><circle cx="500" cy="560" r="312" fill="none" stroke="#7d93a6" stroke-width="4" opacity="0.6"/><circle cx="500" cy="560" r="351" fill="none" stroke="#9fb2c2" stroke-width="4" opacity="0.7"/>
<path d="M262 470 C290 370 370 292 470 272" fill="none" stroke="#fff" stroke-width="26" stroke-linecap="round" opacity="0.75"/><path d="M250 540 C250 526 251 514 253 502" fill="none" stroke="#fff" stroke-width="26" stroke-linecap="round" opacity="0.6"/>
<g filter="url(#drop)"><rect x="112" y="490" width="74" height="150" rx="34" fill="url(#white)"/><rect x="814" y="490" width="74" height="150" rx="34" fill="url(#white)"/><circle cx="149" cy="565" r="20" fill="#ff5a36"/><circle cx="851" cy="565" r="20" fill="#0079c8"/>
<path d="M850 490 L850 356" stroke="#9fb2c2" stroke-width="14" stroke-linecap="round"/><circle cx="850" cy="344" r="26" fill="url(#nose)"/></g>'''

ROBOT = '''<g filter="url(#drop)"><path d="M268 560 C262 400 350 296 500 296 C650 296 738 400 732 560" fill="none" stroke="url(#steel)" stroke-width="40" stroke-linecap="round"/>
<path d="M500 290 L500 186" stroke="#8496a6" stroke-width="16" stroke-linecap="round"/><circle cx="500" cy="164" r="38" fill="#ff5a36"/><ellipse cx="487" cy="149" rx="12" ry="9" fill="#fff" opacity="0.85"/>
<rect x="214" y="500" width="84" height="136" rx="34" fill="#0079c8"/><rect x="702" y="500" width="84" height="136" rx="34" fill="#0079c8"/><rect x="232" y="524" width="22" height="88" rx="11" fill="#7cc9fb"/><rect x="746" y="524" width="22" height="88" rx="11" fill="#7cc9fb"/></g>
<g><rect x="316" y="488" width="368" height="140" rx="62" fill="#0b2a44" opacity="0.62"/><rect x="316" y="488" width="368" height="140" rx="62" fill="none" stroke="url(#steel)" stroke-width="16"/>
<g fill="#5ff0ff"><rect x="382" y="528" width="66" height="60" rx="22"/><rect x="552" y="528" width="66" height="60" rx="22"/></g><g fill="#5ff0ff" opacity="0.5" filter="url(#b10)"><rect x="374" y="520" width="82" height="76" rx="26"/><rect x="544" y="520" width="82" height="76" rx="26"/></g>
<path d="M344 520 C352 504 368 498 392 498" fill="none" stroke="#fff" stroke-width="9" stroke-linecap="round" opacity="0.7"/></g>'''

CROWN = f'''<g filter="url(#drop)"><path d="M316 366 L286 196 L388 268 L432 142 L500 244 L568 142 L612 268 L714 196 L684 366 C620 392 380 392 316 366 Z" fill="url(#gold)" stroke="#d98d00" stroke-width="5" stroke-linejoin="round"/>
<circle cx="286" cy="188" r="20" fill="#ffe98c"/><circle cx="432" cy="132" r="22" fill="#ffe98c"/><circle cx="568" cy="132" r="22" fill="#ffe98c"/><circle cx="714" cy="188" r="20" fill="#ffe98c"/></g>
<path d="M320 352 C390 376 610 376 680 352" fill="none" stroke="#fff3bd" stroke-width="10" opacity="0.8"/>
<g stroke="#fff" stroke-width="6"><path d="M500 280 L530 314 L500 348 L470 314 Z" fill="#ff5a36"/><circle cx="398" cy="318" r="22" fill="#0079c8"/><circle cx="602" cy="318" r="22" fill="#3AAA4A"/></g>
''' + "".join(f'<path d="{star(s, s * .32, 4)}" transform="translate({x} {y})" fill="#fff6c9" stroke="#ffc42e" stroke-width="3"/>' for x, y, s in ((210, 300, 34), (800, 330, 40), (850, 200, 24), (160, 170, 22))) + \
    mirror('<g transform="translate(352 668) rotate(-10) scale(0.62)"><path d="M0 40 C-60 0 -52 -48 -20 -48 C-4 -48 0 -34 0 -28 C0 -34 4 -48 20 -48 C52 -48 60 0 0 40 Z" fill="#ff7f95" opacity="0.92"/></g>')

SETS = {"cat": CAT, "rabbit": RABBIT, "engineer": ENGINEER, "santa": SANTA, "astro": ASTRO, "robot": ROBOT, "crown": CROWN}

FX = {  # 张嘴时喷出来的小东西，画布 160x160
    "leaf": '<path d="M36 128 C20 60 70 22 134 26 C140 92 104 142 36 128 Z" fill="#4fc262"/><path d="M36 128 C60 96 88 70 116 46" fill="none" stroke="#d6f7d6" stroke-width="7" stroke-linecap="round"/>',
    "fish": '<path d="M20 80 C44 36 100 36 122 76 L148 50 C152 72 152 90 148 112 L122 86 C100 124 44 124 20 80 Z" fill="#39B0E3"/><circle cx="52" cy="72" r="9" fill="#16121f"/><path d="M78 58 C88 72 88 90 78 104" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round" opacity="0.8"/>',
    "carrot": '<path d="M30 134 C44 86 74 58 104 58 C116 74 100 112 30 134 Z" fill="#ff7a2f"/><path d="M104 58 C106 34 120 22 134 20 M106 60 C124 46 138 46 146 50 M104 58 C96 38 100 26 108 16" fill="none" stroke="#3AAA4A" stroke-width="11" stroke-linecap="round"/><path d="M62 98 L74 108 M80 80 L90 90" stroke="#d9571a" stroke-width="5" stroke-linecap="round"/>',
    "gear": f'<g transform="translate(80 80)"><path d="{gear(62, 47, 8)}" fill="#0079c8" stroke="#0079c8" stroke-width="8" stroke-linejoin="round"/><circle r="22" fill="#fff"/></g>',
    "snow": '<g transform="translate(80 80)" stroke="#fff" stroke-width="10" stroke-linecap="round" fill="none">' + "".join(f'<g transform="rotate({a})"><path d="M0 0 L0 -58 M0 -36 L-16 -52 M0 -36 L16 -52"/></g>' for a in range(0, 360, 60)) + '</g>',
    "star": f'<g transform="translate(80 84)"><path d="{star(62, 28)}" fill="#ffc42e" stroke="#ffc42e" stroke-width="12" stroke-linejoin="round"/><path d="M-20 -24 C-12 -34 -4 -38 4 -40" fill="none" stroke="#fff" stroke-width="7" stroke-linecap="round" opacity="0.8"/></g>',
    "bolt": '<path d="M92 14 L36 92 L74 92 L62 146 L124 64 L84 64 Z" fill="#5ff0ff" stroke="#0079c8" stroke-width="7" stroke-linejoin="round"/>',
    "heart": '<path d="M80 138 C10 90 18 32 56 32 C72 32 80 46 80 54 C80 46 88 32 104 32 C142 32 150 90 80 138 Z" fill="#ff5a78"/><ellipse cx="52" cy="60" rx="12" ry="8" transform="rotate(-35 52 60)" fill="#fff" opacity="0.8"/>',
}

if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    jobs = [(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -160 1000 1160" width="1000" height="1160">{DEFS}{s}</svg>', out / f"s_{k}.png", 1000, 1160) for k, s in SETS.items()]
    jobs += [(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 160" width="160" height="160">{s}</svg>', out / f"fx_{k}.png", 160, 160) for k, s in FX.items()]
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(lambda j: shot(page(j[0]), *j[1:]), jobs))
    # 种子菌帽：直接用角色的伞盖和嫩芽（先运行 export.py，把它的输出目录作为第二个参数）
    m = pathlib.Path(sys.argv[2]); pos = json.loads((m / "layers.json").read_text())
    c = Image.new("RGBA", (1000, 1390))
    for k in ("sprout", "cap"):
        c.alpha_composite(Image.open(m / f"m_{k}.png").convert("RGBA"), tuple(pos[k]))
    c = c.crop((0, 90, 1000, 830)).resize((700, 518), Image.LANCZOS)  # 伞盖宽约 580，伞沿压在额头上
    s = Image.new("RGBA", (1000, 1160))
    s.alpha_composite(c, (150, 100))
    s.save(out / "s_seed.png")
    print(sorted(p.name for p in out.glob("*.png")))
