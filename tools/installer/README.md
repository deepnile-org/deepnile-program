# DeepNile's installer (Windows)

`docs/program-spec.md` section 36; design spec 9d (the opening) and 9f (the other states, the removal).

## Build
```
powershell -NoProfile -ExecutionPolicy Bypass -File tools\installer\windows\build.ps1 [-Test] [-Version X.Y.Z]
```
It builds `msibuild.exe` (Windows' own msi.dll and cabinet.dll, from the Windows SDK: no WiX, nothing downloaded),
stages the program as it is installed, makes `DeepNile-<version>.msi` (per-user: nothing needs an administrator) and
`DeepNile-Setup-<version>.exe` (the frame, its pages and the MSI in one file). `-Test` makes "DeepNile Test": its own
upgrade code, folder, sign-in entry and list entry, its shortcuts inside its own folder; the suite installs only it.

## Test
```
python tools\installer\test\test_install.py
```
IN9 the package's own checks; IN1 the install; IN6 a clean removal; IN8 an upgrade, and an older never over a newer;
IN2 the setup in our window and its hand-over; IN10 a newer one already there; IN11 a disk without room; IN12 an update
in our window; IN13 and IN14 our removal, with the switches off and on. Every install is removed by the test itself.

## The licence texts
`licenses/` holds DeepNile's own licence and the licence text of everything a package carries that others wrote, each
byte for byte as its makers publish it; `licenses/LICENSES.txt` lists each with its size, its SHA-256, the systems that
carry it and whether it goes always or only with the network's set. `stage_licenses.py --system windows|linux|macos
[--with-set] --out DIR` checks the folder against that list (a changed, missing or unlisted file stops it) and makes a
package's `licenses` folder with a short list of its own. Each build calls it: Windows' `build.ps1` (so it needs
Python), Linux's `build.sh`, the Mac's `build-app.sh` (into `Contents/Resources`); `syspkg.py` also writes Debian's
`copyright` file and Fedora's licence folder from it. `test/test_stage.py` LS1-LS4 check it.
