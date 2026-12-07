# DeepNile: the program's kit: specification (draft 1, 24 Nov 2026; plan 10.1's CODE and TESTS)

Written 24 Nov 2026 (17:40 by the PC's clock), on the founder's word «أيوه، ابدأ» to stage A's first piece (plan 10a,
section 8b, 07:36). The kit turns the approved design (docs\program-design-spec.md, sections 2 to 9d) into files the
program is built from: one source of tokens, the fonts, the components, the brand's mark with its light, a gallery
of every component in every state, and an automatic suite. It adds no design of its own: where the design spec says
nothing, the kit says so (section 9) and leaves it for the design. Plain HTML, CSS and JavaScript, no framework, no
build tool beyond Python's standard library; nothing is downloaded (section 7).

## ملخص بالعربي
- ده الملف اللي بيحدد "القطع الجاهزة" للبرنامج: الألوان والخطوط والزراير والسلسلة والنور والأيقونات وباقي
  المكوّنات اللي اتصممت، مكتوبة مرة واحدة ويتبني منها كل شاشة.
- كل لون مكتوب في ملف واحد بس (tokens.json)، وأي ملف تاني بياخده منه. الاختبار بيتأكد إن مفيش لون مكتوب برّه.
- العلامة والاسم بيتاخدوا من ملفات brand\ زي ما هم، والنور طبقة فوقهم، والاختبار بيتأكد إنهم ما اتغيروش ولا بايت.
- فيه صفحة بتعرض كل قطعة في كل حالاتها، نهاري وليلي، عربي وإنجليزي. ودي اللي هتراجعها.
- عشر اختبارات بتشتغل لوحدها بعد أي تعديل. اللي لسه ما اتصممش (زي صندوق الكود والقوائم الكبيرة) مكتوب في القسم 9
  ومش هيتعمل من دماغي.

