# Contributing

Thanks for taking the time to look at this project. It was built for a small group of
lab members and then opened up, so contributions of every size are welcome — a typo
fix, a new chart type, a translation, or a bug report that says "this breaks on my
machine".

**[中文说明](CONTRIBUTING.zh-CN.md)**

---

## Before you start

### 1. Read the development notes

[`docs/DEVELOPMENT-NOTES.md`](docs/DEVELOPMENT-NOTES.md) records the real problems
that were hit while building this tool. Every entry is written as
*symptom → root cause → fix → how to prove it*. Most of them are Windows default
behaviour or semantic differences between dependency versions, so they apply to your
machine too — and re-discovering them is expensive.

Three in particular will bite you if you skip it:

- **Tests must run against the delivered dependencies** (`vendor/site-packages`), not
  against the Python that happens to be installed on your machine.
- **`.cmd` / `.vbs` files must be pure ASCII with CRLF.** cmd.exe reads batch files
  using the console ANSI code page; a Chinese character shifts the line boundaries
  and you get `nor was unexpected at this time`.
- **Always unpack the package into an empty directory and run it again.** A broken
  exclusion rule is invisible on the dev machine.

### 2. Set up

```bash
git clone <your fork url>
cd <repo>
```

Regenerate the offline dependency tree (the wheel repository is not in git):

```powershell
python 打包.py --wheelhouse --deps
```

`--wheelhouse` downloads the wheels, `--deps` installs them into
`vendor/site-packages/` (using the pinned lock file for your Python version).

> The target directory **must** contain the string `site-packages`. Streamlit decides
> whether it is in development mode by looking for it in its own install path; if it
> is missing, Streamlit refuses `--server.port` and widens CORS to `*`.

---

## Running the tests

```powershell
$env:PYTHONPATH = "vendor\site-packages"
$env:MPLBACKEND = "Agg"
$env:PYTHONIOENCODING = "utf-8"

python tests\smoke_test.py
python tests\ui_test.py
python tests\i18n_test.py
python tests\e2e_test.py
python tests\regression_test.py
python tests\cmd_launcher_test.py
python tests\gate_selftest.py
python tests\multipython_test.py --python "<a 3.11 interpreter>" --expect-lock
```

| Test | What it covers |
|---|---|
| `smoke_test.py` | data → clean → draw → export → the generated script runs standalone |
| `ui_test.py` | the Streamlit UI, all five chart types, the exported source on the page |
| `i18n_test.py` | the bilingual layer: key completeness, placeholders, no Chinese leaking into English output |
| `e2e_test.py` | real processes: the launcher, the desktop shortcut, the guide API, the state file |
| `regression_test.py` | one assertion per known defect, so it cannot silently come back |
| `cmd_launcher_test.py` | really executes `启动.cmd`, with and without a `py` launcher |
| `gate_selftest.py` | reverse self-test: proves the release gate fails when it should |
| `multipython_test.py` | runs the offline install and a real chart on another Python version |

`e2e_test.py` starts a real Streamlit server and creates a real desktop shortcut, so
on Windows it needs an interactive desktop session.
`gate_selftest.py` re-packs the 345 MB archive, so it is slow — make sure `dist/`
holds a release archive before running it.

**Touch anything Python-version-sensitive (syntax, dependencies, wheels) and you
must run `multipython_test.py`.** The release archive claims support for 3.11–3.13,
and with only one interpreter on the dev machine, "does it even start on 3.11?" is
a question only a multi-interpreter check can answer — it has already caught a
real f-string syntax error in `theme.py`.

---

## House rules

### Never hard-code a string in business code

All user-facing text goes through `app/i18n.py`:

```python
st.caption(i18n.tr("preview_rows", lang, n=len(cleaned), m=200))
```

Adding a language means extending the `(zh, en)` tuples and adding the language to
`LANG_NAMES` / `LANG_ORDER`. `tests/i18n_test.py` checks that every language has the
same keys and the same placeholders, so a missed translation fails the build instead
of showing up as half-Chinese text on one page.

The first-run guide (`guide/index.html`) keeps its own dictionary, because it has to
work when it is opened straight off the disk with no server running.

### Keep the option ids stable

Display names may change with the language; **ids may not**. `nature`, `standard`,
`sans`, `single` … are part of the stored configuration and of the generated source
code. Change a display name freely; never rename an id.

### Export filenames stay ASCII

