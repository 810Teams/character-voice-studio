# Install and maintain Voice Studio

[Home](../README.md) · [Voice guide](voices.md) · [Build from source](build.md)

## Before you start

Use 64-bit Windows 10 or 11 on an x64 PC. Pick a regular local folder that your Windows account can write to. The default is `%LOCALAPPDATA%\Programs\character-voice-studio`. You can choose a different drive in the installer. Keep the application separate from folders you use for characters, cloud sync or other Python projects.

Allow **35 GB of free space** to get started. The setup screen shows a fresh estimate for your drive, including temporary space to unpack the engine. Keep additional room for recordings and backups.

| Choice | Download on a fresh PC | When to choose it |
| --- | ---: | --- |
| **CPU only** | About 14.27 GB | You have integrated graphics, an AMD GPU or want the smaller download |
| **NVIDIA + CPU** | About 17.02 GB | You have a compatible NVIDIA card and want to use it for speech generation |

Both choices include the same models. The files take about 15.12 GB on disk for the models alone. Studio downloads shared model files once and copies them locally. The engine and audio tools take additional space.

For recording, Studio checks for at least 7 GiB of available system memory on CPU or 6 GiB of available video memory on the selected GPU. Longer scripts and references can need more. The NVIDIA package uses CUDA 12.8. The CPU remains available, and transcription always runs on CPU.

## Install for your Windows account

