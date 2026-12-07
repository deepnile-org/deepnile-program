# DeepNile: the program

Copyright 2026 MT THEMES LTD. Licensed under the Apache License 2.0 (`LICENSE`). The name DeepNile and its mark are
not licensed.

## Third-party work in this repository

| What | Where | Licence |
|---|---|---|
| Monocypher (cryptography) | `tools/crypto/monocypher` | dual: BSD 2-Clause or CC0 1.0; the text is in its `LICENCE.md` |
| BIP 39's English word list (the recovery words) | `tools/engine/data/bip39-english.txt` | MIT, from the bitcoin/bips repository; where it came from and its hash are in `tools/engine/data/SOURCES.md` |
| KaTeX 0.19.1 (maths in an answer), by Khan Academy and other contributors | `tools/app/ui/vendor/katex` | MIT; the text is in its `LICENSE`, where it came from and its hash in `SOURCE.txt` |
| Open Sans | `tools/app/ui/kit/fonts` | SIL Open Font License 1.1 (`OFL-OpenSans.txt`) |
| Cairo | `tools/app/ui/kit/fonts` | SIL Open Font License 1.1 (`OFL-Cairo.txt`) |
| JetBrains Mono | `tools/app/ui/kit/fonts` | SIL Open Font License 1.1 (`OFL-JetBrainsMono.txt`) |

Used when building but not kept here:

| What | How | Licence |
|---|---|---|
| Microsoft's WebView2 SDK, 1.0.3719.77 | from NuGet; its two files' SHA-256 are pinned in `tools/app/shell/win/build-msvc.ps1` | Microsoft's BSD-style licence for the SDK |
| The Windows SDK (msi.dll, cabinet.dll and their headers) | part of Visual Studio's install | Microsoft's licence for the Windows SDK |

The fonts' sources and hashes are in `tools/app/ui/kit/fonts/SOURCES.md`.
