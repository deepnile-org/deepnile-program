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
- `--link ADDRESS`: a link from outside, as Windows starts the program for the registered scheme (sections 137, 140
  and 142). Exactly these two words: any other word of such a start is ignored. Three forms are links, and an
  address of more than 139 bytes is never read:
  - a friend's invite as a code, `deepnile://friend/<nine digits>`: the running window gets the nine digits and
    opens Friends with them in the code's field;
  - a friend's keyed invite, `deepnile://friend/<121 characters>` (139 bytes in all): the window gets the text, which
    is a secret: it is in no log, and the frame wipes its own copies of it;
  - the Credits place's address link, `deepnile://credits/<40 hexadecimal characters>`: the window gets the address
    in lower case, for the page to fill its send form; the address is in no log.
  Nothing is accepted or sent by a link. One link is held for a page that is not there yet, the newest of any kind,
  for two minutes; the log says by its kind alone when the page took it and when it was dropped. Each held link has
  a number (the message's `n`, from 1) that the page's `link_taken` names back: the frame forgets a link only at an
  answer with that link's number, or with no number at all (an older page); an answer for another link is left and
  logged once (section 159).
- `DN_TEST_LINK_DATA` (the environment, for the suite only): the data folder of a link start, which turns `--test` on
  for it; beside it `DN_TEST_LINK_PORT` names the remote-debugging port of that start's web view (1024 to 65535), so
  that a suite can read a page a link started. With `--test`, `DN_TEST_LINK_HOLD_MS` (200 to 120000) is how long a
  link is held instead of two minutes.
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
