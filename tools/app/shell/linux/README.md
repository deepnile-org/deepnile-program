# dn-shell (Linux)

The DeepNile window's frame on Linux: a small GTK 4 window around WebKitGTK 6.0, the distributions' own web view. The
founder's choice of 24 Nov: our own frame for each system, not Tauri. What it must do is `docs/program-spec.md`
section 75 (M6a) and section 80 (M6b), after section 27 (the frame's contract, written for Windows).

## Build
```
bash tools/app/shell/linux/build-linux.sh OUT
```
It needs g++ and the distribution's GTK 4 and WebKitGTK 6.0 development packages (`pkg-config gtk4 webkitgtk-6.0`);
nothing is downloaded. One line a program: `built dn-shell; 0 warnings in the frame's files, ...`. OUT is a folder
outside the Windows tree (WSL's own disk).

The icon: `python tools/app/shell/linux/make_icons.py` renders `brand/deepnile-app-icon.svg` (never redrawn) into
`icons/deepnile-N.png` (hicolor's sizes, for M7's desktop entry) and `icons.h` (the tray's pixmaps, compiled in);
`--check` reads them back.

## Run
```
dn-shell [--data DIR] [--ui DIR] [--engine PATH] [--page PATH] [--background]
```
- `--data`: the data folder (default the engine's: `$XDG_DATA_HOME/DeepNile` or `~/.local/share/DeepNile`).
- `--ui`: the pages, served as `deepnile://app/` (default `ui/` beside the program); the page is `main/index.html`
  unless `--page` names another.
- `--engine`: the engine "Start it" starts (default `dn-engine` beside the program), with no terminal.
- `--background`: the start at sign-in (section 35): the window made and its page loaded, hidden; opening DeepNile
  again shows it; its close hides it; the icon beside the clock is there (a StatusNotifierItem, where the desktop has
  a place for one).
- `--test`: the test hook `<data>/run/shell-test.sock`, and the test switches `--test-scheme dark|light`,
  `--test-clip-ms N`, `--test-pdf-dir DIR` and `--test-save-dir DIR`; a test switch without `--test` ends 1.
- `--version`: the version and the round.

The window is decorated by GTK with an empty title bar: GTK draws the theme's shadow, corners and resize edges, and the
page's bar is the title bar. WebKitGTK has no `app-region`, so the page's frame.js tells the frame where the bar and
its controls are (`{"shell":"regions"}`), and the frame takes a press there before the page: a drag moves the window, a
double click maximizes it, the right button shows the desktop's window menu. Our own three buttons as on Windows.

The page never sees the token: the frame says `hello` itself and passes the page's requests and the engine's lines.
Every address but `deepnile://app/` is refused three times over: the navigation policy, a WebKit content filter that
blocks http, https, ws, wss, ftp and file loads, and the pages' own Content-Security-Policy.

Parts (one file each): `dn_shell.cpp` (the process, the window, the page's messages, the ground), `engine.inc` (the
channel and "Start it"), `single.inc` (one window a user and data folder: a lock and a socket in `<data>/run/`),
`regions.inc` (the bar and the edges), `view.inc` (the web views, their scheme and their refusals; the sheet's print
style), `clip.inc` (the recovery words' copy, marked for password managers and wiped: on X11 the frame serves KDE's mark
itself, which GDK cannot; Help's address), `place.inc` (the size kept; on X11 a kept maximized state is given once the
main page has loaded: section 80's as-built),
`sheet.inc` (the sheet's print and PDF, save-as), `links.inc` (Help's fixed links; a link from outside,
sections 137, 140 and 142: `dn-shell --link ADDRESS` and the socket's lines, with the second desktop entry
`org.deepnile.DeepNile.link.desktop` that `install.inc` and the packages write. Three forms are links, and an address
of more than 139 bytes is never read: a friend's invite as a code, `deepnile://friend/<nine digits>` (the socket's
`link` line); a friend's keyed invite, `deepnile://friend/<121 characters>`, 139 bytes in all (`linkk`; the text is a
secret, in no log, and the frame wipes its own copies of it); the Credits place's address link,
`deepnile://credits/<40 hexadecimal characters>` (`linka`; the address is in no log). `linkbad` and `linkabad` say
that a friend's link or an address link was not whole. One link is held for a page that is not there yet, the newest
of any kind, for two minutes; the log says by its kind alone when the page took it and when it was dropped. Each held
link has a number (the message's `n`, from 1) that the page's `link_taken` names back: the frame forgets a link only
at an answer with that link's number, or with no number at all (an older page); an answer for another link is left
and logged once (section 159). With
`--test`, the environment's `DN_TEST_LINK_HOLD_MS` (200 to 120000) is that hold for a suite), `flyout.inc` (the icon's flyout and
Quit DeepNile), `tray.inc` (the StatusNotifierItem), `hook.inc` (the test hook).

Not here yet (section 75 names them): the installer, the desktop entry and its icon, the updates and the start at
sign-in's entry (M7).

## Test
```
bash tools/app/test/run_shell_linux.sh OUT [SH1 ...]
```
It builds the frame into OUT and runs `tools/app/test/test_shell_linux.py` on an Xvfb of its own with the suite's own
window manager and compositor (`fake_wm.py`), and for the tray's cases a D-Bus daemon of its own with nothing
activatable on it and a fake watcher (`fake_sni.py`), so no window reaches a real screen and nothing reaches the
user's session bus or keyring. The engine is `tools/engine/build-linux.sh`'s (`DN_ENGINE`, default
`/home/dn/p60-engine/dn-engine`). `SHOTS` in place of the cases (with `DN_SHOTS=DIR`) saves the window with GTK's
shadow and the flyout, both languages, day and night.
