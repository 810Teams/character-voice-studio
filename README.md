# Voice Studio

**[Version 0.1.0.0](https://github.com/810Teams/character-voice-studio/releases/tag/v0.1.0.0)** · Windows x64

Create character dialogue on a Windows PC. Design a voice from a description, or clone a voice from recordings you have permission to use. Write a script, compare readings and save MP3s. You can work with or without character folders.

**[Install on Windows](#install-on-windows)** · [Make a recording](#make-your-first-recording) · [User guide](docs/voices.md) · [Build from source](docs/build.md) · [MIT license](LICENSE)

[![Record screen with a voice sample, an English line of dialogue, seed 2718 and three readings selected](docs/screenshots/record.png)](docs/screenshots/record.png)

Voice Studio runs [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) and [faster-whisper](https://github.com/SYSTRAN/faster-whisper) locally. After the first download, generation and transcription work offline. You don't need an account, an API key or a paid service.

| Samples | Compare readings | Exports |
| --- | --- | --- |
| [![Reusable designed and cloned voices with names, transcripts and durations](docs/screenshots/samples.png)](docs/screenshots/samples.png) | [![Three readings with playback controls and a button to keep just the second](docs/screenshots/readings.png)](docs/screenshots/readings.png) | [![Two recordings selected for a move between folders for one character](docs/screenshots/exports.png)](docs/screenshots/exports.png) |
| Combine clips and edit transcripts. | Listen to different takes of one line. | Organize MP3s and move several at once. |

Select any screenshot to enlarge it. The examples use a fictional cast and demo data.

## Install on Windows

Use **Windows 10 or 11, x64**, with about **35 GB of free space**. A CPU is enough. For GPU acceleration, choose a compatible NVIDIA card. See [hardware and memory requirements](docs/install.md#before-you-start).

Open [Releases](https://github.com/810Teams/character-voice-studio/releases) and expand **Assets**. For a normal installation, download these two files from the same release. You can check the installed version in the title bar or under **Settings → Studio**.

| File | Purpose |
| --- | --- |
| `character-voice-studio-<version>-windows-x64-setup.exe` | Installs the app and its private Python runtime. |
| `SHA256SUMS.txt` | Lets you check your download before opening it. |

The small installer leaves the models and speech engine for a separate download. The [source ZIP](docs/build.md) is for people who want to build the app themselves.

### Check the installer before opening it

This release is **unsigned**. Windows can’t verify the publisher’s identity, so you may see **Windows protected your PC** or **Unknown publisher**. If the installer warning is already open, choose **Don’t run** or close it while you check the file.

1. In **File Explorer**, create an empty folder called `Voice Studio Check`. Put both files there, keep their original names and open the folder.
2. Press **Alt+D** to select the address bar. Type `powershell` and press **Enter**. In the window that opens, check that the prompt ends in `\Voice Studio Check>`. If it shows a different folder, [stop and check the location](docs/install.md#if-the-check-fails).
3. Copy the entire line below. On GitHub, use the **Copy** button at the top right of the code box. Paste it into PowerShell and press **Enter**. This checks the installer against the downloaded list without running it.

```powershell
$file = Get-ChildItem -File -Filter *.exe; $file.Count -eq 1 -and (Get-Content .\SHA256SUMS.txt) -contains "$((Get-FileHash -LiteralPath $file.FullName -ErrorAction Stop).Hash)  $($file.Name)"
```

| Result | What to do |
| --- | --- |
| **True** | The installer matches the checksum in `SHA256SUMS.txt`. Close PowerShell. Continue only if you trust the source and saw no errors. |
| **False**, an error or no result | **Stop.** Check that both files came from the same release and kept their original names. [Troubleshoot the check](docs/install.md#verify-a-download) before trying again. |

A checksum is a fingerprint of a file. A match confirms that your download agrees with the list. It can’t prove who published the file or guarantee it’s safe.

### If Windows shows a warning

Double-click the installer after the check passes. If [Microsoft Defender SmartScreen](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation) says **Windows protected your PC**, choose **More info**. The publisher may appear as **Unknown publisher**. Choose **Run anyway** only if the filename matches the installer you checked, the result was **True** and you trust the source.

**If there’s no option to continue or your antivirus reports a threat, stop.** Keep your security protections on. [Find out what the warning means](docs/install.md#windows-security-warnings).

### Finish setup

1. **Install Voice Studio.** Choose an empty folder on a local drive and click **Install**. Setup adds Voice Studio to your Start menu.
2. **Open Voice Studio.** Choose **CPU only** (about 14.27 GB) or **NVIDIA + CPU** (about 17.02 GB). Click **Download** when ready. **Set up later** closes the app without starting the download.
3. **Pause, resume or cancel.** Closing the window saves progress. Reopen Studio and choose **Resume** to continue. Cancelling removes unfinished downloads and keeps installed files and your work.
4. **Start recording.** After verification, choose **Open Voice Studio** and select a recording device. Character folders are optional. Speech generation, transcription and editing now work offline.

[Installation, download controls and troubleshooting](docs/install.md) · [Building from source and creating an installer](docs/build.md)

## Make your first recording

In **Samples**, choose one way to create a voice.

| Start with | What to do |
| --- | --- |
| **Design voice** | Describe a voice, pick a language, enter a short line and click **Generate preview**. Listen and choose **Save as sample**. |
| **Import audio** | Select [one or more clips](docs/voices.md#get-a-voice) of the same speaker. Check any transcript and choose **Save sample**. |

1. Click **Use** beside the sample. In **Record**, pick a language and enter a line of dialogue.
2. Choose **1**, **2** or **3** readings and click **Generate speech**. For a batch, write one line per recording. Studio generates one reading for each line.
3. Compare the results and choose **Save MP3**. With character folders connected, **Export to character** saves to `Voice` by default. You can [choose a different folder](docs/voices.md#choose-an-export-folder) before confirming.

## Find a guide

| I want to… | Go to |
| --- | --- |
| Check my installer or understand a Windows warning | [Check the file](#check-the-installer-before-opening-it) · [Windows warnings](docs/install.md#windows-security-warnings) |
| Combine short clips or correct transcripts | [Samples and transcription](docs/voices.md#get-a-voice) |
| Pick a CPU or a particular NVIDIA card | [Recording devices](docs/voices.md#choose-a-recording-device) |
| Generate several readings and save MP3s | [Record and export](docs/voices.md#record-and-export) |
| Organize exports or move several recordings at once | [Manage export folders](docs/voices.md#manage-export-folders) |
| Add character folders or exclude individual characters | [Character folders](docs/voices.md#character-folders) |
| Back up samples, scripts and recordings | [Transfer work](docs/voices.md#transfer-work-between-installations) |
| Verify models, switch engines or recover a download | [Manage downloads](docs/install.md#manage-downloads) |
| Update, uninstall or change computers | [Maintenance](docs/install.md#update-uninstall-or-move) |
| Build the Windows executables or package a release | [Developer guide](docs/build.md) |

## Voice permissions and privacy

- Use your own voice or get permission from the speaker and the relevant rights holders for the recording, cloning and intended use. A publicly available clip can still be protected.
- Tell listeners when speech is AI-generated. Avoid misleading impersonation. Voice Studio's file tags can be removed and are not proof of authenticity.
- Check MP3s before sharing. They can include a character name, dialogue, translation and scene note. Keep [work backups](docs/voices.md#transfer-work-between-installations) private. They contain unencrypted scripts and audio.
- Setup contacts [download providers](docs/install.md#download-sources). If you choose a synced folder, your sync service can upload files there. See [local files and privacy](docs/install.md#local-files-and-privacy).

## License

Voice Studio's original code and documentation are available under the [MIT License](LICENSE). The project is free to use. MIT also allows commercial reuse under its terms. It gives no rights to a person's voice or to recordings, artwork and other content you supply.

The models, tools and libraries have their own licenses. See [third-party notices](THIRD_PARTY_NOTICES.md).
