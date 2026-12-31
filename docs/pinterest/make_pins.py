"""Render the pins in pins.py to pins/*.jpg (1000x1500) with headless Chrome.   python3 make_pins.py [id ...]"""
import html, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pins import PINS

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = "file://" + os.path.join(HERE, "..", "..", "assets", "fonts")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
# background, heading, body text, accent, panel, panel text
THEMES = {"navy": ("#0f2f45", "#fffdf8", "#f2b84b"), "green": ("#123d30", "#fffdf8", "#e9c46a"),
          "plum": ("#3a2552", "#fffdf8", "#e9c46a"), "paper": ("#f6f3ec", "#0f2f45", "#b4532f"),
          "amber": ("#f2b84b", "#15191e", "#15191e"), "terra": ("#e5876a", "#15191e", "#15191e")}
CSS = """
@font-face{font-family:AB;src:url(%(f)s/archivo-black-03526618.woff2)}
@font-face{font-family:BC;src:url(%(f)s/barlow-cond-600-7bef5cde.woff2)}
@font-face{font-family:B;font-weight:400;src:url(%(f)s/barlow-400-58ee0c68.woff2)}
@font-face{font-family:B;font-weight:600;src:url(%(f)s/barlow-600-80eea024.woff2)}
*{margin:0;padding:0;box-sizing:border-box}
body{width:1000px;height:1500px;background:var(--bg);font-family:B;color:#15191e;display:flex;flex-direction:column;padding:70px 64px 54px;overflow:hidden}
.k{font:40px BC;letter-spacing:.12em;text-transform:uppercase;color:var(--ac)}
h1{font:400 var(--hs)/1.02 AB;letter-spacing:-.015em;color:var(--hd);margin:16px 0 44px}
.card{flex:1;background:#fffdf8;border-radius:22px;padding:50px 52px;display:flex;flex-direction:column;justify-content:space-evenly;gap:22px;border:var(--bd)}
.i{display:flex;gap:30px;align-items:center;font-size:47px;line-height:1.16;font-weight:600}
.box{flex:none;width:52px;height:52px;border:5px solid #0f2f45;border-radius:10px}
.n{flex:none;width:72px;height:72px;border-radius:50%%;background:#0f2f45;color:#fffdf8;font:38px/72px AB;text-align:center}
.m b{display:block;font:44px/1.1 AB;color:#0f2f45;margin-bottom:8px}
.m span{font-size:39px;line-height:1.25}
.r{display:flex;justify-content:space-between;gap:30px;font-size:43px;font-weight:600;border-bottom:3px solid #dcd5c6;padding-bottom:20px}
.t{display:flex;justify-content:space-between;align-items:center;gap:20px;background:#0f2f45;color:#fffdf8;border-radius:14px;padding:32px 34px;font:46px/1.1 AB}
.t b{color:#f2b84b;font-weight:400}
.s{font-size:62px;line-height:1.2;font-weight:600;color:#0f2f45}
.note{font-size:36px;line-height:1.28;color:#4a4f55;border-top:3px solid #dcd5c6;padding-top:26px}
.f{display:flex;justify-content:space-between;align-items:center;margin-top:36px;font-size:36px;font-weight:600;color:var(--hd)}
.f span:last-child{color:var(--ac)}
""" % {"f": FONTS}


def e(s):
    return html.escape(s)


def body(p):
    k, b = p["kind"], p["body"]
    if k == "check":
        out = ['<div class="i"><i class="box"></i>%s</div>' % e(x) for x in b]
    elif k == "steps":
        out = ['<div class="i"><i class="n" style="font-style:normal">%d</i>%s</div>' % (n, e(x)) for n, x in enumerate(b, 1)]
    elif k == "menu":
        out = ['<div class="m"><b>%s</b><span>%s</span></div>' % (e(h), e(x)) for h, x in b]
    elif k == "rows":
        out = ['<div class="r"><span>%s</span><span>%s</span></div>' % (e(a), e(v)) for a, v in b]
        out.append('<div class="t"><span>%s</span><b>%s</b></div>' % tuple(map(e, p["total"])))
    else:
        out = ['<div class="s">%s</div>' % e(x) for x in b]
    if p.get("note"):
        out.append('<div class="note">%s</div>' % e(p["note"]))
    return "".join(out)


def render(p):
    bg, hd, ac = THEMES[p["theme"]]
    size = 112 if len(p["head"]) < 22 else 98 if len(p["head"]) < 30 else 88
    doc = ('<!doctype html><meta charset="utf-8"><style>%s</style><body style="--bg:%s;--hd:%s;--ac:%s;--hs:%dpx;--bd:%s">'
           '<div class="k">%s</div><h1>%s</h1><div class="card">%s</div><div class="f"><span>%s</span><span>jmstruijk.com</span></div>'
           % (CSS, bg, hd, ac, size, "3px solid #dcd5c6" if p["theme"] == "paper" else "0",
              e(p["kicker"]), e(p["head"]), body(p), e(p["foot"])))
    out = os.path.join(HERE, "pins", p["id"] + ".jpg")
    with tempfile.TemporaryDirectory() as tmp:
        src, png = os.path.join(tmp, "p.html"), os.path.join(tmp, "p.png")
        open(src, "w", encoding="utf-8").write(doc)
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                        "--allow-file-access-from-files", "--user-data-dir=" + os.path.join(tmp, "u"),
                        "--virtual-time-budget=4000", "--window-size=1000,1500", "--screenshot=" + png, "file://" + src],
                       capture_output=True, timeout=60)
        subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "88", png, "--out", out],
                       check=True, capture_output=True)
    return p["id"]


if __name__ == "__main__":
    want = set(sys.argv[1:])
    jobs = [p for p in PINS if not want or p["id"] in want]
    for p in jobs:
        assert len(p["title"]) <= 100 and len(p["desc"]) <= 500, p["id"]
        assert not any(c in str(p) for c in "\u2013\u2014"), p["id"]
    with ThreadPoolExecutor(4) as ex:
        print(len(list(ex.map(render, jobs))), "pins")