1. Download the Windows x64 installer and `SHA256SUMS.txt` from the same GitHub release. **This installer is unsigned.** [Check your download before opening it](../README.md#check-the-installer-before-opening-it). If you see a [Windows security warning](#windows-security-warnings), check what it means before continuing.
2. Open the installer. Pick an empty folder or the folder of a previous installer edition. Choose **Install**. The installer adds a **Voice Studio** shortcut to the Start menu. The desktop shortcut is optional.
3. Choose **Open Voice Studio**. If the speech files are missing, review the engine choice, download total and available space. **Download** starts the transfer. **Set up later** closes Studio without downloading anything.
4. After verification, click **Open Voice Studio**. Choose the default recording device by name. Use **Add location** if you have folders of characters. Choose **Finish setup**, or **Set up later** to work locally without those folders.

The app includes its own Python runtime. You can leave system Python, developer tools and other AI installations alone. The Windows interface uses .NET Framework 4.8 and [Microsoft Edge WebView2](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution). If WebView2 is missing, setup asks before running Microsoft's installer. If prompted for [Microsoft Visual C++ x64](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist), open the Microsoft download, run it and click **Retry**. A Windows prerequisite can require administrator approval.

## Manage downloads

| Action | What happens |
| --- | --- |
| **Pause** | Stops the transfer and keeps the partial file on disk. Use **Resume** when ready. |
| **Pause and close** or closing the window | Saves progress. Open Studio later and click **Resume**. Reopening alone starts no download. |
| **Cancel download** | Asks for confirmation. Removes incomplete setup downloads, including packages waiting to be installed. Already installed files and your work stay in place. |
| **Retry** | Checks what is on disk and tries again. A host that cannot resume a file may require downloading that file from the start. |
| **Finish setup** | Completes a local repair when Studio already has all the required bytes. |

When you pause during unpacking, Studio keeps verified packages. It may repeat the unpacking step when you resume. The progress bar measures transferred bytes. Verification or installation can continue after the bar reaches 100%.

To check a working installation, choose **Settings → Studio → Manage downloads** and confirm the restart. Select **Verify models** for a full offline check. The installer edition also adds **Voice Studio downloads** to the Start menu. If anything needs repair, you can review it before starting a transfer.

**When you open Studio again**, it checks the local installation. Existing installations may spend a moment verifying their models the first time. With a complete installation, you can record, edit and transcribe offline. A missing model file or a changed copy that fails verification brings the download screen back. Studio offers the missing files and reuses matching ones. Replacing a mismatched model file keeps the old copy under `App\.cache\replaced`.

### Download sources

The Windows installer contains the app and a private interpreter. It leaves the large speech resources for the in-app download.

- [Qwen3-TTS Base](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base), [VoiceDesign](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign), [CustomVoice](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice) and [Whisper medium](https://huggingface.co/Systran/faster-whisper-medium) come from Hugging Face.
- The speech engine gets packages from [PyPI](https://pypi.org/) and [PyTorch](https://pytorch.org/get-started/previous-versions/). The audio tools come from [SoX on SourceForge](https://sourceforge.net/projects/sox/files/sox/14.4.2/) and [Gyan's FFmpeg builds](https://www.gyan.dev/ffmpeg/builds/).

The release specifies exact revisions and SHA-256 checksums for these downloads. Opening the app does not look online for newer models. New versions can change the required files. Studio still asks before downloading them. Your samples and recordings stay on your computer. If you choose a synced export folder, your sync software controls those copies.

## Local files and privacy

Voice Studio processes sample audio, scripts and generated speech on your computer. Model and engine downloads contact the providers listed above. The Windows host uses [Microsoft Edge WebView2](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/data-privacy). Its runtime updates and diagnostic data follow Microsoft's policies and your Windows settings.

- **Private library.** The installation folder contains samples, scripts, recordings, settings, caches, logs and Trash. Other people with access to that folder may see them. Sync software can copy anything in a synced folder.
- **Exported files.** MP3 tags can include character names, script text, translations and scene notes. Check those fields before sharing. The album name and captions do not prove whether audio was AI-generated. Make the origin clear to listeners.
- **Backups and support.** A work ZIP contains unencrypted private material. Never attach your library or work archive to a public issue. Use a fictional example and check screenshots and logs for names and paths.

Read the [voice permission guidance](../README.md#voice-permissions-and-privacy) and [third-party notices](../THIRD_PARTY_NOTICES.md) before sharing recordings or redistributing the software.

## Update, uninstall or move

**Update an installer edition** by closing Studio and running the new installer in the same folder. Back up your work before an update. Keep a separate backup of exported files. An existing source checkout gets its [own update process](build.md#update-a-source-checkout).

**Uninstall** using Windows Settings → Apps → Installed apps → Voice Studio, or run `Uninstall.exe` in the installation folder. This removes the program files and shortcuts. It keeps your recordings, samples, settings, downloaded engine, model files and partial downloads. Reinstall in the same folder to reuse them. To reclaim space after uninstalling, you can remove `App\Engine`, `App\models` and the downloaded engine and transfer caches under `App\.cache` from that installation. Review the contents of `App\.cache\replaced` separately before removing older copies. Keep your library and backups.

**Move to a new PC** by using **Settings → Transfer work**. See [what is included](voices.md#transfer-work-between-installations). Copy exported files and character folders separately. Keep the original until you have checked the new copy.

**Move an installed copy on this PC** by closing Studio, backing up, uninstalling, moving the remaining folder and installing again into that folder. This updates Windows shortcuts and registration. Character locations use absolute paths, so update them in Settings if they also moved.

## Troubleshooting

- **Not enough disk space** — Free space on the installation drive and choose **Check again** or **Retry**. You can choose a different installation drive before downloading.
- **Download interrupted** — Check your connection and click **Retry**. Allow HTTPS access to the download sources listed above. Keep partial files in place to resume. A checksum failure prevents installation of that file.
- **Missing GPU** — The CPU-only build offers CPU recording. For the NVIDIA engine, check the Windows graphics driver and restart Studio. If you need to change engine editions, see [change the speech engine](#change-the-speech-engine).
- **App cannot start** — Close other Studio windows. Check `App\logs\setup-error.txt`, `studio-error.txt` and `desktop.log`. You can rerun the installer in the same folder to restore its program files. Logs can contain local paths, so check them for private information before sharing.

### Change the speech engine

If NVIDIA support is installed, choose CPU or any supported card in **Settings → Studio** without another download. To change the installed engine, choose **Manage downloads**, confirm the restart, select the new engine and review the size. Click **Download** or **Switch engine**. Studio reuses the models and keeps the previous engine in `App\.cache\engines` for switching back. Developer installations use [Setup.ps1](build.md#install-from-source) to choose an engine.

## Verify a download

The [step-by-step installer check](../README.md#check-the-installer-before-opening-it) uses Windows PowerShell. You can do it without administrator access or extra software. The command checks the installer’s original filename and calculates its [SHA-256 checksum](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/get-filehash?view=powershell-5.1) on your computer. It checks for both values together on the same line of `SHA256SUMS.txt`.

### If the check fails

Leave the installer closed. First check the folder shown in PowerShell. The prompt should end in `\Voice Studio Check>`. On some PCs, square brackets in a folder name can cause PowerShell to open elsewhere. If that happens, move the two files to a folder such as `Documents\Voice Studio Check` and open PowerShell there.

If the folder is correct, look for an extra installer, an unfinished download or a name with `(1)` added by the browser. If you’re unsure, start again with fresh copies.

1. Go back to **Releases → Assets** on the project’s GitHub page. Use a release you trust. Avoid files forwarded in messages or hosted on unrelated download sites.
2. Download both files again into an empty folder called `Voice Studio Check`. Wait for the downloads to finish. The folder should contain just the installer and `SHA256SUMS.txt`. For version 0.1.0.0, the installer is named `character-voice-studio-0.1.0.0-windows-x64-setup.exe`. The source ZIP is a separate download for developers.
3. Open that folder in File Explorer. Press **Alt+D**, type `powershell` and press **Enter**. [Repeat the check](../README.md#check-the-installer-before-opening-it) in the new window.

**If the result still isn’t `True`, don’t run the file.** Report the version and the filenames to the project maintainer. A match only tells you that the file agrees with the checksum list. If you don’t trust the source of that list, stop even if the result is `True`.

### Compare the checksum yourself

This optional check lets you see the full fingerprint. In the same PowerShell window, run the line below with only one installer in the folder.

```powershell
(Get-FileHash -Algorithm SHA256 -Path .\*-setup.exe).Hash
```

Open `SHA256SUMS.txt` in Notepad. Find the line ending in your installer’s **exact filename**. The 64 letters and numbers at the start of that line must match the PowerShell result. Uppercase and lowercase letters count as the same. To avoid comparing by eye, copy the entire result and use **Ctrl+F** in Notepad. Make sure the match is on the installer line.

For the developer ZIP, use the following command with one source archive in the folder and compare against the line ending in `-source.zip`.

```powershell
(Get-FileHash -Algorithm SHA256 -Path .\*-source.zip).Hash
```

## Windows security warnings

Voice Studio and its installer are [unsigned](https://support.microsoft.com/en-us/windows/privacy/about-unsigned-apps). Windows can’t verify the publisher’s identity. You might see a warning when you open the installer or start Studio for the first time.

| What you see | What to do |
| --- | --- |
| **Windows protected your PC** or an **unrecognized app** warning | [SmartScreen](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation) may have little information about a new release. Close the prompt and [verify the installer](#verify-a-download) first. If you trust the source and the check passed, **More info** shows the filename and publisher. Choose **Run anyway** only if the details match what you expect. |
| **Unknown publisher** | This can appear for the unsigned Voice Studio installer. Voice Studio installs for your own Windows account. If an unknown publisher asks for administrator permission, choose **No**. A separate Microsoft component may need approval. Check that its verified publisher is Microsoft before approving it. |
| **Smart App Control blocked this app**, a work or school restriction, or no **Run anyway** option | [Windows 11 Smart App Control](https://learn.microsoft.com/en-us/windows/security/application-security/application-control/smart-app-control) or your organization’s rules can prevent the app from running. Leave protections enabled. Ask your administrator on a managed PC, or contact the maintainer on a personal PC. |
| **Threat detected**, a virus warning or a quarantined file | **Stop even if the checksum matches.** Leave the file blocked and report the warning and release version to the maintainer. Keep antivirus protection enabled. |

[Return to the installation steps](#install-for-your-windows-account)
