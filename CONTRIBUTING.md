# Contributing to ImmersionVault

Thanks for helping! Bug reports, new languages and fixes are all welcome.

## Setup

Windows with Python 3.11 or newer:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt -r requirements-dev.txt
.venv\Scripts\python -m pytest            # tests
.venv\Scripts\python -m immersionvault    # run (data goes to .\data)
```

## Ground rules

- **Tests first** for logic (scheduler, repo, services). Run the whole suite before opening a pull request. CI runs it on Windows with Python 3.11 and 3.14.
- **No real network calls in tests.** Gemini and edge-tts are always faked (see `tests/test_queue.py`). The free Gemini quota is small.
- **All SQL lives in `immersionvault/db/repo.py`.** Schema changes are new numbered migrations in `db/schema.py`. Never edit an old migration. The app backs up `vocab.db` before migrating.
- **`srs/scheduler.py` stays pure**: no Qt and no database. It takes "today" as a parameter.
- **The UI never blocks.** Network work runs on the enrichment worker thread, which reports back through Qt signals.
- **Never commit** `settings.json`, `vocab.db`, audio files or API keys.

## How to add a language

Only Latin-script languages are supported for now.

### As a target (a language people learn)

1. In `immersionvault/languages.py`, add a `TargetLanguage` to `TARGETS` with:
   - **`voices`**: region code → `Voice(label, female, male)`. Use only voice names listed by `.venv\Scripts\python -m edge_tts --list-voices`. The first region is the fallback.
   - **`region_aliases`**: lower-case, accent-free names Gemini might return for a region (`"brasil"`, `"portugal"`, …).
   - **`grammar_hint`**: what the grammar notes should cover for this language (gender, conjugation, cases, …).
   - **`region_examples`**: two or three example regions for the prompt.
2. Add text-matching tests to `tests/test_text_utils.py` for anything specific to the language, such as elisions, contractions or accented forms.
3. Run `tests/test_languages.py`. It checks that every region has both voices.
4. Check the output by hand: `.venv\Scripts\python tools\check_enrichment.py --target <code> --native en --native pt-BR`. It uses about 5 Gemini calls per language pair and asks before starting. Read the report it writes and mention what you checked in the pull request.

### As a native language (the language explanations are written in)

Add a `NativeLanguage` to `NATIVES`, then run `tools\check_enrichment.py` with `--native <code>` for at least one target and read the report.

## Releasing (maintainer)

Pushes to `main` only run the tests. A release is published when a version tag is pushed:

1. Make sure the tests are green on `main`.
2. Bump `__version__` in `immersionvault/__init__.py` using [semantic versioning](https://semver.org): `1.0.1` for fixes, `1.1.0` for new features, `2.0.0` for changes that break existing data or habits.
3. Commit and push that change.
4. Tag the same version with a `v` prefix and push the tag: `git tag v1.1.0` then `git push origin v1.1.0`.
5. Wait for the **release** workflow to finish in the Actions tab (about 3 minutes). It tests, builds the exe and publishes it with its `.sha256` under Releases.

Never move or reuse a tag that has already been published. If a release is broken, fix it and release the next patch version.

## Reporting bugs

Use the bug report template. **Never paste your `settings.json` or your API key.**
