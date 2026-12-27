# Third-party notices

[Voice Studio](README.md) is an independent project. The [MIT license](LICENSE) covers this project's original code and documentation. Upstream projects retain their own copyrights, licenses, trademarks and notices. No endorsement is implied.

## What the release contains

The source ZIP contains the app's source, build scripts, dependency lists, documentation and screenshots from a fictional library. The Windows installer adds compiled programs and the components below. Paths in this section are relative to the installed folder.

| Component | What to keep with the Windows installer |
| --- | --- |
| [CPython 3.12.13](https://docs.python.org/3.12/license.html) from [python-build-standalone 20260602](https://github.com/astral-sh/python-build-standalone/releases/tag/20260602) | `App\Python\LICENSE.txt` and the license files under `App\Python\licenses` for Python and supporting libraries, including OpenSSL, SQLite and libffi. |
| [Microsoft.Web.WebView2 1.0.3537.50](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.3537.50) | The .NET assemblies and x64 loader are accompanied by the SDK's original `App\tools\desktop\LICENSE.txt` and `NOTICE.txt`. |
| [NSIS 3.13](https://nsis.sourceforge.io/License) | The installer uses the zlib compressor. The upstream copyright and license terms are in `App\Python\licenses\NSIS.txt`. |
| [Microsoft Edge WebView2 Evergreen Bootstrapper](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution) | Setup includes the Microsoft-signed bootstrapper. If WebView2 is missing, setup asks before running it to obtain the runtime from Microsoft. Microsoft's terms apply. |

**Python packaging changes.** Studio copies selected unmodified interpreter files, standard library modules and native dependencies into an app-local layout. It omits development tools, tests, pip, Tk and other unused components. Two entry points share this standard library. Studio supplies separate `python312._pth` files for generation and review. Studio relies on the system's [Visual C++ x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) and .NET Framework. It does not distribute a Visual C++ redistributable package.

## What Studio downloads separately

The source and installer contain no speech model weights, voice recordings or preinstalled speech engine. Studio requests downloads from the upstream hosts after you choose **Download**. The third-party licenses continue to apply to the files on your computer.

| Use | Component and terms |
| --- | --- |
| Speech generation and voice design | [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) and the 1.7B [Base](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base), [CustomVoice](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice) and [VoiceDesign](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign) model cards list [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0). |
| Transcription | [faster-whisper](https://github.com/SYSTRAN/faster-whisper/blob/master/LICENSE) and [faster-whisper-medium](https://huggingface.co/Systran/faster-whisper-medium) list MIT. |
| Japanese speech checks | The separate speech review process imports [pykakasi 2.3.0](https://pypi.org/project/pykakasi/2.3.0/), licensed under [GPL version 3 or later](https://opensource.org/license/gpl-3.0). |
| Audio conversion | Studio invokes [FFmpeg](https://ffmpeg.org/legal.html) from [Gyan's Windows builds](https://www.gyan.dev/ffmpeg/builds/) and [SoX](https://sourceforge.net/projects/sox/) as external tools. Their builds and supporting libraries have separate terms, including GPL and LGPL terms. See `FFmpeg-LICENSE.txt` and `LICENSE.GPL.txt` under `App\Engine\bin` after installation. |
| Local inference | [PyTorch](https://github.com/pytorch/pytorch/blob/main/LICENSE), torchaudio, CTranslate2, PyAV, NumPy and other packages have individual licenses and may contain additional libraries. The NVIDIA option also uses components subject to [NVIDIA terms](https://docs.nvidia.com/cuda/eula/index.html). |

The [model manifest](App/tools/models.lock.json) records revisions and hashes. The [engine manifest](App/tools/runtime.lock.json) lists the Python archives. The audio download versions are in [engine_setup.py](App/tools/engine_setup.py). Inspect each package's metadata, bundled licenses and notices for the exact version installed under `App\Engine\speech` or `App\Engine\review`. Source installations use separate Python environments and can use system audio tools.

## Before redistributing anything

- Keep the project license and upstream notices intact. Follow the license for each component you pass on. When redistributing Apache-licensed files, include their license, preserve required notices and identify modifications.
- Distribute the reviewed source archive and installer. A working installation contains additional software and potentially private data. Bundling or mirroring the downloaded engine, models or tools requires a separate review, including any GPL or LGPL source and licensing obligations for combined works.
- The software license grants no permission to use someone's voice, copyrighted recordings, character art, scripts or other third-party content. See [voice permissions and privacy](README.md#voice-permissions-and-privacy).
