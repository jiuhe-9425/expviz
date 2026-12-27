# Development Notes · Experimental Data Visualization Tool

> This document records the **real problems hit while building this tool**, each written as
> **symptom → root cause → fix → how to prove it**.
>
> Most of them are not framework bugs. They are **Windows default behaviour** and
> **semantic differences between two dependency versions**.
> They still apply on another machine, with another set of versions.

The Chinese version of this document lives in [`开发踩坑记录.md`](./开发踩坑记录.md).

---

## Table of contents

| Group | Count | Topic |
|---|---|---|
| [A. Dependencies and packaging](#a-dependencies-and-packaging) | 8 | offline wheels, wheel tags, exclusion rules |
| [B. Version differences](#b-version-differences) | 4 | the dev machine ≠ the target machine |
| [C. Windows entry scripts](#c-windows-entry-scripts) | 4 | how cmd.exe reads a batch file |
| [D. Streamlit behaviour](#d-streamlit-behaviour) | 3 | how it decides what it is |
| [E. Encoding and fonts](#e-encoding-and-fonts) | 5 | getting Chinese to render, string escapes |
| [F. Methodology](#f-methodology) | 10 | how to stop stepping on the same rake |
| [G. Consistency](#g-consistency) | 5 | several statements that must line up |
| [H. Containers and images](#h-containers-and-images) | 5 | Docker, build context, Linux differences |
| [I. Startup and experience](#i-startup-and-experience) | 1 | three layers stacked behind "double-click does nothing" |
| [J. Release and distribution](#j-release-and-distribution) | 4 | asset names, large uploads, the download path in China, reproducible builds |

**Look it up by symptom** → [Quick lookup table](#quick-lookup-table): all 49 entries, one line each.
**Want to see how this project was actually built** → [Project walkthrough](#project-walkthrough).

---

## Quick lookup table

> When something breaks, **find the symptom here first**, then open the matching entry in
> groups A–J for the full evidence. This table only carries the one-line conclusion.

**A. Dependencies and packaging**

| Symptom | Entry | Root cause | Fix |
|---|---|---|---|
| The offline install hangs, pip backtracks forever | A1 | open version ranges | pin exact versions |
| The generated lock file has only 31 packages, numpy/pandas missing | A2 | the ABI tag was written `cp11`, it must be `cp311` | generate with `packaging.tags`, never by hand |
| protobuf is excluded from every lock file | A3 | an `abi3` baseline lives in the **py tag** | the tag rule must cover the py tag |
| After unpacking into an empty directory numpy/pandas all fail to import | A4 | the exclusion `*.py[cod]` also removed `.pyd` | anchor the rule, exclude `.pyd` separately |
| The delivery archive contains 13 `.exe` files | A5 | pip generates console-script launchers | delete them, always call `python -m` |
| `pip download` runs 5 minutes and produces 0 files | A6 | the official index is extremely slow on some networks | use a mirror |
| After unpacking, `import pandas` blows up | A7 | a non-anchored exclusion swallowed a same-named directory inside the dependencies | always anchor exclusions to the project tree |
| Dependencies refuse to install on a Python 3.10 machine | A8 | the lock file "degraded" into another version | fail loudly, never degrade |

**B. Version differences**

| Symptom | Entry | Root cause | Fix |
|---|---|---|---|
| The box plot fails to render in the packaged environment but works on the dev machine | B1 | matplotlib 3.11 removed `labels` from `boxplot` | use `tick_labels` |
| A wall of deprecation warnings on every rerun | B2 | `use_container_width` is past its deprecation date | use `width="stretch"` |
| Switching an option raises KeyError | B3 | `format_func` is applied to the **display name** | look up by a stable id, render the label through i18n |
| The delivered package raises SyntaxError on Python 3.11 | B4 | a backslash inside an f-string expression | move it into a variable |

**C. Windows entry scripts**

| Symptom | Entry | Root cause | Fix |
|---|---|---|---|
| Double-clicking the .cmd flashes a console and errors | C1 | cmd.exe reads batch files as ANSI code page | pure ASCII .cmd, English comments |
| Parsing still misbehaves even with pure ASCII | C2 | the .cmd used LF line endings | .cmd must be CRLF |
| Double-clicking reports "file not found" | C3 | "program name + arguments" was quoted as one variable | quote them separately |
| The elevation script cannot tell whether it is admin | C4 | `WindowsIdentity.IsInRole` does not mean what you assume | probe for real (`net session`) |

**D. Streamlit behaviour**

| Symptom | Entry | Root cause | Fix |
|---|---|---|---|
| `streamlit run` dies with a RuntimeError | D1 | it decides "development mode" by looking for `site-packages` in the install path | the dependency path must contain `site-packages` |
| The test says "switching to the box plot failed" but `at.exception` is empty | D2 | `st.stop()` makes exceptions **disappear** | assert the state change, not "no exception" |
| `at.file_uploader` → AttributeError | D3 | AppTest does not support uploader/download_button | verify those two through e2e or HTTP |

**E. Encoding and fonts**

| Symptom | Entry | Root cause | Fix |
|---|---|---|---|
| Every Chinese character in the figure is a tofu box | E1 | mismatched dictionary keys | align the keys with the i18n dictionary |
| Setting `font.family` still produces tofu boxes | E2 | matplotlib falls back **per character**, it does not pick one font | per-character fallback + a candidate list |
| `C:\users` in a CSV comes out as `C:users` | E3 | the backslash is eaten by a Python string | raw string / pass it as an argument |
| The exported source contains Chinese full-width brackets while the UI is English | E4 | Chinese punctuation leaks into English artefacts | a separate punctuation table for English |
| The image clearly has a Chinese font package installed, yet every glyph is a box | E5 | the first face in a `.ttc` is not necessarily Simplified Chinese | pick the Simplified face explicitly |

**F. Methodology**

| Symptom | Entry | Root cause | Fix |
|---|---|---|---|
| It runs fine on the dev machine and fails inside the package | F1 | "it runs on my machine" ≠ "it runs inside the package" | the gate unpacks into an empty directory and really runs it |
| The gate is green but the package is broken | F2 | the gate asserts the **code**, not the **artefact** | assert the artefact |
| The gate itself is wrong and still green | F3 | the gate has no **reverse self-test** | break the artefact on purpose, the gate must go red |
| After a failure you cannot tell which step broke | F4 | the subprocess output was swallowed by DEVNULL | failures must leave a trace |
| Small samples are fine, real data crashes | F5 | small samples never exercise the large-data path | run it at real scale |
| Whatever you type into the sidebar boxes changes nothing | F6 | the input has no **verifiable** path to the artefact | every input needs an assertion |
| The fixture does not look like reality, so the test proves nothing | F7 | the fixture does not mimic the real shape | build the fixture from the real shape |
| After one e2e run a zombie holds the port | F8 | the test did not clean up **its own** subprocesses | the test cleans up after itself |
| Any web page can reach the guide page | F9 | the local HTTP endpoint had no least privilege | bind 127.0.0.1 only + a one-shot token |
| No Docker on the dev machine, so the image cannot be verified | F10 | it cannot be built locally | reproduce it with the **same commands + same dependencies** on the target interpreter |

**G. Consistency**

| Symptom | Entry | Root cause | Fix |
|---|---|---|---|
| The comment says "group mean", the code computes the whole-column mean | G1 | the comment drifted from the code | a comment must be checkable against the code |
| In the bar chart the `分组` column is not among the choices | G2 | the "common usage" was excluded from the candidates | keep the common usage in the candidates |
| The downloaded data.csv has an extra anonymous index column | G3 | the export and the embedded source data disagree | export and source share one dataset |
| Uploading a .xlsx says "unsupported" | G4 | the widget's type list and the reading logic disagree | align both lists |
| A user on Python 3.10 sees "no network needed" and then hangs on a download | G5 | "the package ships offline wheels" ≠ "this machine can install offline" | read the version range from the lock file, three distinct messages |

**H. Containers and images**

| Symptom | Entry | Root cause | Fix |
|---|---|---|---|
| `docker build` sits at "transferring context" | H1 | the build context was not pruned | prune 720MB via .dockerignore |
| Installing the dependencies inside the image fails | H2 | the Windows dependency lock was used in the image | the image gets its own lock |
| The container will not start / the health check fails | H3 | the CMD and HEALTHCHECK do not match "the one that was really run" | align them item by item |
| `docker build` fails right at the start | H4 | connecting directly to Docker Hub times out, at the **base image pull** | configure registry-mirrors |
| `docker images` shows 1.12GB but the gate says it is fine | H5 | the image size comes in two numbers | judge by the exact `.Size` bytes |

**I. Startup and experience**

| Symptom | Entry | Root cause | Fix |
|---|---|---|---|
| Double-clicking the shortcut "does not open", although the app actually starts and the screen stays blank for a minute | I1 | three layers stacked: 18 s of dead port probing + no feedback in silent mode + compiling on first start | filter ports with bind + a "starting" page + precompiled `.pyc` |

**J. Release and distribution**

| Symptom | Entry | Root cause | Fix |
|---|---|---|---|
| The asset on the Release is named `-v1.0.zip` | J1 | the server eats the Chinese asset name entirely | probe with 8 bytes first, fall back to an ASCII name |
| The 345 MB upload dies around 250 MB | J2 | a single long connection gets reset by intermediate devices | stream + auto-retry + delete the truncated asset |
| Clicking download does nothing / downloads 0 bytes | J3 | the GitHub asset domains are DNS-poisoned | accelerator prefix + SHA256 verification |
| No source change, yet the sha256 of a fresh build differs | J4 | the build picked up the system Pillow | pin `PYTHONPATH=vendor/site-packages` when packaging |

---

## Project walkthrough

> This project hit 49 problems, but there are really only **five root causes**:
> ① "it looks right" ≠ "it is right" (you verified the wrong thing);
> ② environment and version differences;
> ③ encoding / line endings / quoting on a Chinese Windows;
> ④ state that leaves no trace, is not isolated, or is not cleaned up;
> ⑤ the network. **Each class is worth remembering — not the 49 details.**

| Stage | What was built | The most typical pitfall of that stage |
|---|---|---|
| 1. Offline dependencies | 68 wheels + a pre-extracted site-packages + three version locks | A1 open version ranges → pip backtracks forever; A2/A3 wrong tags → missing packages in the lock |
| 2. Packaging and gate | `打包.py`: flat layout, exclusion rules, precompiled bytecode, mtime normalisation | A4 the exclusion rule removed `.pyd` too; F2 the gate must assert the **artefact** |
| 3. The application | clean → detect column roles → five chart types → export PNG/SVG/CSV/**source** | B1 a removed parameter; E1/E2/E5 the tofu-box trio; G1/G3 comment-vs-export consistency |
| 4. Bilingual | runtime language switch + dual-language documents | E4 Chinese punctuation leaking into English artefacts; B4 f-string backslash → SyntaxError on 3.11 |
| 5. Windows entry points | 启动.cmd / 启动静默.vbs / illustrated guide / desktop shortcut | C1/C2 Chinese and line endings; C3 quoting; F9 least privilege for the local endpoint |
| 6. The image | Dockerfile + compose + CI + a size gate | H1 a 720MB build context; H4 pulling Docker Hub from China; H5 the size comes in two numbers |
| 7. Experience rework | "double-click does nothing" split into three layers, fixed one by one | I1 18 s of dead port probing + no feedback + compiling on first start (54s → 13.7s) |
| 8. Publishing | repository + release asset + checksum + green CI | J1 the Chinese asset name eaten; J2 the 250 MB cut; J3 DNS poisoning; J4 Pillow version drift |

**The three worth remembering above all** (if you only keep three):

1. **The gate must assert the artefact, not the code** (F2/F3) —
   a wrong exclusion rule is invisible on the dev machine; it only shows up when you
   unpack into an empty directory and really run it.
2. **For anything generated "on the fly", first confirm which copy of the dependencies
   was used** (J4) — same source, same machine, a different Pillow produced a different
   sha256.
3. **When a user says "it does not open", ask "what is on the screen" first** (I1) —
   "no reaction" and "it did not start" are two different things; here both were "no
   reaction", while the app had actually started perfectly well.

---

## A. Dependencies and packaging

### A1. Open version ranges → pip backtracks forever, offline install hangs

**Symptom**: the offline repository already held 68 wheels, but
`pip install --no-index --find-links ... -r requirements.txt` ran for
**2 minutes with no output at all** (the target directory was never even created).
Widening the version range did not help.

**Root cause**: with an open range, pip's resolver has to explore combinations of
candidates. `--no-index` only forbids *index access*; the **resolution still happens**.

**Fix**: an offline bundle must **pin exact versions**. With `==` there is nothing to
choose between, and the install finished in **101.8 seconds for 44 packages**.

**How to prove it**:

```python
# One lock file per target Python version.
# contourpy / numpy differ between cp311 and cp312+, so a single global lock
# can never satisfy both.
```

```powershell
pip install --no-index --find-links vendor\wheels --target vendor\site-packages `
  -r vendor\locks\requirements-py3.13.txt
```

---

### A2. The wheel ABI tag is `cp311`, not `cp11`

**Symptom**: the generated lock file contained only 31 packages —
**numpy / pandas / matplotlib / pyarrow were all missing**.

**Root cause**: CPython's ABI tag concatenates major and minor version:
`3.11 → cp311`, `3.13 → cp313`. Building it from `f"cp{minor}"` gives `cp11`
for 3.11, which never matches anything.

**Fix**:

```python
def _cp_tag(pyver: str) -> str:
    parts = pyver.split(".")
    return "cp" + parts[0] + (parts[1] if len(parts) > 1 else "0").zfill(2)
```

**How to prove it**: grep the key packages in the generated lock file — one missing
means the tag maths is wrong:

```powershell
Select-String -Path vendor\locks\requirements-py3.13.txt -Pattern 'numpy|matplotlib|pandas|pyarrow'
```

---

### A3. An `abi3` baseline lives in the **py tag**, not the abi tag

**Symptom**: protobuf was excluded from every lock file, and Streamlit depends on it →
every offline install was guaranteed to fail.

**Root cause**: a wheel filename is `{pytag}-{abitag}-{plattag}`.
In `protobuf-7.37.1-cp310-abi3-win_amd64.whl`, the **pytag is `cp310` (the baseline
version lives here)** and the abitag is just `abi3` (three letters). Looking for
`cp310-abi3` inside the abi tag finds nothing.

**Fix**: the abi3 compatibility check has to use the **py tag** baseline:

```python
if "abi3" in abi_tag:
    m = re.match(r"cp(\d+)", py_tag)      # ← py_tag, not abi_tag
```

---

### A4. `*.py[cod]` also excludes `.pyd`

**Symptom**: the package worked perfectly on the dev machine, but **after unpacking into
an empty directory numpy/pandas/matplotlib all failed to import**.

**Root cause**: `*.py[cod]` is the idiomatic gitignore shorthand for `.pyc`/`.pyo`/`.pyd`
— and `.pyd` here is **exactly the native extension module** of
numpy/pandas/matplotlib. On the dev machine the files are already there, so the bug
is completely invisible.

**Fix**: exclude bytecode only:

```gitignore
*.pyc
*.pyo
```

**How to prove it**: this one can *only* be found by unpacking into an empty directory
and running it again, so it has to live in the release gate:

```python
# Release gate: assert against the entries inside the zip, not against the code
for pkg in ("numpy", "pandas", "matplotlib"):
    pyd = [n for n in names if n.startswith(f"vendor/site-packages/{pkg}/") and n.endswith(".pyd")]
    if not pyd:
        problems.append(f"vendor/site-packages/{pkg}/ has no .pyd — the exclusion rule ate the native extensions")
```

> **Lesson**: "it runs on my machine" is **not** "it runs inside the package".
> The dev machine's dependencies are already installed, so **a broken exclusion rule
> cannot show up there**.

---

### A5. pip generates console-script `.exe` files

**Symptom**: after the offline install, the dependency directory contained 13 `.exe`
files (`streamlit.exe`, `f2py.exe`, … 105 KB each).

**Root cause**: `pip install --target` drops a set of launchers into `<target>/bin`.

**Fix**: this tool always calls `python -m streamlit` and **never uses those launchers**,
so they are removed right after the install. That keeps the promise "no `.exe` file is
ever produced" actually true:

```python
for exe in PYLIBS.rglob("*.exe"):
    exe.unlink()
```

> `.pyd` files are kept — they are not `.exe`, and they do not trigger Defender's
> heuristics for "packed executables".

---

### A6. The official index is extremely slow on some networks

**Symptom**: `pip download` ran for **5 minutes and produced 0 files**.

**Root cause**: `pypi.org` responds very slowly on this network (904 ms for an index
HEAD request, and much worse for large files).

**Fix**: use the Tsinghua mirror and keep the official index as a fallback:

| Index | Index response | 12.6 MB download |
|---|---|---|
| `pypi.org` | 904ms | still unfinished after 5 minutes |
| `pypi.tuna.tsinghua.edu.cn` | 344ms | **5.3 s (18.6 MB/s)** |

```python
INDEX_MIRRORS = [
    "https://pypi.tuna.tsinghua.edu.cn/simple",
    "https://pypi.org/simple",        # fallback
]
```

---

### A7. A non-anchored exclusion rule swallows same-named directories inside the dependencies

**Symptom**: after unpacking the release archive, `import pandas` blew up:

```
ModuleNotFoundError: No module named 'pandas.core.tools'
```

Everything was fine on the dev machine — the dependencies are already there.
The Streamlit health check **also still passed**, because Streamlit only executes
`main.py` once a browser connects.

**Root cause**: `.packageignore` contained `tools/` (not anchored). In the packager's
matcher, a non-anchored rule matches a same-named directory at **any level** of the
path, so:

```
vendor/site-packages/pandas/core/tools/     ← pruned entirely
vendor/site-packages/pyparsing/tools/       ← pruned as well
```

`pandas.core.tools.timedeltas` is a runtime dependency of pandas, not a test file.

**Fix**: write the two rules separately, with the intent spelled out:

```gitignore
# The project's own development directories: **must be root-anchored**
/tests/
/tools/

# Test directories shipped inside third-party packages: **deliberately wide**
*/tests/
```

And an anchored rule must actually be anchored — match it component by component from
the root, rather than with a plain `fnmatch(rel, pat)` (fnmatch's `*` happily eats
`/` as well).

**How to prove it**: the release gate must **unpack into an empty directory and
actually import everything**:

```python
tmp = Path(tempfile.mkdtemp(prefix="expviz_gate_"))
with zipfile.ZipFile(zip_path) as z:
    z.extractall(tmp)
env["PYTHONPATH"] = str(tmp / "vendor" / "site-packages")
subprocess.run([sys.executable, "-c",
                "import pandas, numpy, matplotlib, streamlit\n"
                "import pandas.core.tools.timedeltas"], env=env, check=True)
```

> Inspecting the **entry names** in the zip cannot find this: an excluded path is
> simply *not there*, so you have to know it was supposed to be there to notice.
> **Only a real import fails.**

---

### A8. A lock file must not "degrade into another version"

**Symptom**: on a Python 3.10 machine the dependency install failed, and the log was
full of "no matching distribution found for cp310".

**Root cause**: `lock_file()` could not find the exact lock for the current version, so
it **degraded into "take the oldest one with the same major version"** — Python 3.10
picked up the 3.11 lock, and since the wheel ABI tag is `cp311`, installing it on 3.10
was guaranteed to fail.

It looks like "having a fallback is better than having nothing", but the actual
consequence is this: the user *does* have the offline bundle, yet gets stuck at
"it will not install" and assumes the tool is broken. **A silent fallback to the wrong
version is far worse than saying outright "your version is not supported".**

**Fix**: **return `None` when there is no exact match**, let the caller fall back to
"an open version list + an online install", and state the reason in the log:

```python
exact = locks / f"requirements-py{minor}.txt"
return exact if exact.is_file() else None   # no match → return None, never degrade
```

Pre-ship the offline dependencies for exactly the Python versions you locked; for every
other version, honestly say "this one needs an online install".

**How to prove it**: substitute `sys.version_info` with 3.9 / 3.10 / 3.14 and assert
that `lock_file()` returns `None` instead of somebody else's lock.

---

## B. Version differences

### B1. matplotlib 3.11 removed `labels` from `boxplot`

**Symptom**: the box plot failed to render in the **packaged** environment while
working fine on the **dev machine**.

**Root cause**: `Axes.boxplot`'s `labels` argument was renamed to `tick_labels` in 3.9
and **fully removed in 3.11**. The dev machine runs Anaconda's matplotlib 3.10.0; the
package ships 3.11.2.

**Fix**: try both names:

```python
try:
    bp = ax.boxplot(data, tick_labels=tick_names, **kw)   # matplotlib >= 3.9
except TypeError:
    bp = ax.boxplot(data, labels=tick_names, **kw)        # older versions
```

**How to prove it**: the tests **must run against the delivered dependencies**, never
against the dev machine's environment:

```python
VENDOR = Path(__file__).parent.parent / "vendor" / "site-packages"
if VENDOR.is_dir():
    sys.path.insert(0, str(VENDOR))     # takes priority over site-packages
```

> **This is the most expensive lesson in the project**: if the tests run on the dev
> machine, this bug survives all the way to the user — and it only explodes on the
> target machine.

---

### B2. `use_container_width` is past its deprecation date

**Symptom**: Streamlit printed a wall of deprecation warnings on every rerun.

**Root cause**: the project declares that `use_container_width` is removed after
2025-12-31 in favour of `width="stretch"`. (The dev date of this project is 2026-12 —
already past that.)

**Fix**: switch everything to `width="stretch"` and raise the dependency floor to
`streamlit>=1.50` (earlier versions have no `width` parameter).

---

### B3. `selectbox`'s `format_func` lookup raises KeyError

**Symptom**: when the options are written as **display names**, `format_func` gets
applied to the display name a second time → KeyError.

**Root cause**: on some code paths `format_func` is applied to values that are
*already* display names. In production Streamlit passes the raw key, so it normally
does not blow up — but it is a fragile pattern.

**Fix**: do not look up a table inside `format_func`; use a forward
"display name → value" mapping instead:

```python
CHART_KEY_BY_LABEL = {v: k for k, v in CHART_TYPES.items()}
chart_label = st.selectbox("Select a chart", options=list(viz.CHART_TYPES.values()))
chart_type = viz.CHART_KEY_BY_LABEL.get(chart_label, "line")
```

---

### B4. A backslash inside an f-string expression → Python 3.11 raises SyntaxError immediately

**Symptom**: the delivered package promises support for Python 3.11–3.13 (a cp311 wheel
and a py3.11 lock are preloaded), but on a **3.11 machine it crashes on startup**:

```
File "app/theme.py", line 268
    )
    ^
SyntaxError: f-string expression part cannot include a backslash
```

Even `import theme` never gets through — the app has no chance to run at all.

**Root cause**: only PEP 701 (Python 3.12) allows a backslash inside the **expression
part** of an f-string:

```python
# legal on 3.12+, a syntax error on 3.11
f"    'figure.facecolor': {'\\'white\\'' if white else '\\'none\\''},"
```

The dev machine runs Python 3.13, so writing this raised nothing at all;
**the Dockerfile says `FROM python:3.11-slim`** — that path was broken too.

**Fix**: compute the value first and then concatenate it; put only a variable inside the
f-string:

```python
face = "'white'" if white else "'none'"
...
f"    'figure.facecolor': {face},"
```

**How to prove it**: do both of these —

① **really run it on every promised Python version** (`tests/multipython_test.py`):
create 3.11 / 3.12 environments with conda, do a fully offline install **under the target
interpreter**, then read the data → clean it → plot with the dependencies that were
installed:

```bash
conda create -y -n expviz311 python=3.11 --override-channels -c <mirror>
python tests/multipython_test.py --python <env>/python.exe --expect-lock
```

② **a syntax guard that needs no extra interpreter** (`tests/regression_test.py`):
`ast.parse(feature_version=(3,11))` **cannot catch** this trap (f-strings go through
another lexer), but "does the expression part of an f-string contain a backslash" can be
decided statically:

```python
for node in ast.walk(tree):
    if isinstance(node, ast.JoinedStr):
        for part in node.values:
            if isinstance(part, ast.FormattedValue):
                seg = ast.get_source_segment(src, part.value) or ""
                if "\\" in seg:
                    ...   # this line is a syntax error on 3.11
```

> **Lesson**: "it runs on my machine" is **not** "it runs on every version I promise to
> support". Whenever a project publicly declares support for several Python versions, it
> needs verification on **several interpreters**; with only one interpreter at hand, at
> least add a static syntax guard as a backstop.
> This one only exploded because 3.11 was actually run — the static guard was added
> afterwards.

---

## C. Windows entry scripts

### C1. cmd.exe reads batch files as **ANSI code page** → Chinese breaks the line boundaries

**Symptom**: double-clicking `启动.cmd` flashed a console and printed:

```
'rrorlevel' is not recognized as an internal or external command
'rem' is not recognized as an internal or external command
nor was unexpected at this time.
```

**Root cause**: cmd.exe reads batch files using the **console ANSI code page**
(936 on Chinese Windows). UTF-8 Chinese bytes get reinterpreted as GBK, and every
Chinese character then becomes 1–2 characters. cmd's "read a line" and "character
count" no longer agree → line boundaries shift → later commands get chopped into
fragments. Writing `chcp 65001` mid-file does **not** reliably change how the
remaining lines are parsed.

**Fix**: **keep the entry scripts pure ASCII**. All Chinese lives in the browser
(`guide/index.html`, UTF-8) and in the log file (`logs/launcher.log`, UTF-8).

Runtime-expanded paths (`%~dp0`) are safe even with Chinese in them — those go
through the Unicode API.

**How to prove it**:

```powershell
cmd /c 启动.cmd    # exit code is not 255, and the output has no "was unexpected"
```

**Release gate**:

```python
non_ascii = [ln for ln in text.splitlines() if any(ord(c) > 127 for c in ln)]
if non_ascii:
    problems.append(f"{entry} contains non-ASCII characters — cmd.exe will misread the line boundaries")
```

---

### C2. `.cmd` files must use **CRLF** line endings

**Symptom**: same as above, but parsing still misbehaved even with pure ASCII.

**Root cause**: batch files with LF endings behave unreliably around `goto` and labels.

**Fix**: normalise them at packaging time and assert it in the gate:

```python
if b"\r\n" not in raw:
    problems.append(f"{entry} is not CRLF")
```

---

### C3. "Program name + arguments" cannot live in one variable that is then quoted as a whole

**Symptom**: the user double-clicked the launcher and got:

```
'"py -3"' is not recognized as an internal or external command
```

**Root cause**:

```bat
set "PYEXE=py -3"
"%PYEXE%" "%HERE%launcher.py" --first-run
```

`PYEXE` holds `py -3`, and quoting it as a whole makes cmd look for a program **named
`"py -3"`**.

**Why the local machine cannot reproduce it**: the dev machine runs Anaconda, which has
**no `py` launcher**, so the `.cmd` always takes the `python` branch. The official
python.org installer **always** installs `py.exe`, so every new user who installed
Python following the guide page breaks on the first double-click.

**Fix**: store the program name and the arguments **separately**, and pass the
arguments unquoted:

```bat
set "PYEXE=py"
set "PYARGS=-3"
"%PYEXE%" %PYARGS% "%HERE%launcher.py" --first-run
```

**How to prove it**: checking the bracket balance is not enough — the `.cmd` has to
**actually be run**, and in a scenario that does not normally exist on the dev machine:
"there is a `py` launcher" (see F7). What you assert is the **argument vector the fake
py received**: `launcher.py` is complete, `--first-run` is there, and `-3` did not end up
inside the script name.

---

### C4. Deciding "am I currently an administrator" — you cannot just assume `WindowsIdentity.IsInRole`

**Symptom**: one line in the elevation script —

`[Security.Principal.WindowsIdentity]::GetCurrent().IsInRole(...)`

— reported `Method invocation failed because [System.Security.Principal.WindowsIdentity] does not contain a method named 'IsInRole'`, and the script died on the spot: it never even reached the elevation part.

**Root cause**: on some .NET versions (the .NET Core `WindowsIdentity` inherits directly from `ClaimsIdentity`) **there is no `IsInRole`** — this is not "insufficient permissions", the **method simply does not exist**. The error message reads like a permission problem, which makes it easy to misjudge as "the script failed because it had no permissions".

**Fix**: test with `WindowsPrincipal` (every version has it), then fall back to the integrity level SID:

```powershell
$wi = [System.Security.Principal.WindowsIdentity]::GetCurrent()
$wp = New-Object -TypeName System.Security.Principal.WindowsPrincipal -ArgumentList $wi
$isAdmin = $wp.IsInRole([System.Security.Principal.WindowsBuiltInRole]::Administrator)
# Fallback: the high integrity level SID is S-1-16-12288
```

**How to prove it**: run it once in a **non-elevated** process; it must return False (returning True is the broken case):

```powershell
whoami /groups | Select-String 'S-1-16-'   # medium integrity = S-1-16-8192
```

One more pitfall from the same source: **a native command writing to stderr** (`docker info` does it whenever the engine is not running) gets wrapped into an ErrorRecord in PowerShell 5.1, so a script with `$ErrorActionPreference = 'Stop'` gets interrupted by its own log output. When driving an external tool, **check the exit code instead**.

---

## D. Streamlit behaviour

### D1. Streamlit decides it is in development mode by looking for `site-packages` in its install path

**Symptom**: `streamlit run` refused to start:

```
RuntimeError: server.port does not work when global.developmentMode is true.
```

**Root cause** (from `streamlit/config.py`):

```python
def _global_development_mode() -> bool:
    return (not env_util.is_pex()
            and "site-packages" not in __file__
            and "dist-packages" not in __file__
            and "__pypackages__" not in __file__)
```

A `pip install --target` tree at `vendor/pylibs/streamlit/...` does not contain the
string `site-packages` → it is treated as **development mode** → `server.port` is refused.

**Worse**: development mode also widens CORS to
`Access-Control-Allow-Origin: *`, which is not something a local-only tool wants.

**Fix**: install the dependencies into a directory whose name *contains*
`site-packages`:

```python
PYLIBS = VENDOR / "site-packages"
```

Plus one belt-and-braces flag (in case the tree ever moves):

```
--global.developmentMode=false
```

---

### D2. `st.stop()` makes exceptions **disappear** — tests see "nothing happened"

**Symptom**: the UI test reported "switching to the box plot failed", but
`at.exception` was empty.

**Root cause**: when rendering fails, `main.py` does:

```python
except Exception as exc:
    st.error(...); st.caption(...); st.stop()
```

`st.stop()` is not an exception, so AppTest never sees it → **the failure is silently
swallowed**.

**Fix**: a test must not only look at `at.exception`; it has to assert that the element
that *should* appear really did (here: the "current configuration" summary). Assert
the artefact, not the exception.

---

### D3. AppTest does not support `file_uploader` / `download_button`

**Symptom**: `at.file_uploader` → AttributeError; `at.get("download_button")` → empty.

**Root cause**: Streamlit's AppTest element tree only implements a subset of widget
types.

**Fix**: drive the app through its own **sample-data entry point**, which exercises
the exact same read → clean → detect → draw → export path:

```python
at.session_state["use_sample"] = True
at.run()
```

Also note: text inside `st.caption` / `st.info` is **not** in `at.markdown`, so
asserting on UI copy has to walk several element types.

---

## E. Encoding and fonts

### E1. Mismatched dictionary keys → CJK font fallback lost, palette lost

**Symptom**: every Chinese character in the figure was a tofu box:

```
UserWarning: Glyph 23384 (\N{CJK UNIFIED IDEOGRAPH-5B58}) missing from font(s) DejaVu Sans.
```

**Root cause**: `apply_style()` returns the keys `latin/cjk/colors`, while `rc_block()`
reads `latin_font/cjk_font/palette_colors`. **The key names do not line up, both values
are silently dropped, and nothing raises.**

**Fix**: make `apply_style()` return something that can be fed **directly** into
`rc_block()`; do not make every caller carry the values by hand:

```python
out = style_to_dict(cfg, resolved)   # key names strictly aligned with rc_block
out["resolved"] = resolved
return out
```

**How to prove it**: add a gate assertion that the CJK font name appears in the
generated `rc_block` output.

---

### E2. matplotlib handles Chinese with **per-character fallback**, not with a single font

**Symptom**: `font.family = ['Arial', 'Microsoft YaHei']` still produced tofu boxes.

**Root cause**: matplotlib only supports per-character font fallback from 3.6 onwards.
The `font.sans-serif = [...]` form picks **the first font that exists** in the list and
does not fall back per character.

**Fix**: give `font.family` a **list of concrete font names**:

```python
"font.family": [latin, cjk]     # Latin glyphs use Arial, CJK falls back automatically
```

and set `axes.unicode_minus = False` (the minus sign turns into a box in many CJK
fonts).

**How to prove it**: the exported SVG should contain readable Chinese characters:

```python
svg = fig_to_bytes(fig, "svg").decode("utf-8")
assert "对照组" in svg
```

> Note: with `svg.fonttype='none'` the text stays editable text; `'path'` converts it
> to outlines so it renders identically everywhere but is no longer editable — both
> are offered as a switch.

---

### E3. Packing CSV into a Python string eats the backslashes

**Symptom**: the data contained `C:\users` (a Windows path, very common) and the
generated source was a syntax error straight away:

```
SyntaxError: (unicode error) 'unicodeescape' codec can't decode bytes ...
truncated \uXXXX escape
```

**Root cause**: the CSV text was pasted straight into a Python triple-quoted string, and
Python treats `\u` `\n` `\t` `\r` as escape sequences:

| Content in the data | After Python parses it |
|---|---|
| `C:\users` | Syntax error (`\u` is not followed by 4 hex digits) |
| `C:\new` | `C:` + newline + `ew` — **the data is silently corrupted** |
| `C:\temp` | `C:` + tab + `emp` |

**Fix**: write every backslash twice, so that Python parses it back as exactly one:

```python
safe = csv.replace("\\", "\\\\")
```

Also, the closing `"""` must be separated from the content by a newline — if the last
line ends with a `"`, sitting right next to `"""` it would be read as the end of the
string.

**How to prove it**: build a batch of **nasty** values (`C:\users`, `C:\new\folder`,
`a\b`, a trailing backslash, `C:\u0041`) and assert two things: ① the generated
source runs standalone; ② the data is restored **byte for byte**.

```python
ns = {"__name__": "expviz_regression"}
exec(compile(code, "<x>", "exec"), ns)
assert list(ns["df"]["路径"]) == nasty
```

> **Lesson**: asserting "it runs" is not enough — assert that **the data did not
> change**. The `\n` case does not raise; it just quietly corrupts the data.

---

### E4. Chinese punctuation leaks into the English artefacts

**Symptom**: with the English interface selected, the exported Python source contained
the full-width Chinese brackets `（）`; and in the Chinese interface, the heatmap
colour-bar title said the English word `of`.

**Root cause**: those strings are **hard-coded** in the generation template and never
go through i18n:

```python
ax.set_title(spec.title + f"(（{METHOD}）)")   # full-width brackets hard-coded
cbar.set_label(f"{AGG} of {Y}")               # English "of" hard-coded
```

**Fix**: let both the brackets and the wording follow the interface language, and **pin
the language down at generation time** (the generated script is static; there is no i18n
available at run time):

```python
suffix_tpl = i18n.tr("gen_corr_suffix", lang, m="{m}")   # Chinese （{m}） / English " ({m})"
```

The aggregation-method names are inlined as a dictionary in the **current language** as
well, so that changing `AGG` in the script also changes the colour-bar title.

**How to prove it**: generate once in each language and assert that "the Chinese build
uses the full-width brackets, the English build does not" and "the Chinese build does
not use `of`, the English build does", then assert that the **English source contains
zero Chinese characters** (the column names themselves are ASCII, otherwise the check
misfires).

---

### E5. The first font face in a font collection (`.ttc`) is not necessarily "Simplified Chinese"

**Symptom**: the image clearly had a Chinese font package installed, yet every Chinese
character in the figure was a tofu box — while the very same code ran perfectly fine
on Windows.

**Root cause**: Debian's `fonts-noto-cjk` ships a **font collection**: a single
`NotoSansCJK-Regular.ttc` file holds 10 font faces, and **the first one is
`Noto Sans CJK JP` (Japanese)**; Simplified Chinese is the 3rd face:

```
face[0] family='Noto Sans CJK JP'
face[1] family='Noto Sans CJK KR'
face[2] family='Noto Sans CJK SC'   ← this is the one we want
...
```

Older matplotlib versions only register the **0th face** of a collection, while the
candidate list in the code says `"Noto Sans CJK SC"` → the exact match misses → the CJK
font ends up None → tofu boxes.

**Fix**: the candidate list needs **two levels** of matching:

1. first pick by the exact name list (so the generally best-looking one is chosen);
2. when that misses, sweep once more by **keyword** (`cjk` / `yahei` / `noto sans sc` /
   `source han` …).

```python
def pick_cjk_font(available):
    for cand in _CJK:                      # level one: exact
        if cand in available:
            return cand
    for hint in _CJK_HINTS:               # level two: keyword fallback
        for low, orig in sorted((n.lower(), n) for n in available):
            if hint in low:
                return orig
    return None
```

Note that the fallback **must not pick at random**: when only Latin fonts are
available it has to return None, otherwise the Latin text would be taken over by the
CJK font and the glyphs would look bad.

**How to prove it**: new matplotlib versions (3.6 onwards) register every face of a
collection, so both ends have to be checked:

```python
# ① simulate "only one CJK font is available" and check whether it gets picked
#    (covering the font names of the various distributions)
theme.pick_cjk_font({"Noto Sans CJK JP"})   # → "Noto Sans CJK JP"
theme.pick_cjk_font({"Arial", "DejaVu Sans"})  # → None (must not pick at random)
# ② take Debian's .ttc directly and check which names matplotlib really registers
font_manager.fontManager.addfont("NotoSansCJK-Regular.ttc")
```

The conclusion of ② is: **all 10 faces are registered**, including
`Noto Sans CJK SC` → Chinese renders correctly inside the image.

---

## F. Methodology

### F1. "It runs on my machine" ≠ "it runs inside the package"

Exclusion rules, dependency versions and path assumptions all change at packaging
time. **The only reliable verification is: unpack the package into an empty directory
and run the copy you unpacked.**

The project therefore has five test layers, each running against something different:

| Test | Runs against | Proves |
|---|---|---|
| `tests/smoke_test.py` | the **delivered dependencies** (`vendor/site-packages`) | read → clean → draw → export → the generated script runs standalone |
| `tests/ui_test.py` | the **delivered dependencies** + Streamlit AppTest | the UI works, all 5 chart types switch, the exported source shows up on the page |
| `tests/i18n_test.py` | the **delivered dependencies** | the bilingual layer is complete and consistent |
| `tests/gate_selftest.py` | the release gate itself | the gate really goes red on a deliberately broken package |
| `tests/e2e_test.py` | real processes | launcher, desktop shortcut, guide-page API, state markers |

### F2. The release gate must assert the **artefact**, not the code

The packaging gate asserts directly against the entries inside the zip:

- the entry script is in the top level (no nested directory)
- `numpy/pandas/matplotlib` **must contain .pyd files**
- `.cmd/.vbs` must be pure ASCII with CRLF
- no `.pyc` caches
- no `.exe` anywhere
- size < 1 GB

And it must additionally **unpack into an empty directory and actually import
everything** — inspecting the entry names cannot reveal "a directory that should have
been there is missing" (see A7).

### F3. The gate itself needs a **reverse self-test**

Testing only "the current code does not raise" proves there are no false positives; it
proves nothing about whether the gate can catch anything. So the gate must be fed a
set of deliberately broken files and confirmed to actually turn red.

`tests/gate_selftest.py` does exactly that: it copies the release archive, **deletes
`pandas/core/tools/` on purpose**, and runs the gate again to confirm it goes red.

### F4. Failures must leave a trace

If a start-up failure dumps the subprocess output into `DEVNULL`, nothing is left on
screen and nothing in the log explains why. The subprocess output must land in a log
file, and **the tail of that log must be copied into the main log on failure**.

---

### F5. Small samples never exercise the large-data path

**Symptom**: with a small dataset (a few dozen rows) everything worked. Switch to
real experimental data (a few thousand rows) and the whole rendering pipeline
crashed:

```
FileNotFoundError: '...\data.csv'
```

**Root cause**: the generated source had two data-loading branches —

- small data → embedded in the script
- large data → written next to the script as `data.csv`, which the script then read

The second branch works fine when the script runs **standalone**, but it cannot work
**inside the app**: the app renders from memory, and that `data.csv` simply does not
exist. Development always used a small sample, so the branch was never reached.

(An earlier version also wrote `os.path.abspath(__file__)` there, so inside the app
it first blew up with `NameError: name '__file__' is not defined`; only after fixing
that did the `FileNotFoundError` underneath become visible — **you only ever see one
layer at a time**.)

**Fix**: **always embed the data**. Large datasets are gzip-compressed and
base64-encoded before embedding — roughly a quarter to a tenth of the original CSV
size — and the script stays completely self-contained:

```python
blob = base64.b64encode(gzip.compress(csv.encode("utf-8"), 6)).decode("ascii")
# generated: import base64; import gzip; ...
# df = pd.read_csv(StringIO(gzip.decompress(base64.b64decode(DATA_CSV_B64)).decode('utf-8')))
```

**How to prove it**: the test suite builds a **large sample** (the base dataset
concatenated 30 times), runs the whole chain, and asserts that the generated source
**depends on no external file at all**:

```python
big = pd.concat([make_data()] * 30, ignore_index=True)   # > 1500 rows
fig, code = viz.render("line", big, sp, style)
assert "DATA_CSV_B64" in code and "gzip.decompress" in code
assert "read_csv('data.csv')" not in code
```

> **Lesson**: acceptance data has to **cover the branches**, not just the happy path.
> A branch that only runs on large datasets is, for testing purposes, an untested
> branch.

---

### F6. A UI input box needs a **verifiable** path to the artefact

**Symptom**: whatever you typed into the three sidebar boxes "Chart title / X-axis title
/ Y-axis title", the figure had no titles, and the UI **reported no error at all**.

**Root cause**: the three values were put into `theme.StyleConfig`, while the code that
actually draws (`viz.py`) reads `ChartSpec.title / x_label / y_label` — **one concept,
two sources of truth**. The values really were passed on; they were just passed to the
wrong place.

**Fix**: **one concept, one source**. UI input → `ChartSpec` → generated source →
figure, with exactly one path all the way; the style object only handles rcParams, never
titles.

**How to prove it**: assert the **artefact**, not the assignment statements:

```python
fig, code = viz.render("line", df, spec, style)
assert fig.axes[0].get_title() == "My chart title"
assert fig.axes[0].get_xlabel() == "My X axis"
assert "My chart title" in code          # the exported source has to carry it too
```

> **Lesson**: a silent failure is much harder to track down than an error.
> Everywhere a user can fill something in and is supposed to see it in the result,
> there has to be an assertion pinning it down.

---

### F7. Test fixtures must **mimic the real shape**

**Symptom**: to test "does it start when the user installed the official Python (with
the `py` launcher)?", a fake `py.cmd` was put on the PATH. The fake behaved nothing
like the real `py.exe`, and no matter how the test was written it was wrong.

**Root cause**: cmd.exe has its own nesting semantics for "batch file calling batch
file" — without `exit /b` the control flow does not come back, and with `exit /b` the
**caller is dragged along and finishes as well**. The real `py.exe` is a native
executable and simply does not have that layer.

**Fix**: the fixture has to **look like the thing under test**. Use `csc.exe` (the C#
compiler shipped with .NET Framework) to compile a real `py.exe` on the spot: it
swallows `-3` and forwards every other argument to the real python.

```python
subprocess.run([csc, "/nologo", f"/out:{fake_py}", str(src)], ...)
```

**How to prove it**: the fixture **records the arguments it received**, and the test
asserts directly on the argument vector:

```
py was called twice (probe + launch)
what was passed to py is launcher.py, not 'py -3'
--first-run arrived intact
-3 did not end up inside the script name
```

> **Lesson**: when the fixture and the real behaviour disagree, the test is testing the
> fixture, not the code under test. Instead of writing an "approximate" fake, find a way
> to build a **real** one.

---

### F8. A test must clean up **the subprocesses it started itself**

**Symptom**: after one e2e run the machine was left with a Streamlit zombie holding port
8501; the next e2e run printed "already running, detected" and actually connected to the
previous zombie — **none of the later health checks were ever exercised, yet everything
showed green**.

**Root cause**: the test only cleaned up the desktop shortcut; it never touched
`runner.proc`.

**Fix**: two things together — ① use a **dedicated port** (the tests use 8590 and
never take the user's 8501); ② in the `finally` block: `terminate()` → wait for
the exit → `kill()` if needed, and assert that the port has been released.

**How to prove it**:

```python
check("it really is the process we started (no leftover instance reused)", runner.proc is not None)
...
finally:
    runner.stop()
    check("the test port has been released", not launcher.port_alive(TEST_APP_PORT))
```

> **Lesson**: a test that can end up connecting to somebody else's process is more
> dangerous than no test at all — it gives you the **illusion** of a pass.

---

### F9. A local HTTP endpoint needs **least privilege** too

**Symptom**: the guide page runs on a `127.0.0.1` port, so **any** web page open in the
browser can in principle POST to that port (the browser allows the request; it just
cannot read the response).

**Risk**: `POST /api/install` triggers `pip install`, and `POST /api/shortcut` creates a
shortcut on the user's desktop — both are actions a foreign web page could perform on
the user's behalf.

**Fix**: three defences stacked on top of each other, and missing any one of them means
it is not fixed:

| Defence | What it blocks | How it is implemented |
|---|---|---|
| The `Host` must be localhost | DNS rebinding (pointing evil.com at 127.0.0.1) | validate the `Host` header |
| The `Origin` must be our own | cross-site requests | validate the `Origin` header |
| A one-time random token | when the first two defences are bypassed | `secrets.token_urlsafe()` at start-up, required by every write operation |

Plus one more: pass the token in a **custom header**. A cross-origin request that
carries a custom header triggers a CORS preflight (`OPTIONS`) first; the local server
does not support `OPTIONS`, so the preflight fails and the browser never sends the POST
at all.

**How to prove it**: assert that **what should be rejected really is rejected**, instead
of only testing the happy path:

```python
check("a write without a token is rejected", code == 403)
check("a write with a wrong token is rejected", code == 403)
check("a write with a cross-site Origin is rejected", code == 403)
check("a write with a local Origin and the right token is allowed", code == 200)
```

---

### F10. Verifying an image without Docker: reproduce it with **the same commands + the same dependencies** on the target interpreter

**Symptom**: the dev machine has no Docker / WSL, so the image cannot be built. But
whatever the Dockerfile says just sits there, and nobody knows whether it would even
run.

**Root cause**: most of what an image build does **does not need Linux**: installing the
dependencies (resolving the wheels), starting the service (identical arguments),
checking that it is alive (the same URL). The small part that really is Linux-only
(system fonts, Linux wheels) can be verified on its own.

**Fix**: write a "container-equivalent verification" that reproduces what happens
inside the image once, on Windows:

| What happens inside the image | How to verify it without Docker |
|---|---|
| `pip install -r requirements.txt` | `pip download --platform manylinux_2_28_x86_64 --python-version 311` as a **resolution dry run** |
| `CMD python -m streamlit run ...` | the **exact same** command line (arguments lined up item by item), started with the 3.11 interpreter |
| `HEALTHCHECK GET /_stcore/health` | really hit that URL and assert 200 |
| `COPY app guide launcher.py` | statically check that these paths all exist in the repo |
| `apt-get install fonts-noto-cjk` | verify the fonts separately (see E5) |

The crucial point: **the command arguments must not be written twice**. The test
script has to **parse the CMD out of the Dockerfile** and then compare it **item by
item** with the command that is really run, instead of copying the arguments over
again — copying them over means that changing one side breaks the match for good.

**How to prove it**: `tests/container_test.py` (47 checks). It also parses the CMD out
of the Dockerfile and compares it against the command that is really run with two
tables — "positional arguments" + "flags" — with the port excluded (the tests need a
dedicated port and must never take the user's own 8501).

---

## G. Consistency

### G1. The comment says "group mean", the code computes the whole-column mean

**Symptom**: the docstring of `clean_table()` says "numeric columns are filled with the
**group mean**", while the code says `out[col].fillna(out[col].mean())` — the
whole-column mean.

**Root cause**: the whole-column mean fills the missing values of the control group with
the mean of the experimental group, which flattens the difference between the two
groups. For a biological experiment that is an **error in the results**, not just a
wording problem.

**Fix**: either change the comment, or change the behaviour to match the comment. This
project chose the latter: once a group column has been detected, fill by the **group
mean**, and only fall back to the whole-column mean when there is no group column — and
**say in the cleaning report which column was used** (the user has to be able to see it
before trusting it).

```python
means = frame.groupby(group, dropna=True)[col].transform("mean")
filled = series.fillna(means).fillna(series.mean())   # fall back to the whole column when the group mean is unavailable
```

**How to prove it**: build data where group A has 10 / 20 / missing and group B has
100 / 200 / 300, and assert that the value filled in is **15 (the group A mean)**, not
the whole-column mean.

> **Lesson**: when a comment and an implementation disagree, **the comment is usually
> the original intent**. Rather than editing the comment to match the code, ask first:
> which of the two is right?

---

### G2. Excluding the "common usage" from the candidates blocks the feature entirely

**Symptom**: in the bar chart you want to draw the x-axis by `分组`, but that column is not in the
dropdown at all.

**Root cause**: during column detection the "group candidate" was removed from the "X
candidate" list — the reason was probably "the same column should not be both the group
and the X axis". But the two things do not conflict at all: a user may use the same
column as the group, or only as the X axis.

**Fix**: the `分组` column goes into the X candidates as usual, and the bar chart gets a sensible
default (bar chart: default X = the `分组` column; line chart: default X = the time column).

**How to prove it**: assert that the candidate list contains the `分组` column, and
then assert that the default index selects exactly that column.

---

### G3. The exported `data.csv` must match the data embedded in the source

**Symptom**: the downloaded `data.csv` had an extra anonymous index column without a
header, which is an empty column in Excel; and the generated script read a different
dataset (without the index column).

**Root cause**: the two places call `to_csv()` separately, one with `index=True` and one
with `index=False`.

**Fix**: unify them — the export and the embedding use the same columns and the same
`index` setting.

**How to prove it**: compare the header of the exported CSV directly with `df.columns` in
the source:

```python
assert list(ns["df"].columns) == header.split(",")
```

---

### G4. The type list of a filter widget must line up with the reading logic

**Symptom**: `read_upload()` carefully handles `.xlsx / .xlsm / .xltx`, but the upload
widget's `type=[...]` only lists `xlsx` — that branch can **never** be reached.

**Root cause**: the two places were written independently, and neither validates the
other.

**Fix**: let the widget accept every extension that is already supported.

**How to prove it**: assert that the widget list contains `xlsm` / `xltx`, and
**actually build an `.xlsm` and read it** (reading the source is not enough — look at
the behaviour).

---

### G5. "The package ships offline wheels" ≠ "this machine can install offline"

**Symptom**: a user on Python 3.10 opens the guide page and sees "the package
bundles an offline installer (no internet needed)"; but after clicking "install in one
click", the installer goes off to download over the network — on a lab machine with
no internet it just hangs there.

**Root cause**: two **different** facts were expressed by a single field:

| Field | What it says | Depends on this machine? |
|---|---|---|
| `offline_wheels` | whether the package **has** an offline wheel repository | no |
| `offline_supported` | whether **this machine's Python version** can install offline | yes |

"Can install offline" requires an **exactly matching** lock file — the wheel's cp tag
has to match the Python version (a cp313 wheel does not fit into 3.10). The offline
dependencies only cover 3.11–3.13, so on a 3.9 / 3.10 / 3.14 machine the **wheel is
there, the lock is not**: the page says "no internet needed" while the install goes
online.

**Fix**: report both facts, let the page speak in terms of "can it be installed", and
also explain the "why":

```python
"offline_wheels": wheels_available(),       # fact: does the package have them
"offline_supported": offline_supported(),   # fact: can this machine install them
"offline_versions": offline_versions(),     # fact: which versions are bundled
```

```javascript
if(offSup) offTxt = T('offline_ok');
else if(s.offline_wheels) offTxt = T('offline_ver_miss', {v: vs});  // wheels are there, but this version cannot use them
else offTxt = T('need_online');
```

**How to prove it**:

- assert that the two fields **can be told apart** (mock out `sys.version_info` to
  simulate 3.9 / 3.10 / 3.14, and assert that `offline_supported` is false while
  `offline_wheels` is still true);
- assert that the guide page decides "offline" with `offline_supported`, and **no
  longer** with `offline_wheels`;
- assert that the version range in the text **comes from the API**
  (`s.offline_versions`), not a hard-coded string in the page — otherwise, once the
  coverage of the lock files changes, the page starts lying.

> This is the same discipline as the earlier entries in group G: **if the same thing
> appears in several places, it must have exactly one source.**
> The source of truth for "which versions are bundled" is the `vendor/locks/`
> directory, not the few words on the page.

---

## H. Containers and images

### H1. Not pruning the build context → 720MB shipped to the daemon for nothing

**Symptom**: `docker build` sat at "transferring context" for several minutes, even
though the Dockerfile only ever `COPY`s 4 items.

**Root cause**: Docker hands the **whole build context** to the daemon, even the parts
the Dockerfile never mentions. In this project `vendor/` (offline dependencies, 237MB)
plus `dist/` (the release package, 345MB) ≈ 720MB all sit in there.

**Fix**: add a `.dockerignore` and keep out everything that is not needed. It **does
not affect what gets installed inside the image**, only how much is transferred.

```
vendor/
dist/
logs/
tests/
tools/
docs/
scripts/
assets/
打包.py
启动.cmd
启动静默.vbs
start.sh
```

**How to prove it**: the first line of the `docker build` output says
`transferring context: XXMB` — after the pruning it should be a number of tens of MB.

---

### H2. The Windows dependency lock must not be used inside the image

**Symptom**: the release package clearly contains `requirements-py3.11.txt`, yet the
Dockerfile still has to write a separate `requirements.txt`.

**Root cause**: those three locks were derived from the **Windows wheels**
(`cp3xx-win_amd64`), and the versions pinned in them do **not necessarily have a
matching wheel on manylinux**. Copying the lock file over = forcing pip to compile
from source (install a compiler → the image doubles in size → and it can still fail).

**Fix**: inside the container, let pip resolve the version ranges in `requirements.txt`
on its own.

**How to prove it**: run a **resolution dry run** against the same index the image
uses:

```powershell
pip download --only-binary=:all: --platform manylinux_2_28_x86_64 `
  --python-version 311 --implementation cp --abi cp311 `
  -r requirements.txt -d <temp dir>
```

Measured in this project: **all 44 packages came back as manylinux wheels**, not one of
them has to be compiled; they add up to about 187MB, and with the base image (~130MB)
and the CJK fonts (~89MB) the whole thing is around 400–500MB, **within 1GB**
(requirement four).

---

### H3. The image's CMD and HEALTHCHECK must line up **item by item** with "the one that was really run"

**Symptom**: the CMD in the Dockerfile says `--server.address 0.0.0.0` while the test
script says `--server.address 127.0.0.1` — each looks fine on its own, but "the one
that was verified" and "the one that gets shipped" are really two different commands.

**Root cause**: the two were written independently, with nothing validating each other
(the same root disease as G1 and G4).

**Fix**: the test script **parses the CMD out of the Dockerfile**, splits the command
that is really run into two tables — "positional arguments" + "flag values" — and
compares them **item by item**, with only the port excluded (the tests need a
dedicated port and must never take the user's own 8501).

**How to prove it**: the "Dockerfile static checks" section of
`tests/container_test.py` — 48 assertions in total.

---

### H4. Connecting directly to Docker Hub times out — the failure happens at the **base image pull** step

**Symptom**: `docker build` fails right at the start:

```
ERROR: failed to resolve source metadata for docker.io/library/python:3.11-slim:
failed to do request: Head "https://registry-1.docker.io/v2/library/python/manifests/3.11-slim":
dial tcp 162.125.80.6:443: connectex: A connection attempt failed ...
```

**Root cause**: Docker Hub is basically unreachable from inside China (DNS even
resolves it to Dropbox's IP address). Note that **this is not a mistake in the
Dockerfile** — the failure happens while pulling the **base image**, before a single
line of the Dockerfile has been executed. The very same Dockerfile works fine on a
machine that can reach the Hub.

**Fix**: two routes, pick one.

① **Engine level** (global, least effort) — add this to
`%USERPROFILE%\.docker\daemon.json`:

```json
{
  "registry-mirrors": ["https://docker.m.daocloud.io", "https://docker.1panel.live"]
}
```

When you edit it, **merge** the keys instead of overwriting the user's existing
configuration wholesale (this repo already has a `builder.gc` setting in there), and
**restart Docker Desktop** afterwards for it to take effect.

② **Build level** (affects this build only) — make the base image an overridable
build arg in the Dockerfile:

```dockerfile
ARG BASE_IMAGE=python:3.11-slim
FROM ${BASE_IMAGE}
```

```bash
docker build --build-arg BASE_IMAGE=docker.m.daocloud.io/library/python:3.11-slim -t expviz:1.0 .
```

`pip install` inside the container runs into the same problem, so the package index
used by the Dockerfile defaults to the Tsinghua mirror (see A6); `ARG PIP_INDEX_URL`
leaves a way to switch back to the official index.

**How to prove it**:

```powershell
# ① Which registry mirror is reachable: HEAD /v2/ — a **401 counts as reachable** (that is the normal auth challenge)
Invoke-WebRequest -Uri 'https://docker.m.daocloud.io/v2/' -Method Head
# ② Whether the engine picked the registry mirror up
docker info | Select-String 'Registry Mirrors'
# ③ First line of the build log: transferring context: xx MB (also verifies whether .dockerignore took effect)
```

---

### H5. The image size comes in two numbers — the gate judges by the "virtual size", and trimming needs care

**Symptom**: the image is built and `docker images` shows **1.12GB** — over the 1GB gate
limit; but another column of the same table (disk usage) is only **293MB**. So which one
counts?

**Root cause**: both numbers are right, they just **measure different things**:

| Measure | What it means | Measured in this project |
|---|---|---|
| Virtual size (Size column) | all layers **after extraction**, stacked up, including the base image | 1,117,892,906 bytes ≈ 1066 MiB |
| Disk usage (DISK USAGE column) | what really occupies the disk after compression | 240–293MB |

And the Size column is a **rounded string** ("1.12GB") — turning it into bytes to decide
the gate flips the result at the boundary (1.12 × 1GiB = 1146.9MB, 80MB off the real
value).

**Fix**: the gate always has to use the **exact byte count**:

```powershell
docker image inspect expviz:1.0 --format '{{.Size}}'
```

**Trimming** (how much it really saves in this project):

| What is cut | How much is saved | The cost |
|---|---|---|
| The `tests/` directories that ship with each package (pandas 39MB + pyarrow 7MB + matplotlib 6MB + others) | ≈ 56MB | none |
| The **bold** CJK ttc files (NotoSans/NotoSerif CJK Bold) | 47MB | almost none — matplotlib titles default to the regular weight (`axes.titleweight=normal`) |
| `matplotlib/mpl-data/sample_data` | 1MB | none |
| `__pycache__` (the bytecode cache, .pyc) | ≈ 284MB | **do not delete it** — every cold start would have to recompile, and Streamlit starts up noticeably slower |

```dockerfile
RUN pip install --no-cache-dir -r /app/requirements.txt \
    && rm -rf /root/.cache \
    && find /usr/local/lib/python3.11/site-packages -maxdepth 2 -type d \
         \( -name tests -o -name test \) -prune -exec rm -rf {} + \
    && rm -rf /usr/local/lib/python3.11/site-packages/matplotlib/mpl-data/sample_data
```

```dockerfile
RUN apt-get update && apt-get install -y --no-install-recommends fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/* \
    && rm -f /usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc \
              /usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc
```

**How to prove it**: trimming touches the **dependency directories**, so it only proves
that nothing was broken if you **actually run the app inside the image** — checking that
the port answers is not enough (the service starting ≠ the app's code running):

```bash
docker run --rm -v "<probe.py>:/probe.py:ro" expviz:1.0 python /probe.py
```

The probe has to assert two things: the font resolves to `Noto Sans CJK SC`, and the
rendered PNG has a normal byte count. (`scripts\tools\container_probe.py` is that probe.)

Measured in this project: 1066 MiB → **917.9 MiB** (disk usage 240MB), within the limit.

---

## I. Startup and experience

### I1. "Double-click does nothing" is three problems stacked — none of them fatal on its own

**Symptom**: the user reported that double-clicking the desktop shortcut "does not open".

What actually happened, measured: the shortcut **was** created correctly, its target **was**
correct, and the launcher **did** bring the app up — but it took **54 seconds** from the
double-click to the app appearing in the browser, and during those 54 seconds **nothing at
all was shown on screen**.

**Root cause**: three things stacked. Any one of them alone would not make it feel broken:

| Layer | Measured | Why it hurts |
|---|---|---|
| ① Dead wait while probing ports | **18.1 s** | see below: a closed port is **not refused**, every probe waits out its timeout |
| ② Silent mode has no UI at all | always | the shortcut runs under `pythonw.exe` — there is **no console** |
| ③ First launch compiles the deps | ~10 s | the delivery package carried no `.pyc` |

---

**① A closed port is not refused — that is the Windows firewall**

`already_running()` used to send an HTTP probe to 12 ports one by one. A closed port
had to **wait out the full 1.5 s timeout**:

```
port_alive(8501) = False  用时 1.56s
port_alive(8502) = False  用时 1.51s
...
already_running() 总耗时: 18.1s -> None
```

The cause is not slow Python: the local firewall **drops** the SYN to a closed port
instead of refusing it — so even a raw `connect` waits out its timeout
(measured 0.25 s timeout × 12 ports = 3.1 s).

**Fix: filter instantly with `bind`, then probe with HTTP.**
`bind` on a port nobody listens on is **instant** (measured 12 ports in **0.002 s**):

```python
def port_busy(port: int) -> bool:
    """Is the port taken?"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return False
        except OSError:
            return True
```

> ⚠️ Do **not** set `SO_REUSEADDR` here: on Windows `SO_REUSEADDR` allows hijacking a
> port that is being listened on, which turns "taken" into "free". Measured with
> `SO_REUSEADDR` the bind fails with `errno=13` (EACCES); without it, with
> `10048` (ADDRINUSE).

After the change: **18.1 s → 0.004 s**.

---

**② No console means no feedback**

The desktop shortcut targets `pythonw.exe` (so that no black console window appears),
which means everything the launcher prints goes into a black hole. The code only had a
comment — "when silent mode fails the user must see it: show the guide page" — but on
**success** it was just as silent.

**Fix: silent mode opens a browser page too.**
New `guide/boot.html`: a "Starting…" page that polls `/api/boot-state` and
**jumps to the app** as soon as it is ready. The strings are injected by the launcher
from `app/i18n.py` (one single source for UI copy, nothing hard-coded in the HTML).

> Trap: `boot.html` initially forgot `.hide{display:none}`, so an **empty red bar**
> (the error box) and a dead "open the app manually" button were visible during startup.
> `guide/index.html` has that rule, but `boot.html` carries its own CSS — the two pages
> each have their own stylesheet, and missing one line gives it away.

---

**③ The delivery package shipped no bytecode → the first launch compiles it**

`.packageignore` used to say "only exclude the bytecode cache … it will be regenerated
at run time". **That reasoning is wrong.** The user's first launch has to compile
pandas / numpy / matplotlib / pyarrow from source (measured: more than ten seconds),
with no feedback at all.

The same lesson had in fact **already been learned once**: when slimming the Docker
image, `__pycache__` was **deliberately kept** (284MB, with the comment "deleting it
slows down cold starts") — yet the zip delivery package kept excluding it.
**The same rule was only half applied.**

**But** just putting the `.pyc` into the zip is not enough —

**zip timestamps only have 2-second resolution, so an odd-second mtime makes the
bytecode worthless.** A `.pyc` header records the source mtime (in seconds) and the
size; Python compares them against the real source file. zip stores DOS time (even
seconds), so the extracted source can be one second off:

```
pyc 记录 mtime : 1797962589
解压后源 mtime : 1797962588
是否命中缓存   : False        ← bytecode invalidated, recompiled
```

**Fix**: normalise the source mtimes to **even seconds** before compiling;
then the gate samples 200 `.pyc` files and asserts that the mtime/size they record
matches the `.py` in the same zip.

```python
# 打包.py
for py in site.rglob("*.py"):
    m = int(py.stat().st_mtime)
    if m % 2:
        os.utime(py, (m - 1, m - 1))     # normalise to an even second
compileall.compile_dir(str(site), workers=os.cpu_count() or 1,
                        ddir="vendor/site-packages")
```

`ddir="vendor/site-packages"` keeps the build machine's absolute path out of the
`.pyc` (otherwise the user's tracebacks would show `F:\expviz\...`).

The matching `.packageignore` change is a **negation rule**, and it has to come
*after* the exclusion rules, because the rules are "last match wins":

```
*.pyc
*.pyo
!vendor/site-packages/**/__pycache__
*/tests/__pycache__/     # the negation overrides the earlier */tests/, so re-exclude
```

---

**How to prove it**: **actually double-click it** — reading the code proves nothing.

```powershell
# Before and after the double-click, read the log: the gap between
# "silent start" and "application started" is exactly what the user waits for.
Start-Process "$env:USERPROFILE\Desktop\实验数据可视化工具.lnk"
Get-Content logs\launcher.log -Tail 6
```

Measured in this project: **54 s → 12 s** (5 s of which is the dependency check itself),
and during those 12 seconds the browser keeps showing "Starting, please wait……"
and then jumps to the app on its own.

**How to remember it**: when a user says "it does not open",
ask "**what is on the screen**" first, then "**how far did the log get**".
"no reaction" and "it did not start" are two different things — here both were
"no reaction", while the app had actually started perfectly well.

---

## J. Release and distribution

### J1. A Chinese asset name gets eaten by the server

**Symptom**: uploading the 345 MB delivery archive with
`name=实验数据可视化工具-v1.0.zip`, the asset GitHub ended up storing was
**`-v1.0.zip`** — the Chinese part was **dropped entirely**, only the ASCII suffix survived.

**Root cause**: **not an encoding problem**. The script side was verified:
`[uri]::EscapeDataString()` produces standard UTF-8 percent-encoding
(`%E5%AE%9E%E9%AA%8C...`) and `HttpWebRequest.RequestUri.AbsoluteUri` keeps it verbatim.
So **what went out was correct** — the **server** rewrote the non-ASCII asset name.

**Fix**: **probe with 8 bytes before uploading the big file**.

Before the real upload, send the same 8-byte file under the target name + `.probe`
through the very same channel, then compare **the name the server stored**:

- matches → keep the Chinese name;
- does not match → fall back to an ASCII name (here: `expviz-v1.0.zip`).

The probe is deleted right after (`Clear-StaleAssets` removes `*.probe`).

**The cost**: the probe only changed the **asset name**, not **the file name written in the
release body** — so the body said `实验数据可视化工具-v1.0.zip` while the asset was called
`expviz-v1.0.zip`. **The asset name and the file name in the body are two sources; a probe
fallback moves only one of them, so they drift.** Change both (the body lives in
`scripts/tools/release-notes-v1.0.md`).

**How to prove it**: do not look at the page for an attachment — look at the API:

```powershell
$r = Invoke-RestMethod -Headers @{ 'User-Agent' = 'expviz' } `
     -Uri 'https://api.github.com/repos/<owner>/<repo>/releases/assets/<id>'
$r.state   # must be 'uploaded'
$r.size    # must equal the local file size in bytes
$r.digest  # 'sha256:...' must equal the local SHA256 — byte-for-byte complete
```

GitHub now returns a `digest` field (sha256) directly on the asset object, which is
**much stronger than "there is an attachment on the page"**. Measured in this project:
remote `sha256:d4f0859d...438b` == local `sha256:d4f0859d...438b`.

---

### J2. A single long connection for 345 MB gets cut — the upload must be restartable

**Symptom**: streaming POST with `HttpWebRequest`, at roughly **250 MB**:

```
Unable to write data to the transport connection: An existing connection was forcibly closed by the remote host
```

**Root cause**: long single-connection transfers get reset by intermediate devices on some
networks. **The exact trigger is not pinned down** (time threshold or size threshold — not
verified here), so the fix has to hold for **both** cases.

> GitHub release assets **do not support resuming** — once it breaks, the whole file goes again.

**Fix** (in `scripts/tools/publish-release.ps1`):

| Move | Why |
|---|---|
| Stream with `FileStream` | never hits disk, never in a command line, never through a pipe |
| `AllowWriteStreamBuffering = $false` | real streaming, do not buffer 345 MB in memory |
| `ServicePointManager.Expect100Continue = $false` | skip the 100-continue handshake |
| `ReadWriteTimeout = 180000` | 3 minutes of socket silence = the line is dead, **retry at once** (it was 1 hour = waiting forever) |
| **delete the half-finished asset** before retrying | a truncated asset has `state = starter`; keeping it collides on name and leaves garbage |
| print the rate and the ETA every 25 MB | a slow rate means do not sit and wait |

**How to prove it**: compare the API `digest` with the local `SHA256` after the upload
(see the end of J1). **"I can see an attachment on the page" does not count** — a truncated
asset is visible on the page too.

---

### J3. On a Chinese network the GitHub asset domains are DNS-poisoned — "uploaded" ≠ "the user can download it"

**Symptom**: while checking the download path on this machine:

```
release-assets.githubusercontent.com -> 127.0.0.1     ← points at the local machine
raw.githubusercontent.com            -> 0.0.0.0      ← points at "nowhere"
github.com -> 20.247.166.64  connection to 443 times out
api.github.com                      → works
```

**Root cause**: DNS poisoning / sinkholing. **Nothing to do with the package or the account** —
`api.github.com` works, so the API channel is fine, but **the domain that serves the
downloads** points into a black hole.

**Fix**: separate the two things:

- the **authoritative copy** stays on the Release (reachable internationally, `digest`-verifiable);
- users in China need **a separate reachable path** (network disk / mirror / accelerator),
  and the release body should point at it.

**Do not slip third-party accelerator URLs into the README on your own** — that is a trust
decision and the user has to make it.

**How to prove it**: verify the two things separately:

1. **the file is intact on GitHub** → read the API through a channel that does **not** use
   this machine's network (here: a server-side reader) and look at `state` / `size` / `digest`;
2. **can this machine download it** → `Resolve-DnsName` for the resolution plus
   `curl -sIL` to see how far the chain gets.

Keeping them apart is what stops "the network is down" from being mistaken for
"the package is broken".

---

### J4. The build picked up the system Pillow → the same source produced a different sha256

**Symptom**: the tracked `assets/app.ico` changed bytes on every packaging run,
so "no source change, but the sha256 of the zip is different" happened.

**Root cause**: the icon is generated on the fly by `make_icon()` in `打包.py` with Pillow —
and this machine has **two Pillows**:

| Location | Version | Bytes for the same icon |
|---|---|---|
| `vendor/site-packages` (the shipped dependencies) | Pillow **13.0.0** | 6081 |
| system Anaconda | Pillow **11.1.0** | 6121 |

An ICO embeds PNG data, and the PNG encoding details change with the Pillow version —
40 bytes apart, so the zip's sha256 changes with it. **Not a single line of code changed,
but the artefact did.**

**Fix**: **point the build at the shipped dependencies explicitly**:

```powershell
$env:PYTHONPATH = 'F:\expviz\vendor\site-packages'
python 打包.py --zip
```

Leave that line out and the script **silently** uses the Pillow installed system-wide —
no error, just a different artefact.

**How to prove it**:

```powershell
python -c "import PIL; print(PIL.__version__, PIL.__file__)"
# must be 13.0.0, and the path must be under vendor\site-packages
```

**Worth noting too**: `assets/app.ico` is a **build artefact** (nothing in the README
references it) yet it is tracked by git — so every build leaves a binary diff in the history.

**How to remember it**: **to make a build reproducible, first confirm *which* copy of the
dependencies it used.** Any step that "generates a resource on the fly" writes the build
environment into the artefact.

---

*This document only records problems that actually happened, not speculation.*
