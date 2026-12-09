# The window's frame on macOS (plan 10b's M3)

The DeepNile window on a Mac: a small AppKit program around the system's WKWebView, the same pages as on Windows and
Linux (`tools/app/ui`), the same messages both ways, the same channel to the engine. Its design is
`docs/program-spec.md` section 77 (after 27, Windows, and 75, Linux, its model).

**Written blind on 28 Nov 2026, while the lab's Mac was away. It has not been built or run on a Mac yet.** The list of
what its first build and run must check is at the end of section 77.

## Build (on the Mac, with Xcode; nothing downloaded)

    bash tools/app/shell/mac/build-mac.sh OUT

This makes `OUT/DeepNile`, prints one line of warnings, then runs `OUT/DeepNile --selftest` (the cases of
`shell_pure.h`, no window needed). `tools/installer/mac/build-app.sh` puts the program into `DeepNile.app` as
`Contents/MacOS/DeepNile`, with the engine beside it and the pages in `Contents/Resources/ui`.

## Run

    OUT/DeepNile --data DIR --ui tools/app/ui --engine ENGINE_OUT/dn-engine

The command line, exit codes, log (`DIR/logs/shell-YYYY-MM-DD.log`) and test switches are section 75's, with the Mac's
differences named in section 77. `--test` opens the test hook at `DIR/run/shell-test.sock`; the Mac's suite is to be
written from `tools/app/test/mac_notes.md`.

## Files

| File | What it holds |
|---|---|
| `dn_shell.mm` | the process, the window, the menu bar, the page's messages |
| `engine.inc` | the channel to the engine (a Unix socket, `getpeereid`), "Start it" (`posix_spawn`) |
| `single.inc` | one window a user and data folder (the lock and the socket; LaunchServices' reopen) |
| `view.inc` | the web view: the `deepnile://app` scheme, the refusals, the content rules |
| `regions.inc` | the page's bar as the title bar (a local event monitor), the Mac's own three lights |
| `hook.inc` | the test hook, with `--test` only |
| `status.inc` | the icon in the menu bar (only with `--background`), its short menu and its flyout: the tray page in a second web view (program-spec 139) |
| `status_icons.h` | the icon's two looks as PNG bytes, made by `make_status_icons.py` from the brand's mark (no browser, no download) |
| `clip.inc` | the recovery words' copy on the pasteboard, marked and wiped after a minute; the support address (program-spec 141.2) |
| `links.inc` | Help's links: a fixed list, opened by the system (141.5) |
| `sheet.inc` | the recovery sheet's print and PDF, and save-as: the system's print operation and save panel (141.3, 141.4) |
| `place.inc` | the window remembers its place and size in `window.json`, Windows' format (141.6) |
| `shell_pure.h` | the rules that need no window, as pure C++, and their `--selftest` cases |
| `DeepNile.icns`, `make_icns.py` | the bundle's icon (the M2 round's; used by build-app.sh) |

## Not in this round

(M3b's rest, the recovery words' copy, the sheet's print and PDF, save-as, Help's links and the window's place, was
written in round P144, program-spec 141; frame 0.1.11, never compiled: 141.11 names what is unsure and 141.12 what
its first build and run must check. The menus in both languages, following the page's language, and a friend's invite link
through `application:openURLs:` and the bundle's `CFBundleURLTypes` were written in round P139, program-spec 137;
frame 0.1.8, not yet built or run on a Mac. The menu bar's icon, its short menu and its flyout were written in round
P141, program-spec 139; frame 0.1.9, never compiled: 139.16 lists what its first build and run must check.)

A link from outside (sections 137, 140 and 142; `application:openURLs:` in `dn_shell.mm`, and the test hook's word
`link`) has three forms, and an address of more than 139 bytes is never read: a friend's invite as a code,
`deepnile://friend/<nine digits>`; a friend's keyed invite, `deepnile://friend/<121 characters>`, 139 bytes in all
(the text is a secret, in no log; the frame wipes its own copies of it); the Credits place's address link,
`deepnile://credits/<40 hexadecimal characters>` (the address is in no log). One link is held for a page that is not
there yet, the newest of any kind, for two minutes; the log says by its kind alone when the page took it and when it
was dropped. With `--test`, the environment's `DN_TEST_LINK_HOLD_MS` (200 to 120000) is that hold for a suite. The
address link, the hold's timer and these log lines were written in round P145 (frame 0.1.12, never compiled). Each
held link has a number (the message's `n`, from 1) that the page's `link_taken` names back: the frame forgets a link
only at an answer with that link's number, or with no number at all (an older page); an answer for another link is
left and logged once (section 159, round P149; frame 0.1.13, never compiled).

M4: the signed bundle, the installer, the updates' hand-over, the start
at sign-in. Section 77 names each, and the page messages M4 needs are answered "not done" meanwhile.
