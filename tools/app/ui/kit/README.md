# The DeepNile program's kit

The parts every screen of the program is built from. The design is `docs/program-design-spec.md`; what the kit is
and what it promises is `docs/program-kit-spec.md`.

## Use it
```html
<link rel="stylesheet" href="fonts/fonts.css">
<link rel="stylesheet" href="tokens.css">
<link rel="stylesheet" href="kit.css">
<script src="brand.js"></script>
<script src="kit.js"></script>
```
- Day is the default; `data-theme="dark"` or `"light"` on `<html>` forces one; with none the system decides.
- `lang="ar" dir="rtl"` on `<html>` gives Arabic type and mirrors what mirrors.
- `class="dn-always-day"` on a part keeps the day colours whatever the theme (the recovery sheet, printed).
- `<dn-mark>` is the mark alone (brand.js's checked drawing); `open()` draws its links in turn (the installer's
  opening), the attribute `light` runs the light while work goes on.
- Classes and elements all begin with `dn-`. The gallery (`gallery.html`) shows each one in every state.

## Change it
- A colour, a size, a duration: edit `tokens.json`, then `python tools/app/ui/kit/build.py`. Never edit
  `tokens.css` or `brand.js` by hand.
- After any change: `python tools/app/test/test_kit.py` (KT1 to KT10). Nothing is merged while one fails.
- No colour is ever written in `kit.css`, `kit.js` or `gallery.html` (KT4).
- The mark and the name come only from `brand/`, unedited (KT8).

## See it
`python -m http.server 47311 --bind 127.0.0.1 --directory tools/app/ui/kit`, then open
`http://127.0.0.1:47311/gallery.html`.

The fonts are Cairo, Open Sans and JetBrains Mono under the SIL Open Font License 1.1 (`fonts/OFL-*.txt`; where each
file came from is `fonts/SOURCES.md`).
