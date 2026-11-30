# ImmersionVault

**Capture any word while you watch or read - one hotkey - and ImmersionVault explains it, voices it, and quizzes you on it.**

![ImmersionVault demo: press the hotkey, the word is explained and voiced, then reviewed in the daily quiz](media/demo.gif)

ImmersionVault is a free Windows app for learning a language through the things you already watch and read. When you meet a word or expression you don't know (in a series, a video, a podcast or an article), press **Ctrl+Shift+Space**, type the word, and keep watching. If you copied the sentence first, it's already filled in.

In the background, ImmersionVault:

- explains the word **in your own language**: its meaning in that sentence, grammar notes, and whether it's formal, slang or regional;
- writes two natural example sentences with translations;
- records native-speaker audio, at normal and slow speed;
- adds it to a short **daily quiz** that brings each word back at the right time (daily, then every 3 days, then weekly).

## Features

- **One-hotkey capture** from any app, without leaving what you're watching.
- **Explanations written for you** by Google Gemini (free tier), in your language.
- **Native voices** in several accents, e.g. Mexico, Spain and Argentina for Spanish, or the US, UK and Australia for English.
- **A daily quiz** in three styles: *Listen* (hear the sentence), *Context* (read it with the word highlighted) and *Flashcard*. You grade yourself, and missed cards come back at the end.
- **Progress**: streak, accuracy and how your vocabulary grows.
- **Export to Anki** (with audio) **or CSV** at any time, so your cards are never locked in.
- **Your data stays on your computer.**

## Supported languages

| You're learning | Explanations can be written in |
|---|---|
| Spanish, English, Italian | Portuguese (Brazil), English, Spanish, Italian, French, German |

Any combination works, except learning your own language. You can switch the language you're studying from the sidebar at any time; each one keeps its own cards and streak. Want another language? See [CONTRIBUTING.md](CONTRIBUTING.md). Adding one is mostly configuration.

## Install

1. Download **`ImmersionVault.exe`** from the [latest release](../../releases/latest). No installer is needed.
2. Run it. Windows may show *"Windows protected your PC"* because the app is new and isn't code-signed (signing costs money, and this project is free). Click **More info → Run anyway**.
3. *(Optional)* To check that the file is genuine, run `Get-FileHash .\ImmersionVault.exe -Algorithm SHA256` in PowerShell and compare the result with `ImmersionVault.exe.sha256` on the release page.
4. A short setup asks for your languages, a Gemini key and your hotkey. After that, ImmersionVault lives in the system tray, next to the clock.

## Getting a free Gemini API key

1. Go to **[aistudio.google.com/apikey](https://aistudio.google.com/apikey)** and sign in with a Google account.
2. Click **Create API key** and copy it.
3. Paste it into the setup (or later in **Settings**) and click **Test key**.

It's free and needs no credit card. The free tier has daily limits. If you reach them, new words wait as *"Enriching…"* and are finished automatically later. Without a key, words are still saved and voiced; their meanings appear once you add one.

## What the app touches

- **A global hotkey** (Ctrl+Shift+Space by default), registered with the standard Windows `RegisterHotKey` API. There's no keyboard hook and no keylogging.
- **The network, only for:** Google Gemini (explanations) and Microsoft Edge's online text-to-speech (audio). No telemetry, no accounts, no other servers.
- **Your data folder:** `%LOCALAPPDATA%\ImmersionVault`, which holds `vocab.db`, the `audio` folder and `settings.json`. Your API key is encrypted with Windows (DPAPI), so it only works under your Windows account. **Settings → Your data** opens the folder; copy it to back up.
- **Portable mode:** put an empty file named `portable.txt` next to `ImmersionVault.exe` and the data will live in that folder instead (for example on a USB stick). Don't put it inside OneDrive, because syncing can corrupt the database.

## Privacy

The words and sentences you capture are sent to Google Gemini to be explained, and their text is sent to Microsoft's text-to-speech service to be voiced. **On Gemini's free tier, Google may use this content to improve its products.** Don't capture anything you wouldn't type into a search engine.

## Known limits

- **Windows only** (10 and 11).
- **Audio relies on an unofficial service** (Microsoft Edge's read-aloud voices, via `edge-tts`). If Microsoft changes it, new audio may stop working. Your cards and quizzes keep working without audio; cards without audio simply skip the *Listen* style.
- **Latin-script languages only.** Chinese, Japanese, Arabic and others need extra features (word segmentation, readings, right-to-left text) and aren't supported yet.
- **Comprehension only:** the quiz asks you to recognise words, not to produce them.

## Export to Anki

Library → **Export…** → *Anki deck*, then import the `.apkg` in Anki (*File → Import*). Each language becomes its own deck (`ImmersionVault::Spanish`, …) with audio. If you export and import again later, Anki **updates** the same cards instead of duplicating them. Review progress isn't exported, because Anki schedules cards its own way. Choose *CSV* for a spreadsheet.

## Run from source

Requires Windows and Python 3.11 or newer.

```powershell
git clone https://github.com/PedroRibaldo/ImmersionVault.git
cd ImmersionVault
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt -r requirements-dev.txt
.venv\Scripts\python -m immersionvault        # run it (data goes to .\data)
.venv\Scripts\python -m pytest                # run the tests
powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1   # build dist\ImmersionVault.exe
```

## License

[MIT](LICENSE) © 2026 PedroRibaldo
