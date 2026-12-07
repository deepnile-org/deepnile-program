# DeepNile: the program

The program people install to use DeepNile and to share their computer with it. Three parts:

- **The engine** (`tools/engine`), C++17. It runs in the background under the user's own account, starts the
  network's programs, keeps the owner's settings, the identity and the history, and answers the window over a
  private local channel.
- **The window** (`tools/app`). The interface is plain HTML, CSS and JavaScript built on our own kit
  (`tools/app/ui/kit`). On Windows it sits in a small frame of our own around WebView2 (`tools/app/shell/win`).
- **The installer** (`tools/installer`). A per-user MSI made with Windows' own `msi.dll`, and one setup file that
  shows our own window while it installs. Removing DeepNile also happens in our own window.

What the program does, and why each part is the way it is, is written in `docs/program-spec.md`. The look is in
`docs/program-design-spec.md` and `docs/program-kit-spec.md`.

## Building on Windows

You need Visual Studio 2022 with the C++ workload and a Windows 10 or 11 SDK, Python 3.11, and the WebView2 SDK
from NuGet. The build checks the SDK's two files against pinned hashes and stops if they differ.

```
nuget install Microsoft.Web.WebView2 -Version 1.0.3719.77 -OutputDirectory packages
powershell -File tools\engine\build-msvc.ps1 -Name dev
powershell -File tools\app\shell\win\build-msvc.ps1 -Name dev -Sdk packages\Microsoft.Web.WebView2.1.0.3719.77
powershell -File tools\installer\windows\build.ps1 -Shell dev -Engine dev
tools\engine\out\dn-engine-dev.exe --selftest
```

The installer's build writes `DeepNile-<version>.msi` and `DeepNile-Setup-<version>.exe` to
`tools\installer\windows\out`. Add `-Test` to build "DeepNile Test", a copy with its own name and folders that the
tests install and remove.

## Tests

Every part has its own suite. Each test prints one line saying what it checked and what it saw.

```
set DN_ENGINE=tools\engine\out\dn-engine-dev.exe
python tools\engine\test\test_channel.py
python tools\engine\test\test_engine.py
python tools\engine\test\test_history.py
```

The window's suites (`tools\app\test`) drive the real window through WebView2's test port and need
`pip install playwright pymupdf`. The installer's suite (`tools\installer\test\test_install.py`) installs and removes
"DeepNile Test" on the computer it runs on and leaves nothing behind.

## Code that comes from the rest of DeepNile

`tools/crypto`, `tools/mt-block/mt-id.h`, `tools/mt-dir/mt-card.h` and `tools/mt-link/utf8.manifest` belong to the
network's own code, in [deepnile-network](https://github.com/deepnile-org/deepnile-network). They are copied here
exactly as they are there, so that the program builds by itself. `brand/` holds the approved identity files the kit's
build reads; they are never redrawn. The network's specifications are in
[deepnile-specs](https://github.com/deepnile-org/deepnile-specs).

This is work in progress, published as we build it. Nothing here is released yet.

## Licence

Apache License 2.0, copyright MT THEMES LTD: see `LICENSE`. Third-party code and its licences are listed in
`NOTICE.md`. The name DeepNile and its mark are not licensed. To contribute, see `CONTRIBUTING.md`; to report a
security problem, `SECURITY.md`.

More: [deepnile.com](https://deepnile.com) (the program) · [deepnile.org](https://deepnile.org) (the open project) ·
[deepnile.net](https://deepnile.net) (the network)
