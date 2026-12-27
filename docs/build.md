# Build Voice Studio from source

[Home](../README.md) · [Windows installer guide](install.md) · [Voice guide](voices.md)

Use this guide for the `character-voice-studio` source ZIP or repository checkout. If you only want to record voices, use the [Windows installer](install.md).

## Install from source

Use a writable, local folder on Windows 10 or 11 x64 with about 40 GB free. A short path helps with native libraries. Keep the folder separate from other Python environments and character locations.

1. Extract the **entire** ZIP, including `.gitignore`. Open PowerShell in `character-voice-studio`, beside `Setup.ps1`.
2. Install [uv for Windows](https://docs.astral.sh/uv/getting-started/installation/). Use .NET Framework 4.8 or later with its x64 C# compiler. To run the app, install [WebView2 Evergreen](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution) and the [Microsoft Visual C++ x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) if needed.
3. Choose one of the commands below. Setup uses uv to find or obtain Python 3.12, installs dependencies into private environments, checks the audio tools, builds the launchers and inspects local models.

For compatible NVIDIA hardware and CPU support, run the standard setup.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Setup.ps1
```

For a CPU-only installation, run this instead.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Setup.ps1 -CpuOnly
```

Open **Voice Studio.exe**. The app offers a separate, optional download for any missing models. You can pause, cancel or resume the transfer. A complete installation opens offline. See the [first recording guide](voices.md#your-first-recording).

### Setup options

| Option | Effect |
| --- | --- |
| `-CpuOnly` | Selects the CPU wheels for PyTorch and torchaudio. Keep using this flag on later setup runs for this edition. |
| `-DownloadModels` | Explicitly downloads and verifies pinned models from the command line. Omit this flag to use the desktop prompt. |
| `-Offline` | Uses available local dependencies, archives and build caches. Missing models can be installed later in the app. Incompatible with `-DownloadModels`. |
| `-LocalAudioTools` | Requests local SoX and FFmpeg even if copies are already on PATH. |
| `-RepairEnvironments` | Refreshes the private Python environments after a move or interpreter change. |

The speech environment uses `.venv` and `App\requirements.lock`. The review environment uses `.qa` and `App\requirements-qa.lock`. [PyTorch 2.10.0](https://pytorch.org/get-started/previous-versions/) and torchaudio use matching CUDA 12.8 or CPU wheels. You do not need to activate either environment or change your system PATH.

Setup searches `App\bin` and PATH for SoX and FFmpeg. It checks downloaded archives against pinned SHA-256 values. For manual installation, put [SoX 14.4.2](https://sourceforge.net/projects/sox/files/sox/14.4.2/) and its DLLs, and [FFmpeg with libmp3lame](https://www.gyan.dev/ffmpeg/builds/) in `App\bin`. Source setup uses the [same model revisions](install.md#download-sources) as the installer.

## Rebuild the Windows executables

Close Studio. From the source root, run the following command.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Build.ps1
```

The build uses `csc.exe`, creates the wave icon and verifies the pinned [Microsoft.Web.WebView2 SDK](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.3537.50) before extracting its x64 loader, .NET assemblies and notices. Use `-WebViewPackage` with the full path to a previously downloaded package, or `-Offline` to reuse the local cache.

| Output | Purpose |
| --- | --- |
| `Voice Studio.exe` | Starts `.venv\Scripts\pythonw.exe` without an attached console. Accepts `--manage-downloads` for maintenance. |
| `App\tools\desktop\VoiceStudio.exe` | Hosts the local HTML, CSS and JavaScript using Windows Forms and WebView2. |

The two programs communicate through private pipes. The app does not expose a local HTTP service. Python and UI changes take effect on restart. Rebuild after C# changes. The optional `New voice line.cmd` forwards to the launcher.

## Build the installer and source ZIP

Start from a clean copy of the source. Packaging does not require any voice models, speech packages, recordings, credentials or private settings. It needs uv with Python 3.12 available, the compiler described above, Windows PowerShell and a `tar.exe` build that supports Zstandard. Run `tar.exe --version` to check for `libzstd`.

```powershell
uv python install 3.12
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Build-Installer.ps1
```

The first build downloads the pinned SDK, [NSIS 3.13](https://nsis.sourceforge.io/Download), [Python 3.12.13 standalone](https://github.com/astral-sh/python-build-standalone/releases/tag/20260602) and the [Microsoft WebView2 bootstrapper](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution). It checks the fixed downloads by SHA-256 and the Evergreen bootstrapper by Windows signature and publisher. The compiler and packaging inputs stay under `App\.cache`. Pass `-Offline` after a successful build to reuse those inputs.

The build produces three files under `dist`. The file `App\tools\desktop\Version.cs` sets the four-part version shared by the launcher, desktop window, Studio settings and installer. For a new release, update that file before building. You can pass `-Version 0.1.0.0` to verify the expected version. A mismatch stops packaging.

| File | Use |
| --- | --- |
| `character-voice-studio-0.1.0.0-windows-x64-setup.exe` | Per-user installer with the launcher, desktop host, private interpreter and required notices |
| `character-voice-studio-0.1.0.0-source.zip` | Portable source under `character-voice-studio/` with the MIT license, notices, illustrated documentation, manifests and build scripts |
| `SHA256SUMS.txt` | Checksums for both files |

The installer uses NSIS with zlib compression. The build PC needs the [Microsoft Visual C++ x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) to test its private interpreter. The installer checks for the system runtime and directs users to Microsoft if needed. It omits the runtime DLLs that come with the Python archive.

The installer is unsigned by default. If you sign the installer, regenerate the release checksum for the signed file. The build creates local files only. Release publication is a separate step.

### How setup works

- `installer/build.py` reads the reviewed paths from `.gitignore` and builds in a temporary staging directory. `installer/setup.nsi` defines the Windows wizard and uninstall rules. The uninstaller removes only listed program files and owned shortcuts.
- The installed edition has two isolated interpreter entry points sharing the standard library under `App\Python`. The private package directories are `App\Engine\speech` and `App\Engine\review`. The installer includes no user Python packages, model weights or personal data.
- `studio.pyw` runs `resource_setup.py` before importing the main application. `downloads.py` handles HTTPS, partial files, retries and SHA-256 validation. The UI cannot provide arbitrary URLs or file paths.
- `models.lock.json` specifies 41 model files across four pinned revisions. `fetch_models.py` verifies changed files, caches local checks, reuses matching content and writes compatible revision manifests. Full verification is available through **Manage downloads**.
- `engine_setup.py` reads `runtime.lock.json`, which pins exact Windows x64 archives for both choices. It unpacks the required libraries in private staging, then switches engines. Changing versions requires reviewing the lockfiles, archive layouts, checksums, upstream terms and supported hardware together. Test both engine choices after changing a pin.

## Update a source checkout

Close the app and finish active jobs. Back up your [work](voices.md#transfer-work-between-installations). Update the source files while preserving private folders and settings. Rebuild using `Build.ps1` for C# changes or `Setup.ps1` if dependencies changed. Keep your CPU-only flag if applicable. Use the Windows installer in a separate folder if you want to try that edition.

For a move on the same PC, close Studio and move the entire `character-voice-studio` folder, including `App`, `.venv` and `.qa`. Update shortcuts. Paths inside Studio follow the new directory. External character locations remain absolute. If the base interpreter changed, run `Setup.ps1 -RepairEnvironments`. For a different PC, prefer a fresh installation and **Transfer work**.

## Verify an installation

Run these commands in PowerShell at the root. The first tests exercise the downloader and hidden WebView2 setup windows without contacting any server. They can run before installing the models.

```powershell
.\.venv\Scripts\python.exe -s -B -X utf8 App\tools\check_downloads.py -v
.\.venv\Scripts\python.exe -s -B -X utf8 App\tools\studio.pyw --check-downloads
```

After setup, run the offline checks. The first command verifies model checksums and sample integrity. Use `--quick` to omit model hashing, or `--drive` to check configured character locations and exported files. The remaining commands create disposable libraries.

```powershell
.\.venv\Scripts\python.exe -s -B -X utf8 App\tools\check_setup.py
.\.venv\Scripts\python.exe -s -B -X utf8 App\tools\check_devices.py
.\.venv\Scripts\python.exe -s -B -X utf8 App\tools\check_work.py
.\.venv\Scripts\python.exe -s -B -X utf8 App\tools\check_export_folders.py
.\.venv\Scripts\python.exe -s -B -X utf8 App\tools\check_combine.py
.\.venv\Scripts\python.exe -s -B -X utf8 App\tools\studio.pyw --check
```

The device checks simulate CPU-only operation, multiple identical GPUs, reordered devices and low memory. Add `--render` to the final command to test real generation, cloning, transcription, review and exports. Add `--cpu` to force the CPU. See `App\logs\previews` for screenshots.

For isolated installer testing, `/S /PORTABLE /D=C:\SomeEmptyFolder` performs a silent install without registering the app or creating shortcuts. Put `/D=` last and leave its value unquoted. This requires the Windows prerequisites to be present. Use a disposable folder. Check initial consent, interrupted downloads, cancellation, restart, a complete offline launch, upgrade, uninstall and reinstall. Also test the regular installer on a separate Windows account before public distribution.

## Review a release

The root `.gitignore` starts by excluding everything. It allows exact public paths. Keep that list narrow when adding files. Git [ignore rules](https://git-scm.com/docs/gitignore) cannot protect already tracked files, forced additions, sensitive text pasted into an allowed file or a manual ZIP of the installation.

1. Use a clean source copy. With Python 3.12 available, run the check below from the root. It prints the list without building, fetching resources or starting the app.
2. Inspect every path and the contents of every changed file. In an existing Git checkout, use `git status --short`, `git ls-files` and `git diff --cached` to check tracked and staged material. Inspect history before making a previously private repository public.
3. For screenshots, use an isolated example library with fictional names and scripts. Check the image, its metadata and the rendered README. List each approved PNG by name in `.gitignore` and record its SHA-256 in `PUBLIC_IMAGES` in `installer/build.py`. Never allow the whole screenshots directory.
4. Compare the ZIP with the checked file list. Extract the installer into an empty test location and inspect its contents. Keep models, imported voices, work archives, character files, settings, logs, caches and personal paths out of both artifacts.
5. Verify the [MIT license](../LICENSE) and [third-party notices](../THIRD_PARTY_NOTICES.md). Keep upstream notices with the installer. Review dependency terms again if the package contents or download sources change. Check the published installation instructions against the final unsigned build.

```powershell
uv run --offline --python 3.12 python -I -B installer\build.py --check-sources
```

The check validates filenames, file types and approved image hashes. It cannot detect every secret or grant permission to distribute content. Prefer the reviewed source ZIP over copying a working installation into a repository.
