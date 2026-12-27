# Create and manage voices

[Home](../README.md) · [Installation](install.md) · [Build from source](build.md)

## Your first recording

1. Open **Samples → Design voice**. Choose **Soft conversation** or describe a voice. Enter a short test line, choose a matching language and click **Generate preview**. Alternatively, choose **Import audio** and use a clean recording you have permission to use.
2. Listen and choose **Save as sample**. When importing, check the selected clip and click **Save sample**.
3. Click **Use** beside your sample. Write a line in **Record**, then click **Generate speech**. Listen and choose **Save MP3** to save a copy in a folder of your choice. The original stays in **Recordings**.

## Choose a recording device

Open **Settings → Studio**. Choose a processor by its full name and click **Save settings**. In **Record** and **Design**, open **Translation, pronunciation & settings → Recording device** to override the default for that script.

- **CPU** is the default on a fresh installation. It runs at reduced priority. The CPU-only build and systems without a compatible CUDA device show the CPU alone. Intel and AMD integrated graphics do not run this CUDA engine. Local transcription always runs on the CPU.
- **NVIDIA GPU** choices show the CUDA number, name and total memory. Studio remembers the selected card even when two cards have the same name or change order. Only that card is exposed to the recording worker. Studio respects [CUDA device visibility](https://docs.nvidia.com/cuda/cuda-programming-guide/05-appendices/environment-variables.html) inherited at startup.
- **Hardware changes** take effect after restarting Studio. If your saved card is unavailable, Studio offers the CPU. If a card disappears during recording, select another device and retry. Your draft stays local.
- **Memory** checks require at least 6 GiB free on the selected GPU or 7 GiB free in system memory for CPU generation. Large scripts and long samples can need more.

## Get a voice

Open **Samples**. There are two kinds of voice.

- **Cloned** — Choose **Import audio** or drop files onto Samples. Use one clear speaker and audio you own or have permission to clone. One file opens the editor. Choose 3 seconds to 30 minutes, give it a name and save it. Start with a clean, consistent delivery. Longer references can change the performance in either direction. Choose **Audio + transcript** and **Transcribe locally** for a closer match, then correct any mistakes. **Audio only** works without a transcript.
- **Designed** — Choose **Design voice**. Describe the sound or start with a preset. Write one short test line, ideally 5–12 seconds. Choose **Generate preview**, listen and choose **Save as sample**. Check the selected words, name the sample and save.

### Import several files

Choose files together or drop them on **Samples**. Studio checks them locally. Expand the duplicate count to see which clips it will skip. It compares the actual audio it would save, including any cut. Renaming a file does not avoid a match. Different audio with the same filename gets a numbered name. A re-encoded file can have different audio data and count as a new sample.

- **Audio only** is the faster default.
- **Audio + transcript** uses local Whisper on the CPU. Choose the reference language once, then click **Transcribe & import**. Japanese is selected initially. **Auto** detects the language separately for each clip. Studio loads Whisper once, after confirmation, and saves each new sample with its own transcript. Review names and punctuation before recording.
- For files over 30 minutes, skip them to trim individually or explicitly choose the first 30 minutes. Only the saved portion is transcribed. If a clip has no detected words, Studio lists it as skipped. Import it separately to type the words yourself.
- **Stop after this file** keeps completed samples. Select the same files to continue and Studio will skip the ones it already saved. Original files stay in place. The file picker opens in the last directory you used.

### Transcribe samples already in your library

In **Samples**, tick one or more rows or use **Select all** across pages. Click **Transcribe locally**, choose the spoken language, then click **Transcribe**. The count shows how many samples need words. Japanese is the default. Choose **Auto** for a mix of languages.

Studio fills in missing transcripts in place. Existing text, sample names, audio and character links stay intact. **Stop after this sample** keeps completed work. Unfinished samples stay selected for retry. Check names and punctuation before recording.

For new recordings, **Automatic** uses the transcript when available. Older recordings made with audio alone still use **Audio only** when you reopen their settings.

### Find and use a sample

Search by name, character or transcript. Filter by **Designed** or **Cloned**. Choose **Character name A–Z** to group linked samples by character, with unassigned samples last. The Record picker follows the Samples sort order and shows a small portrait for each linked voice. Sort choices are kept for the current session.

Click a sample to rename it or pair it with a character. A pairing suggests an export destination. Any voice can be used for any character.

### Review a list of transcripts

Open any sample to start at its position in the current search and sort order. To review a smaller group, check two or more rows and click **Review**. The order stays fixed during review, even if you change a name or correct a word you searched for.

- Use **Previous** and **Next** or **Alt+Left** and **Alt+Right**. The counter includes results on other pages. A change of sample stops the previous clip.
- After a correction, use **Save & next** or **Ctrl+Enter**. You stay in the editor. On the final sample, **Ctrl+Enter** saves and closes.
- **Ctrl+S** saves and closes. If you move with unsaved changes, choose whether to save, keep editing or discard that correction. Cancel only discards the current unsaved edit.
- When you close the editor, Samples returns to the last reviewed row if it still matches the filter. Starting from Record keeps your current script and selected voice.

### Transcribe or correct one sample

Open **Edit sample** by clicking a sample name in **Samples** or the pencil beside the selected voice in **Record**. You can stay on the current script.

1. Listen with the player. Click the waveform to jump to a word.
2. Type the words yourself or choose the spoken language and click **Transcribe locally**. Japanese is the default. The editor remembers your last language while Studio is open. Choose **Auto** for language detection.
3. Whisper fills a blank field. If the field already contains different words, compare the suggestion and choose **Keep mine** or **Use suggestion**. **Undo** restores the previous text immediately after accepting a suggestion. **Stop transcription** leaves your text alone.
4. Review names and punctuation. Choose **Save changes** or **Save & close** to update the same sample. **Cancel** discards unsaved edits. Clear the field and save to return to **Audio only**. The audio file stays untouched.

Use **Trim a copy** only when you need a different cut.

New recordings use the corrected words with **Automatic** or **Audio + transcript**. When you reopen a recording made with earlier wording, **Use settings** retains its original words. In **Record**, choose **Use latest transcript** to switch to your correction and keep the script.

## Combine clips into one sample

1. Choose **Import audio** and select several files, or drag them onto **Samples**. Select **Combine into one**. For existing samples, tick two or more rows and choose **Combine**. The list starts in the displayed order.
2. Use clips of one speaker with similar tone, room sound and loudness. Play each clip, reorder with the arrows, select a duration to trim that clip, or remove it from the mix. Clips under three seconds can be included in a longer combination. Repeated audio is skipped.
3. Choose a pause between clips and **Preview combined sample**. The total including pauses must be 3 seconds to 30 minutes. Individual input files over 30 minutes can be opened separately and trimmed first.
4. Check the result, name it and save. When every saved clip has a matching transcript and no cuts, Studio puts the words in the same order. Otherwise select **Audio + transcript → Transcribe locally** or **Audio only**. If you change the final cut, review the text again. Originals and their character links stay intact. The new sample is independent.

Studio keeps the full selected WAV. Through 60 seconds, the installed Qwen model uses its usual cloning method. For longer samples Studio averages Qwen speaker information from sections of speech throughout the file. This keeps memory bounded. In transcript mode local Whisper also aligns the opening passage to your supplied words for delivery. This can take longer. If the words do not match, check them, trim a copy or use **Audio only**. You can edit up to 60,000 transcript characters. Previews longer than three minutes are compressed for playback only.

## Record and export

1. Click **Use** beside a sample. Write in **Record**. Each nonempty line becomes one recording. Use up to 24 lines of 220 characters each. For a single line choose one, two or three readings. **Seed** is beside **Language** in both Record and Design. Use the shuffle button for a new seed.
2. Under **Translation, pronunciation & settings**, enter translations line for line, with a single hyphen for an untranslated line. A pronunciation override changes what is spoken while keeping the display text. A scene note is never spoken. Use the same sample, transcript, engine, device, seed, language and script to repeat a setup. Each additional reading advances the seed. Keep the finished file for an exact copy.
3. Choose **Generate speech**. Each reading is saved in **Recordings**. Play, compare readings or choose **Check speech** for an offline transcript. The score measures words. Listen separately for timing and acting.
4. In the review window, choose the current recording or all recordings in the take. Select the destination using one of the options below.

| Destination | How it works |
| --- | --- |
| **Save MP3** | Choose a filename outside the character locations. The first save starts in Documents. Later saves start in the last successful MP3 folder. Choose **Open folder** to find the file. |
| **Save multiple MP3s** | Select **All** in the recording or reading list at the bottom of the review window. Click **Save 3 MP3s** for a group of three, for example. Select a folder. Studio adds track numbers and uses a new filename if a file already exists. |
| **Export to character** | Find a connected character by name or portrait. Keep **Voice (default)**, select a subfolder, or choose **Change folder**. Check the full path and confirm. Studio numbers and verifies each copy. |

### Choose an export folder

- **Voice (default)** saves directly in the character’s `Voice` folder. Some playback apps only show recordings inside subfolders. Check which layout yours uses.
- **Folders** lists existing subfolders one level below `Voice`. For example, **Scenes** points to `Voice/01 - Scenes`. Numbers set the order. You can check the full folder name below the list.
- **Change folder** opens the Windows folder picker. You can create a new folder there. If you choose a folder outside the selected character, Studio shows a warning and waits for **Export anyway**. You can cancel to choose another folder. Files outside all character locations won’t appear in **Exports**.

The choice applies to this export, including every selected reading. Choosing another character or starting a new export resets the folder to `Voice`. Your sample and recording keep their original character links. Studio skips identical files in the selected folder. The default also checks existing subfolders to avoid making a second copy.

**Exports** shows files in connected or cached character locations. Studio leaves independent MP3 copies in the folder you picked. Deleting the local recording leaves those copies in place. New MP3s include the script, any translation or scene note and a waveform. The album is **Voice Studio**. An unassigned recording leaves the artist field blank.

To switch languages within one cloned line, keep the original dialogue in the script. In **Pronunciation**, put a language name in square brackets before each part, for example `[Japanese]またね。[English]See you!`. Choose two to five parts using the language names in the menu (except Auto). Use full sentences where possible. Studio renders each part with the same sample, advances the seed by one per part, balances their levels and joins them into a single recording. **Check speech** listens to each part in its own language. Ordinary pronunciation overrides work as before.

**Ctrl+S** saves a draft. **Ctrl+O** opens a draft or take. **Ctrl+Enter** generates speech. **Recordings → Drafts** contains saved and working scripts. Design previews also appear in Recordings. Use **Save as sample** to keep a reusable voice.

## Character folders

Each **location** is a parent folder. Add as many as you need. Studio scans only immediate subfolders. Their names must start with a Unicode letter or number. Spaces, punctuation, symbols and emoji at the beginning cause a folder to be skipped. Both plain names and `Name (Native name)` work.

```text
Cast/
  Hana (花)/
    portrait.png
    Voice/
      01 - Greeting.mp3
      01 - Scenes/
        01 - A short walk.mp3
      02 - Morning/
        01 - Breakfast.mp3
  2B/
  (Guests)/
    Ren/
    Archive/
  _Notes/
```

To include Hana, 2B and Ren, add **Cast** and **Cast → (Guests)** as two locations. Use **Exclude folder** to select **Archive**. The two parent folders are scanned independently, and `_Notes` is skipped. A location can itself begin with a symbol. When separate locations have matching character names, the chooser also shows their locations.

- Put a square PNG, JPEG or WebP directly inside the character folder. Studio uses the newest usable portrait. A file in a gallery subfolder is ignored.
- Choose **Save settings**. Preview a location using its folder icon, or use **Exports → Open folder** to choose among saved locations. Changing these lists leaves existing files in place.
- You can organize Studio MP3s in folders such as `Voice/02 - Morning`. Studio recognizes its embedded captions one level below `Voice` in ordinary visible folders starting with a letter or number. It shows the subfolder in **Exports** and searches it by name. Renaming, deleting or restoring one of these exports targets that same subfolder. You can also [export straight to a subfolder](#choose-an-export-folder). Keep backups outside the voice folder.
- Studio refreshes about once a minute while idle. Use **Exports → Refresh** for an immediate scan. Unavailable locations keep their last cached names, portraits and export list. Those exports become read-only until reconnected.
- Renames within a location can retain links when Windows keeps the same folder identity. Moving a character between locations, deleting it or recreating its folder may require pairing the sample again. Your local work remains available.
- Use ordinary folders on a local disk or folders made available offline by a sync client. The sync client handles sharing and synchronization. Avoid symbolic links and junctions.

## Manage export folders

Open **Exports** to organize the actual files inside each character’s `Voice` folder. Changes can sync to other devices. Your samples, local recordings and character links stay in place.

1. Choose a character above **Folders**. In **All characters**, folders with the same name appear together and show a combined count. Studio asks which character you mean before renaming or deleting a shared folder.
2. Select **All exports**, **Voice (top level)** or a folder. The top level shows only files directly inside `Voice`. Choose **Open folder** to see the selected location in File Explorer.
3. Choose **New folder** and enter a name starting with a letter or number. For example, `02 - Morning` sorts before `10 - Evening`. Use the pencil to rename a folder. Empty folders stay visible.
4. Tick one or more recordings and choose **Move to…**. Select an existing destination or **New folder…**. Shift-click selects a range. **Select all** includes every matching page.
5. Check the destination and confirm. If you selected several characters, Studio moves each recording within its own character’s `Voice` folder. It tells you about any missing folders it needs to create. A filename conflict gets a suffix such as `(2)` so both files survive.

**Delete a folder** with its trash icon. If it contains recordings, choose where to keep them. Studio moves them first and removes the folder only when empty. Other files or nested folders prevent deletion. To remove the recordings themselves, select them and choose **Delete exports**.

Studio recognizes its own MP3s with embedded recording details in immediate subfolders. Other audio can remain at the top level. If a move would hide a file, Studio stops before moving anything. Offline locations are read-only until you reconnect and refresh.

## Manage a collection

Use row checkboxes, Shift-click a range or choose **Select all** across pages. Changing a search or filter clears the selection. Use **Delete selected** to move local items to **Trash**. Removing a sample leaves earlier recordings playable. Reproducing that voice requires its original reference.

**Exports** shows the actual files under your character locations. Renaming or deleting one changes that file and can sync to other devices. The confirmation lists what will change. **Trash** supports preview, restore and permanent deletion for individual items or selections. To restore an export, reconnect its original character folder. Studio follows a renamed folder. If the original folder is gone, Studio asks before restoring directly to `Voice`. Permanent removal deletes the recovery copy.

## Transfer work between installations

1. Open **Settings → Transfer work → Export ZIP**. Use a new filename outside `App` and your character locations. Store this private, unencrypted archive somewhere safe. Studio checks the completed ZIP.
2. On the receiving PC, set up Voice Studio and add your character locations. Folder names help Studio match voice links. You can still import into an installation with no character locations.
3. Choose **Settings → Transfer work → Choose ZIP**. Review the counts, any conflicts and any unmatched characters. Cancel to discard the preview or choose **Import work** to add the new items.

| Included | Kept separate |
| --- | --- |
| Designed and cloned samples, names, transcripts, prior transcript fingerprints and optional character links | Original source media outside Studio and character portraits |
| Active recordings with WAV and MP3 audio, titles, seeds, scripts, translations, settings, job data and available speech reviews | Exported character files, Trash, incomplete jobs and logs |
| Saved drafts under `App\Works\Drafts` and current autosaved scripts | Drafts saved elsewhere, models, private resources, device settings, folder paths and caches |

The importer adds work without replacing current files. It skips existing IDs and matching sample audio. A different sample with a name already in use gets a numbered name. A changed item under an existing ID is skipped. Review the conflict list before confirming. To recover an older revision without losing a newer one, use a separate installation. Unfinished scripts arrive as saved drafts so the receiving editor keeps its current text.

Character links use a matching folder name when there is a single match. Re-pair an unmatched sample in **Edit sample**. Copy your character folders separately if needed. Import requires temporary free space for the uncompressed archive and room for the new library items. Use only backups you trust. The ZIP is intended for private transfer, never for source distribution.

## Where Studio keeps your files

| Local path | Contents |
| --- | --- |
| `App\Assets\Samples` | Saved WAV references, transcripts and character links |
| `App\Works\Recordings` and `App\Works\Jobs` | Finished takes and matching source audio, generation settings and reviews |
| `App\Works\Drafts` and `App\writing.json` | Saved and current drafts |
| `App\Works\Trash` | Local recovery copies |
| `App\settings.json` and `App\studio-settings.json` | Location choices, device preferences, current sample and titles |
| `App\Resources` | Optional private name, pronunciation and caption references |
| `App\.cache` and `App\logs` | Catalog thumbnails, build caches and troubleshooting logs |
| `App\models` and `App\bin` | Model weights, revision manifests and optional local audio tools |
| `App\Python` and `App\Engine` | Private interpreter and downloaded libraries in the Windows installer edition |
| `App\.cache\downloads` | Unfinished transfers for the next resume |

Use [Manage downloads](install.md#manage-downloads) to verify a model or resume setup. See [Maintenance](install.md#update-uninstall-or-move) before moving or removing Studio.
