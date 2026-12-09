# dn-shell (Windows)

The DeepNile window's frame on Windows: a small native window around WebView2, the web view that is part of
Windows. The founder's choice of 24 Nov: our own frame for each system, not Tauri. What it must do is
`docs/program-spec.md` section 27.

## Build
```
powershell -NoProfile -ExecutionPolicy Bypass -File tools\app\shell\win\build-msvc.ps1 -Name p12
```
It needs MSVC and the NuGet package Microsoft.Web.WebView2 1.0.3719.77 in the user's package cache (its two files'
SHA-256 are pinned in the script; the package's licence is BSD-style). The loader is linked statically.

## Run
```
dn-shell [--data DIR] [--ui DIR] [--engine PATH] [--page PATH]
```
- `--ui`: the folder served as `https://app.deepnile/` (default: `ui\` beside the program); the page is
  `shell/index.html` unless `--page` names another.
- `--engine`: the engine to start when the page asks for it (F01); default `dn-engine.exe` beside the program.
- `--test --debug-port N`: the developer tools and a remote-debugging port on 127.0.0.1, for the suite only.
- `--setup FILE.msi ...` and `--remove KEY`: the frame as the installer and the removal (section 36, `install.inc`);
  `DeepNile-Setup.exe` and Windows' list of programs start it so.
- `--background`: the start at sign-in (section 35): the window made and its page loaded, hidden and suspended;
  opening DeepNile again shows it at once; its close hides it; the icon beside the clock shows it.
- `--link ADDRESS`: a friend's invite link, `deepnile://friend/<nine digits>`, as Windows starts the program for the
  registered scheme (section 137). Exactly these two words: any other word of such a start is ignored. The running
  window gets the nine digits and opens Friends with them in the code's field; nothing is accepted by a link.
- `--test --test-clip-ms N`: the copied recovery words are wiped after N ms instead of a minute, for the suite only.

The window has no system title bar: the page's bar is the title bar (a drag moves the window) with our own
minimize, maximize and close; DeepNile's icon (`deepnile.ico`, made by `make_icon.py` from the approved
`brand\deepnile-app-icon.svg`) is compiled in from `dn_shell.rc`. With `--test` the window stays off every screen.

The page never sees the token: the frame says `hello` itself and passes the page's requests and the engine's lines.
Every address but `https://app.deepnile/` is refused: navigations, new windows and requests.

The recovery words' copy (section 31) is the frame's: the page sends `copy_secret`, the frame puts the words on the
clipboard with Windows' three marks (out of the clipboard history, out of the cloud clipboard, skipped by monitors)
and wipes them after a minute, at the words step's end and at the close, only while the clipboard still holds them.

## Test
```
python tools\app\test\test_shell.py
```
SH1-SH10, through the test port, with the engine of `tools\engine`; every test window stays off the screen.