`line_chart.png`, `data.csv`. Non-ASCII filenames break on some filesystems and are
awkward for collaborators using another operating system.

### The generated script is the single source of truth

A chart is produced by **generating a standalone Python script and executing it** —
not by drawing it directly. That is why the exported PNG, the exported SVG and the
exported `.py` can never disagree. Please keep it that way: if you add a chart type,
write a `_code_xxx()` that returns source code and register it in `_GENERATORS`.

### Do not break the four hard requirements

1. **Standalone** — never install into the user's Python or their `site-packages`.
2. **No `.exe`** — call `python -m streamlit`, and delete any console-script
   launchers after an install. The release gate asserts the archive contains no `.exe`.
3. **Local only** — bind to `127.0.0.1`, no telemetry, no upload.
4. **No console windows** — on Windows, spawn children with `CREATE_NO_WINDOW` and
   point the shortcut at `pythonw.exe`.

---

## Adding a chart type

1. Write `_code_xxx(df, spec, style)` in `app/viz.py`. It returns a tuple of
   *(source code, note)*. The source must be runnable on its own with only
   matplotlib / numpy / pandas.
2. Register it in `_GENERATORS`.
3. Add the label to `CHART_LABELS` in `app/i18n.py` (both languages).
4. Add the export filename to `EXPORT_FILENAMES` — ASCII.
5. Extend `tests/smoke_test.py` and `tests/ui_test.py` to cover it.
6. Add the column-selection UI to `pick_columns()` in `app/main.py`.

## Adding a language

1. Extend every tuple in `app/i18n.py` to `(zh, en, xx)`.
2. Add the language to `LANG_NAMES` and `LANG_ORDER`.
3. Extend the label maps: `CHART_LABELS`, `AGG_LABELS`, `ERROR_LABELS`,
   `PALETTE_LABELS`, `SIZE_LABELS`, `FONT_LABELS`, `CANVAS_LABELS`.
4. Mirror the change in `guide/index.html` — the guide has its own `I18N` dictionary.
5. Run `python tests\i18n_test.py`; it reports every missing key.

## Translating the docs

`docs/DEVELOPMENT-NOTES.md` is the English version of `docs/开发踩坑记录.md`. They
are meant to be kept in sync — if you add an entry, add it to both.

---

## Reporting a bug

Please include:

- **What you did** and **what you expected** to happen.
- **What happened instead**, including the full text of the error.
- **The contents of `logs/launcher.log`** if the launcher was involved — it records
  every state transition, and it is usually enough to find the cause.
- Your **Python version** (`python --version`) and **Windows version**.

A screenshot of the figure helps a lot when the issue is visual.

---

## Pull requests

- One topic per pull request.
- Say what changed and why in the description; link the issue if there is one.
- Make sure all the test scripts above pass.
- If you changed packaging, run `python 打包.py --all`, **unpack the zip into an empty
  directory and run it again** before you push.

---

## Making a release

0. **Check the copyright line.** `LICENSE` currently reads:

   ```
   Copyright (c) 2026 颜九禾
   ```

   If the project is later transferred or maintained by someone else, update that
   line — but keep the rest of the MIT text **verbatim**. The licence only works if
   it is the unmodified MIT text.

1. Rebuild and verify the archive:

   ```powershell
   python 打包.py --all
   ```

   The release gate must pass. It unpacks the zip into a temporary directory and
   actually imports everything from the unpacked copy — if it goes red, do not
   publish.

2. Unpack `dist/实验数据可视化工具-v1.0.zip` into an empty directory and run it once
   more by hand.

3. Upload the archive as a **GitHub Release asset** (not as a commit — it is 345 MB
   and it is a build artefact).

4. Update the version in `launcher.py`, `app/main.py` and `打包.py`, then tag the
   release.

### Publishing the repository without Git installed

`scripts/tools/github-oneclick.ps1` publishes the repository through the GitHub API,
so you do **not** need Git installed:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\tools\github-oneclick.ps1
```

It opens the GitHub token page, reads the token from your clipboard, creates the
repository (as **Private**), uploads every file that `.gitignore` allows, and verifies
the uploaded bytes against the local ones. Afterwards, flip the repository to
**Public** under *Settings → General → Danger Zone → Change visibility*, and delete
the token.

If you do have Git, a normal `git init` / `git add` / `git commit` / `git push` works
just as well.

---

## License

Contributions are accepted under the [MIT License](LICENSE).