## 1. The files
| File | What it is | Made by |
|---|---|---|
| `tools\app\ui\kit\tokens.json` | every token: colours (day and night), type, space, radii, sizes, motion, the pairs KT1 checks | by hand: the one source |
| `tools\app\ui\kit\tokens.css` | the same tokens as CSS custom properties | `build.py` (never by hand) |
| `tools\app\ui\kit\brand.js` | the approved logo for day and for night, unedited, and the layer of the mark's light | `build.py` from brand\ |
| `tools\app\ui\kit\fonts\` | Cairo, Open Sans, JetBrains Mono (woff2), their licences, `fonts.css`, `SOURCES.md` | copied byte for byte from downloads\sites\shared\fonts\ |
| `tools\app\ui\kit\kit.css` | the base and every component, in token values only | by hand |
| `tools\app\ui\kit\kit.js` | the icons, the chain, the pass, the choice's marker, the gauge, the logo's light, the custom elements | by hand |
| `tools\app\ui\kit\gallery.html` | every component in every state, both themes, both directions, both languages | by hand |
| `tools\app\ui\kit\build.py` | writes tokens.css and brand.js; `--check` only compares and fails on a difference | by hand |
| `tools\app\ui\kit\README.md` | how to use the kit, in a few lines | by hand |
| `tools\app\test\test_kit.py` | KT1 to KT12 (section 6) | by hand |

A page uses the kit with four lines: `fonts/fonts.css`, `tokens.css`, `kit.css`, then `brand.js` and `kit.js`.
Every class and element of the kit begins with `dn-`, so a page's own names never collide with it.

## 2. Tokens (`tokens.json`)
- `colour.day` and `colour.night`: the fourteen colours of the design spec's section 2, exactly, under the same
  names (`ground`, `ground-2`, `ground-3`, `text`, `text-2`, `text-3`, `brand`, `on-brand`, `pass`, `rule`, `ok`,
  `warn`, `bad`, `off`), plus `shadow-ink` (the colour of the one soft shadow: the text colour of day, black at
  night), the shadow's strength for each theme, and `key` (the ground of a key's chip on a main button, used at 18%:
  white in both themes, as the fourth prototype drew it; found by KT1, round P1).
- `type`: the three families with their fallbacks; the sizes and line heights of section 3 (Latin and Arabic).
- `space`: 4, 8, 12, 16, 24, 32, 48, 64. `radius`: `link` 999 px, `panel` 24 px. `size`: control 40, control in a
  card 36, round icon button 32, row 36, switch 46 by 26, icon 18 (drawn on a 20 grid), focus ring 2 and 2 away.
- `motion`: the two curves (`pass`, `out`); press 120 ms; one pass round a button 340 ms; a waiting button 1,100 ms a
  turn; the choice's marker 220 ms; the chain's pass 520 ms a link, handed over at 42% of a link, 300 ms of rest; the
  mark's light 420 ms a link and 900 ms of rest; the fill 300 ms; a colour change 200 ms.
- `pairs`: every text-on-ground and shape-on-ground pair the components use, each with its kind: `text` (AA 4.5),
  `large` (3.0, text of 24 px, or 18.7 px and bold), `shape` (3.0, a control's edge or a state's dot), `hint` (no
  floor; named, and never carries meaning).
- Day is `:root`; night is both `@media (prefers-color-scheme: dark)` under `:root:not([data-theme="light"])` and
  `:root[data-theme="dark"]`, as the prototypes do, so that "day, night, as the system" works with no script.

## 3. The components
Every component exists in both themes and both directions. The states of section 7 of the design spec are: rest,
hover, focus, pressed, off, waiting. In the gallery a state that needs the pointer is also shown fixed by a class
(`is-hover`, `is-focus`, `is-pressed`) that the CSS treats exactly as the real state; the program never sets them.

| Component | Markup | States and behaviour | Design spec |
|---|---|---|---|
| button: main, second, quiet, removes | `<button class="dn-btn dn-main">` (`dn-second`, `dn-quiet`, `dn-removes`); sizes `dn-small` (32), in a card `dn-card-size` (36); `dn-wide` | hover: a ground (quiet) or a darker tone by `color-mix` with the text colour (main); focus: the outline; pressed: 98% for 120 ms and one pass round its outline (340 ms); off: `disabled`, at 45%; waiting: `aria-busy="true"`, the pass goes round, 1.1 s a turn, until it is false | 7; 6 |
| round icon button | `<button class="dn-btn dn-round" aria-label="…"><dn-icon name="…"></dn-icon></button>` | as a button; its words on hover (`title`) and for a screen reader (`aria-label`) | 9c |
| choice of a few | `<dn-choice>` holding `<button data-v="…">`; `vertical` for the column form | the chosen one has `aria-pressed="true"`; the marker (a link's outline) slides to it in 220 ms; keys: arrows move the choice; fires `change` with `detail.value`; the marker is placed again when the size changes or the fonts arrive | 7 |
| switch | `<label class="dn-switch"><input type="checkbox" role="switch"><span class="dn-track"></span></label>` | on: filled with the brand colour, the knob at the end side; off (`disabled`): 45%; focus on the track | 7 |
| state chip | `<span class="dn-chip"><i class="dn-dot"></i>words</span>`; dots `dn-dot` (answering, green), `dn-dot dn-not` (an empty ring), `dn-dot dn-waits` (brand) | never colour alone: words always beside | 7 |
| chip that opens a menu | `<button class="dn-chip">` with an icon, words and `<dn-icon name="chev">` | hover: a darker ground; `aria-expanded` | 9b |
| tag | `<span class="dn-tag">example</span>` | none | 7 |
| field | `<input class="dn-field">`; with an icon: `<span class="dn-search"><dn-icon name="search"></dn-icon><input class="dn-field"></span>` | no outline until focus | 7 |
| menu | `<div class="dn-menu" role="menu">` with `<button class="dn-menu-row" role="menuitemradio">` holding `<b>`, `<small>`, `<span class="dn-end">` (a value or the keys) and an optional `<dn-icon>` | hover: a ground; chosen: `aria-checked="true"` draws a link's outline; not available: `aria-disabled="true"`, its title in the hint colour and its line saying why | 7; DS-10 |
| keys | `<span class="dn-keys"><kbd>Ctrl</kbd><kbd>N</kbd></span>` | always left to right | 8 |
| notice | `<div class="dn-notice">` with `<b>`, `<p>`, one button and a close button | said once; narrow: the button goes under | 7; DS-18 |
| warning card | `<div class="dn-warn">` | a 2-px edge in `--warn`, words in the text colour | 9b |
| the user's message, an answer | `<div class="dn-me">`, `<div class="dn-answer">` | none | 7 |
| line of status | `<div class="dn-status">`: a `<dn-chain>`, a title, the counts by kind, a hint line, a tag | the chain passes while an answer is written | 7; DS-8 |
| the input | `<div class="dn-input">`: `<textarea class="dn-input-text">`, then `<div class="dn-input-bar">` holding `<div class="dn-input-opts">` (the chips and the price, which wrap) and `<button class="dn-send">` (which never wraps) | send becomes stop in place (`data-state="stop"`); its grey words come from the page | 7; DS-2, DS-17, DS-20 |
| row of a list | `<button class="dn-row">` with words; `aria-current="true"` when chosen; `<i class="dn-dot dn-waits">` when it waits | hover: `--ground-3` | 7; DS-5 |
| figure | `<div class="dn-figure"><b>54</b><small>unit</small><span class="dn-tag">…</span></div>` | figures in Open Sans, tabular, narrowed to 78% | 7; DS-15 |
| fill | `<div class="dn-fill" style="--v:.6"><i></i></div>` | grows in 300 ms; mirrors | 7 |
| card | `<section class="dn-card">` | a panel of 24 px on `--ground-2` | 4 |
| row of a setting | `<div class="dn-setting">` with `<b>`, `<small>` and its control; `dn-na` when it cannot be used here | | 9b |
| the gauge | `<dn-gauge min="0" max="10" value="3" floor="1" label="…" floor-label="…">` | a range input that fills in the brand colour, a tick and words at the floor; fires `input` and `change`; arrows and Page keys; mirrors | 7; 9b |
| a model's parts | `<dn-parts count="10" on="0,1,2" half="">` | lit parts in the brand colour, the rest faint | 9b |
| the six digits | `<span class="dn-code">482 913</span>` | left to right always | 9b2 |
| icon | `<dn-icon name="search" label="Search">`; `mirror` for an icon that points to a side | without `label` it is hidden from a screen reader | 9c |
| the chain | `<dn-chain links="3" r="18" inside="13,13,14" names="…" focus="1" running>` | the mark's ratios (section 5 of the design spec); `running` makes the pass run; `focus` draws the other links faint and their light in the brand colour; methods `draw(k)`, `flash(k)` | 5; 6 |
| the logo | `<dn-logo light>` | the approved logo, day or night by the theme; `light` makes the light run round the mark | 6 |

## 4. The pass, the light and "reduce motion"
- One pass (340 ms) on every press of a `dn-btn`; never on hover. A waiting button passes until it stops waiting.
- The chain's pass runs only while `running` is set; it never stops under the pointer (design spec 6).
- The logo's light runs only while `light` is set: the program sets it while work passes (the founder, 24 Nov:
  «وقت الشغل بس»).
- **Reduce motion** is the system's setting, read live (a change while the program runs takes effect at once): no
  pass, no draw, no light, no slide; values change and the marker jumps. Every transition of the kit is 0 then.

## 5. Invariants (each is checked by a test in section 6)
- K-I1. Every colour a component shows is a token; no colour is written anywhere else (KT4). The two values of a
  mask (where to show, where to cut) are the only literals, named once in kit.js.
- K-I2. tokens.css is exactly what build.py makes from tokens.json; the rendered page's tokens equal tokens.json in
  both themes (KT3).
- K-I3. Every pair a component uses meets its kind's floor; a hint is named in `pairs` and never carries meaning (KT1).
- K-I4. No component overlaps itself or overflows its place in either direction, at 360, 760 and 1,280 px (KT2).
- K-I5. With "reduce motion", nothing animates and no transition lasts (KT5); without it, every pass can run (KT5's
  control half).
- K-I6. The chain is drawn by the mark's own ratios and its cuts sit where the links really cross (KT6).
- K-I7. The fonts are the approved files byte for byte, and every face the CSS names has its file (KT7).
- K-I8. The logo is brand\'s file unedited; the light's drawing, its two additions removed, is
  brand\deepnile-mark.svg byte for byte, and it lies exactly on the logo's mark (KT8).
- K-I9. Every icon is drawn inside its 20 by 20 grid with its stroke; every icon a page names exists; an icon alone
  has words for a screen reader (KT9).
- K-I10. Every control can be reached by the keyboard and shows the focus outline; every button has a name (KT10).
- K-I11. The light of a pass lies on the button's outline: its middle line is the outline's, within 0.5 px, at every
  size the button takes while it waits (KT11).
- K-I12. A shape that sits in a panel's corner has the panel's radius less the gap, and the gap is the same at the
  side and above; a menu's title is on its rows' line (KT12).
- K-I13. A text the page focuses only so that a screen reader reads it (a status line, a heading or a label with
  `tabindex="-1"` and no role of its own) shows no outline; every control keeps the 2-px outline of K-I10 (KT14).
  Added 5 Dec (09:00 by the PC's clock): the founder, on the pairing's loading texts drawn in a blue box in
  several places, «ده وحش جداا وشكله افتراضي اوي».

## 6. Tests (`tools\app\test\test_kit.py`; Python's standard library and Playwright's own Chromium, which is already
on this PC: nothing is downloaded; the browser starts with the graphics card off)
| Test | What it checks | How |
|---|---|---|
| KT1 | every pair in `pairs` meets its floor (both themes), and every text element of the rendered gallery meets AA against the ground under it, hints named | WCAG 2.2 contrast from tokens.json; in the browser, each text node's colour against the first ground behind it |
| KT2 | no component overlaps or overflows, both directions, three widths | in the browser: in-flow siblings do not intersect; no text is cut that is not meant to be (`text-overflow: ellipsis` is meant); nothing leaves its specimen; no page scrolls sideways |
| KT3 | tokens.css equals build.py's output; the page's tokens equal tokens.json by day and by night | build.py `--check`; computed custom properties with `data-theme` set |
| KT4 | no colour literal outside tokens.json and tokens.css | scans kit.css, kit.js, gallery.html: `#hex`, `rgb(`, `hsl(`, and the named colours of CSS |
| KT5 | "reduce motion" stops everything; without it, the passes run | the browser with reduced motion: every pass, light and chain set going, then no animation runs and every transition is 0 s; then the same without it, and they run |
| KT6 | the chain's ratios and cuts are the mark's | at r = 14: stroke 9, gap 3.5, cut 15.3, cut stroke 16 (brand\make-logos.py's constants); each cut's centre within 0.5 px of where make-logos.py's own `crossings()` finds the two links cross |
| KT7 | the fonts | SHA-256 of each file against SOURCES.md; each `url()` of fonts.css exists |
| KT8 | the logo and its light | brand.js's logos decode to brand\'s files byte for byte; the light layer, its two additions removed, equals `mark()`'s drawing, equals brand\deepnile-mark.svg; the layer's viewBox and transform are the logo's own |
| KT9 | the icons | each icon's drawing with its stroke lies in 0 to 20; every `dn-icon` name in the gallery exists; one with `label` has a name, one without is hidden |
| KT11 | the pass on the outline | every button set waiting, both directions: the light's box is the border box less half the light's width on each side, its width the outline's, its corner the outline's middle line; again after the words grow; once on a press; a ring drawn the old way (4 px too large) must be caught |
| KT12 | parallel corners | menu rows, choices and their outline at 360 and 1,280 px, both directions: corner = panel's less the gap; the gaps equal; full-link rows in a panel must be caught |
| KT10 | keyboard and names | every control in the gallery is reachable by Tab, shows a 2-px outline in the brand colour on focus, and has an accessible name |
| KT14 | a text focused to be read has no outline | after a Tab (the keyboard's way, where `:focus-visible` holds), a status line (`p`), a heading (`h2`) and a label (`span.dn-label`), each `tabindex="-1"`, focused by the page's code: outline none on each; a button reached by Tab still has its 2-px brand outline; planted: the same text with a role of a control (`role="button"`) keeps the outline, and the check must see it |

The suite prints one line a test and exits 0 only when all pass. It is run after every change to the kit. KT1, KT2,
KT4, KT5, KT11, KT12 and KT14 each carry a planted failure they must catch, so that a check that can no longer fail is seen at once.

## 7. What it needs, and what it does not do
- The fonts were downloaded once for the sites on 24 Nov with the founder's yes («موافق طبعا»); the kit copies those
  files and their licences (SIL OFL 1.1) as they are. No other download.
- The kit runs in a browser engine; which shell the program uses (plan 10.4/10.6) is not decided here, and the kit
  must not depend on it.
- The kit holds no words of the product. Every word a component shows comes from the page; the gallery's words are
  examples.

## 8. Failure cases
| Case | What happens |
|---|---|
| a font file is missing or late | the fallbacks of `tokens.json` (system fonts) are used; nothing moves when the font arrives except the choice's marker, which places itself again |
| an icon name that does not exist | an empty 20 by 20 box with `data-missing`; KT9 fails on it in the gallery |
| a chain of 0 links | nothing is drawn; of 1 link: one link with no cuts |
| a chain wider than its place | it scales down to fit (the width is `min(100%, its width)`) |
| `inside` or `names` shorter than the links | the missing ones are empty |
| the gauge given a value outside min..max | it is held at the nearest end |
| a theme set while the system changes | `data-theme` wins; with none the system decides |
| the right-to-left switch made while a chain passes | the chain is mirrored as a whole; its pass carries on from the right |
| "reduce motion" turned on while a pass runs | the pass stops at once and the link shows plain |
| the page moves the focus to a text so that a screen reader reads it (pairing's "Looking for…", a box's question, the code's label) | the text shows no box; the next Tab goes on from it to the next control, which shows its outline (K-I13) |
| a text given `tabindex="-1"` and a role of a control (`role="button"`) | it is a control: it keeps the outline (K-I10) |

## 9. Gaps: in plan 10.1's list, not designed yet (left for the design; not built)
code blocks; tool-call blocks; the diff view; the terminal block; toasts; dialogs (a removal asks first in a card in
the fourth prototype, which the kit has as the warning card, but a dialog is not designed); the command menu; the
badge "test"; the price chip (the price is words under the input today). Also from section 10 of the design spec:
every screen not designed yet. Tabs exist only as the two chips at the head of Sharing; the kit has them as chips.

Where the written design and the fourth prototype (what the founder saw) differ, the kit follows the written
design. **Settled 24 Nov 18:04:** the founder left it to the builder («الى تشوفه صح»), and all six stay as written,
for one reason each: the 4-px grid and the two radii are what keep every screen of the program in one rhythm;
13 px is the smallest size that reads at ordinary distance; 16 px is the size the best programs of this kind use
for a conversation, and Cairo already reads large beside Open Sans. The six:
- a round icon button: 32 px (the prototype: 34);
- a conversation's text: 16 px (the prototype: 17);
- nothing under 13 px (the prototype had 12 and 12.5 px in the keys, the chain's names and the gauge's floor);
- a card's padding 24 px, on the 4-px grid (the prototype: 22);
- two radii only: the vertical choice's track is 24 px (the prototype: 20) and a menu's row is a link (the
  prototype: 18);
- a button that is off has no look in the design spec: the switch's 45% is used.
