# The font files and where they came from

Downloaded on 2026-11-24 by `net\tools\get_fonts.py` (Python's urllib, nothing installed), the one download the founder approved for this round (PLAN-real-addendum A1). The stylesheet that named them:

`https://fonts.googleapis.com/css2?family=Cairo:wght@400..900&family=JetBrains+Mono:wght@400;500&family=Open+Sans:wdth,wght@75..100,400..800&display=swap`

(fetched with a current Edge User-Agent, so that it answers with woff2).

| File | Bytes | SHA-256 | Source |
|---|---|---|---|
| `cairo-arabic.woff2` | 30,896 | `748022f50c427456ad66031e855349be3448ee1f05a5f1eb59574ebe0c686749` | https://fonts.gstatic.com/s/cairo/v31/SLXVc1nY6HkvangtZmpQdkhzfH5lkSscQyyS4J0.woff2 |
| `cairo-latin-ext.woff2` | 16,648 | `da6ada83c3a87c2f0211325dc0a123702e1d4a940958b3e943ac4f37b31d5371` | https://fonts.gstatic.com/s/cairo/v31/SLXVc1nY6HkvangtZmpQdkhzfH5lkSscSCyS4J0.woff2 |
| `cairo-latin.woff2` | 33,820 | `82c13cbd1352d76e97c3d335caa912ae68fecdc3949a43cf8d149eb892384c1b` | https://fonts.gstatic.com/s/cairo/v31/SLXVc1nY6HkvangtZmpQdkhzfH5lkSscRiyS.woff2 |
| `jetbrainsmono-latin-ext.woff2` | 11,624 | `db5ff4db83e580426280e9337a58dc57d3a83784a1b03ad80914651594441d52` | https://fonts.gstatic.com/s/jetbrainsmono/v24/tDbv2o-flEEny0FZhsfKu5WU4zr3E_BX0PnT8RD8yKwBNntkaToggR7BYRbKPx7cwhsk.woff2 |
| `jetbrainsmono-latin.woff2` | 31,432 | `83c005d49d8a6a50474c73a5a36ac0468076e9c4a29da7bdb14995d80560a5be` | https://fonts.gstatic.com/s/jetbrainsmono/v24/tDbv2o-flEEny0FZhsfKu5WU4zr3E_BX0PnT8RD8yKwBNntkaToggR7BYRbKPxDcwg.woff2 |
| `opensans-latin-ext.woff2` | 57,600 | `ebebd2dca6ec260d3ae4a7609c25b57a58eb19faf75925e22dac00c773a76c20` | https://fonts.gstatic.com/s/opensans/v44/mem8YaGs126MiZpBA-UFW50bbck.woff2 |
| `opensans-latin.woff2` | 83,336 | `9b806284e1e5fb52cf403cc0dcc95f148b483b0bba1299ce67150476c63f617e` | https://fonts.gstatic.com/s/opensans/v44/mem8YaGs126MiZpBA-UFVZ0b.woff2 |
| `OFL-Cairo.txt` | 4,473 | `a4554e1799d42e1405924b61eb0e0722ae1623b1f1f07f995348f96c496362a9` | https://raw.githubusercontent.com/google/fonts/main/ofl/cairo/OFL.txt |
| `OFL-OpenSans.txt` | 4,389 | `fbbbcfef55318de350562559b671360de6d597112ecc5c73881b05092db89602` | https://raw.githubusercontent.com/google/fonts/main/ofl/opensans/OFL.txt |
| `OFL-JetBrainsMono.txt` | 4,399 | `b2fe5e8987594e9ffd1d2ca52a2f5d73eb8335243893c5d6254b5ad69269591d` | https://raw.githubusercontent.com/google/fonts/main/ofl/jetbrainsmono/OFL.txt |

Each family is under the SIL Open Font License, version 1.1; its text is in the `OFL-*.txt` file beside it. Subsets kept: Latin and Latin Extended for the three families, Arabic for Cairo; nothing else (no Cyrillic, Greek, Vietnamese, Hebrew, maths or symbols).
