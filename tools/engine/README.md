# dn-engine

The DeepNile program's background engine: one a user, the only process that reads a key. The interface talks to
it over a private channel; it starts and watches the network's programs (its children). What it must do is
`docs/program-spec.md` (sections 2 to 5, and 24 for this first build); the supervisor's rules are
`docs/runner-spec.md`.

## Build (Windows, MSVC)
```
powershell -NoProfile -ExecutionPolicy Bypass -File tools\engine\build-msvc.ps1 -Name p13
tools\engine\out\dn-engine-p13.exe --selftest
```
A new binary gets a new name; `--selftest` says its version.
The build also makes `out\bip39_words.h` from `data\bip39-english.txt` (BIP 39's English list, MIT; its SHA-256
checked; where it came from: `data\SOURCES.md`) and the tests' checkers, `keycheck.exe`, `ownercheck.exe` and `histcheck.exe` (the
history's own store code, `history.h`), from the network's own headers (tools\mt-block\mt-id.h, tools\mt-dir\mt-card.h) as they are.

## Run
```
dn-engine [--data DIR] [--children FILE]
```
- `--data`: the data folder (default `%LOCALAPPDATA%\DeepNile`). Its `run\channel` names the channel and `run\token`
  holds the token a client sends first.
- `--children`: a named shortcut of this build (SC-2): the children come from a file in the runner's form until the
  engine builds them from the owner's settings.
- Test switches, refused without `--test`: `--time-scale F`, `--log-cap-mb N`, `--fake-sensors FILE` (battery,
  idle, full screen, the local time), and the op `test.noise`.

Exit codes: 0 a clean stop; 2 another engine holds the lock; 4 the channel's name is taken by another program; 5
the data folder cannot be used; 1 anything else.

## Test
```
python tools\engine\test\test_channel.py
python tools\engine\test\test_engine.py
python tools\engine\test\test_children.py
python tools\engine\test\test_share.py
python tools\engine\test\test_logs.py
python tools\engine\test\test_first.py
python tools\engine\test\test_identity.py
python tools\engine\test\test_history.py
python tools\engine\test\test_start.py
```
Each prints one line a case and exits 0 only when all pass. The children are `test\fake_child.py`; nothing real
(no mt-node, no model, no card) is started.
