#!/usr/bin/env python3
"""The kit's two made files (docs/program-kit-spec.md 1):

    python tools/app/ui/kit/build.py           writes tokens.css (from tokens.json) and brand.js (from brand/)
    python tools/app/ui/kit/build.py --check   writes nothing; exits 1 if either file differs from what it would write

tokens.css: every token of tokens.json as a CSS custom property; day on :root, night both under the system's dark
setting (when no theme is forced) and under :root[data-theme="dark"].
brand.js: the approved logos for day and night, embedded as they are (never edited), and the layer of the mark's
light: brand/make-logos.py's own mark(), each link's path with only a class and pathLength="100" added, placed by
the viewBox and the transform read out of the approved logo. The build stops unless that drawing, its additions
taken out again, equals brand/deepnile-mark.svg byte for byte (the design spec's section 6).
"""
import base64
import importlib.util
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
BRAND = os.path.join(ROOT, "brand")
ADD = ' class="dn-lnk" pathLength="100"'
UID = "DNLPUID"  # replaced per instance by kit.js, so that two logos on one page never share a mask's id


def read(path, newline=None):
    with io.open(path, encoding="utf-8", newline=newline) as f:
        return f.read()


def tokens_css(tk):
    def block(sel, theme, indent):
        pad = " " * indent
        lines = [f"{pad}{sel}{{"]
        for k, v in tk["colour"][theme].items():
            lines.append(f"{pad}  --{k}: {v};")
        th = tk["theme"][theme]
        ink = tk["colour"][theme]["shadow-ink"]
        r, g, b = (int(ink[i:i + 2], 16) for i in (1, 3, 5))
        lines.append(f"{pad}  --shadow: 0 8px 28px rgb({r} {g} {b} / {th['shadow-strength']});")
        lines.append(f"{pad}  --show-day: {th['show-day']};")
        lines.append(f"{pad}  --show-night: {th['show-night']};")
        lines.append(f"{pad}  color-scheme: {th['scheme']};")
        lines.append(f"{pad}}}")
        return lines

    out = ["/* Made by tools/app/ui/kit/build.py from tokens.json. Do not edit: edit tokens.json and build again. */"]
    rest = [":root{"]
    t = tk["type"]
    rest.append(f"  --f-latin: {t['family']['latin']};")
    rest.append(f"  --f-arabic: {t['family']['arabic']};")
    rest.append(f"  --f-code: {t['family']['code']};")
    for k, v in t["size"].items():
        rest.append(f"  --fs-{k}: {v};")
    for k, v in t["line"].items():
        rest.append(f"  --lh-{k}: {v};")
    for k, v in t["stretch"].items():
        rest.append(f"  --stretch-{k}: {v};")
    for k, v in tk["space"].items():
        rest.append(f"  --sp-{k}: {v};")
    for k, v in tk["radius"].items():
        rest.append(f"  --r-{k}: {v};")
    for k, v in tk["size"].items():
        rest.append(f"  --size-{k}: {v};")
    for k, v in tk["motion"].items():
        rest.append(f"  --m-{k}: {v};")
    rest.append("  --f-ui: var(--f-latin);")
    rest.append("  --lh: var(--lh-latin);")
    rest.append("  --lh-head: var(--lh-head-latin);")
    rest.append("  --dirsign: 1;")
    rest.append("}")
    out += block(":root", "day", 0)
    out += rest
    out.append("@media (prefers-color-scheme: dark){")
    out += block(':root:not([data-theme="light"])', "night", 2)
    out.append("}")
    out += block(':root[data-theme="dark"]', "night", 0)
    out.append("/* a part that always wears the day colours, whatever the theme: the recovery sheet (program-spec 32) */")
    out += block(".dn-always-day", "day", 0)
    out.append(':root[lang="ar"]{')
    out.append("  --f-ui: var(--f-arabic);")
    out.append("  --lh: var(--lh-arabic);")
    out.append("  --lh-head: var(--lh-head-arabic);")
    out.append("}")
    out.append(':root[dir="rtl"]{')
    out.append("  --dirsign: -1;")
    out.append("}")
    return "\n".join(out) + "\n"


def brand_module():
    spec = importlib.util.spec_from_file_location("make_logos", os.path.join(BRAND, "make-logos.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def light_layer(mk):
    """The mark's own drawing with each link marked for the light; nothing else differs."""
    inner = mk.mark("currentColor", UID)
    head, body = inner.split("</defs>")
    assert body.count("<path ") == 4, "the mark has four links"
    return head + "</defs>" + body.replace("<path ", "<path" + ADD + " ")


def check_light(mk, inner):
    """The light's drawing, its additions taken out and coloured as the approved file, must be that file."""
    plain = inner.replace(ADD, "").replace(UID, "dn").replace("currentColor", mk.C["lapis"])
    approved = read(os.path.join(BRAND, "deepnile-mark.svg"), newline="")
    if mk.svg("0 0 128 128", plain) != approved:
        raise SystemExit("the light's drawing, its additions removed, is not brand/deepnile-mark.svg byte for byte")


def placement(path):
    src = read(path)
    box = re.search(r'viewBox="([^"]+)"', src).group(1)
    place = re.search(r'<g transform="([^"]+)">', src).group(1)
    return box, place


def brand_js():
    mk = brand_module()
    inner = light_layer(mk)
    check_light(mk, inner)
    day, night = os.path.join(BRAND, "deepnile-logo.svg"), os.path.join(BRAND, "deepnile-logo-dark.svg")
    pd, pn = placement(day), placement(night)
    if pd != pn:
        raise SystemExit("the day and night logos place the mark differently; the light could not lie on both")
    box, place = pd
    layer = f'<svg class="dn-lpass" viewBox="{box}" aria-hidden="true"><g transform="{place}">{inner}</g></svg>'

    def uri(p):
        with open(p, "rb") as f:
            return "data:image/svg+xml;base64," + base64.b64encode(f.read()).decode()

    # "mark": the same checked drawing alone, for the installer's opening (design spec 9d): its links drawn in turn
    data = {"logoDay": uri(day), "logoNight": uri(night), "light": layer, "mark": inner, "uid": UID}
    return ("/* Made by tools/app/ui/kit/build.py from brand/ (the approved files, unedited). Do not edit. */\n"
            "window.DN_BRAND = " + json.dumps(data, indent=1, ensure_ascii=True) + ";\n")


def made():
    tk = json.loads(read(os.path.join(HERE, "tokens.json")))
    return {"tokens.css": tokens_css(tk), "brand.js": brand_js()}


def main():
    check = "--check" in sys.argv[1:]
    bad = 0
    for name, text in made().items():
        path = os.path.join(HERE, name)
        old = read(path, newline="") if os.path.exists(path) else None
        if check:
            same = old == text
            print(f"{name}: {'same' if same else 'DIFFERS'}")
            bad += not same
        else:
            with io.open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            print(f"{name}: {len(text)} bytes{'' if old != text else ' (unchanged)'}")
    if check and bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
