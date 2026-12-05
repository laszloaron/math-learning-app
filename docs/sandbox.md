# Sandbox design (DRAFT)

> **Status: DRAFT** (2026-12-05). Details [architecture.md](architecture.md) §4 (decided: one container for all generated code, no shared volume, no internet) into a build plan. Manim specifics follow **Manim CE 0.22.x** (image `manimcommunity/manim:v0.22.1`) and the project's Manim skill (`.claude/skills/manim/`). The scene workflow and the `lesson` contract come from [video-pipeline.md](video-pipeline.md); `solution_code` comes from [test-pipeline.md](test-pipeline.md) §8.2. §12 lists what this doc changed in the other docs.

## 1. Purpose and scope

The sandbox runs **all code an LLM wrote**, so that nothing an LLM wrote ever runs in the backend:

| Caller (backend) | Endpoint | Code that runs |
|---|---|---|
| Test generation, step 3 (numerical check) | `POST /python/run` | `solution_code` (NumPy / SymPy), returns `ANSWER` |
| Video, step 2 (formula check) | `POST /manim/render-latex` | our code; the formulas are LLM text |
| Video, steps 4–5 (draft and final render) | `POST /manim/render-scene` | the generated `GeneratedScene` + the `lesson` library |
| Video, step 6 (assembly) | `POST /video/assemble` | ffmpeg on files the sandbox made earlier |
| V3/V4 prompts | `GET /lesson/api` | none; returns the `lesson` API doc |
| Backend health | `GET /health` | none |

It owns the `lesson` helper library (§7), because that is where scenes run. It holds **no state**: no database, no volume, no secret, no learner data between requests (architecture.md D8).

**Not here:** orchestration, retries, prompts, error-report wording for the LLM (the backend's video pipeline), and the KaTeX check of explanations (it runs in the backend, backend.md §10).

## 2. Decisions

| # | Decision | Reason |
|---|---|---|
| X1 | **The security boundary is the container, not code checks.** No network, no secrets, read-only root filesystem, non-root user, resource limits (§8). The AST checks (§4) exist for fast, clear error messages, not for security. | Python can't be sandboxed reliably from inside Python: `().__class__.__subclasses__()` and friends get around any import blocklist, and Manim itself needs `os` and `subprocess` (it runs LaTeX). So the code is assumed able to do anything the process can, and the process can do nothing worth doing. |
| X2 | **Every run is a child process** in its own temp directory and process group, with a wall-clock timeout, `rlimit`s, and capped stdout/stderr. On timeout or when the backend disconnects, the whole group is killed. | A runaway scene (endless updater, huge object) must not take the service down. The backend cancels a job by dropping the HTTP request (architecture.md §5); the sandbox must notice and stop the render, which FastAPI does not do by itself (it watches `request.is_disconnected()`). |
| X3 | **A failing piece of generated code is a normal result, not an HTTP error.** `200` with `{"ok": false, "error": {...}}`; HTTP errors (`4xx`/`5xx`) only mean the sandbox itself couldn't do the job (bad request, busy, internal error). | The backend's fix loop needs the failure as data (kind, step, line), and must not confuse "the LLM's code is wrong" with "the sandbox is down", which is retried differently. |
| X4 | **Render with the Manim CLI, configured by flags** (`python -m manim render -ql/-qm --format mp4 --media_dir …`), never by changing `config` inside the scene. | The skill: configure resolution, renderer and output *before* the scene is constructed; changing config after `super().__init__()` is too late. Flags also keep the generated file free of configuration. |
| X5 | **Step-end frames are cut from the finished video afterwards** (decoded presentation timestamps, as the skill's `video_inspection.py` does), not grabbed from the renderer during the render. | 0.22 put a render `Manager` between the scene and the renderer; the skill warns against reaching into renderer internals. Cutting from the encoded file is version-proof, and it also checks the artifact the learner actually gets. |
| X6 | **No shared LaTeX cache.** Each run compiles formulas in its own temp directory. | A shared writable cache lets generated code for one learner overwrite a cached formula SVG, which then shows up, silently wrong, in another learner's video. A formula compiles in about 0.3–1 s, so a scene with five formulas costs a few seconds; the draft render dominates anyway. This replaces the `manim_cache` volume in architecture.md §2 (§12). |
| X7 | **Files travel as base64 inside JSON responses; assembly uploads its inputs as multipart.** | One typed Pydantic schema per endpoint on both sides, no multipart response parsing in the backend. Sizes are small: a draft scene < 1 MB, a final 720p scene 1–4 MB, frames ~100 KB each. Assembly is the only large upload (all final scenes); multipart avoids the 33 % base64 overhead there. Hard size caps in §6. |
| X8 | **Low, separate concurrency limits per kind**: renders 1 (2 on a 4-vCPU VPS), Python runs 4, LaTeX checks 2. Requests wait in a queue for a slot. | Rendering is CPU-bound and would starve everything else; a Python run is short and should not wait behind a two-minute render. |

## 3. API

All bodies are JSON unless noted. The backend reaches the sandbox only over `sandbox_net`; there is no authentication beyond that network (nothing else is on it).

### `POST /python/run`

```json
// request
{ "code": "import numpy as np\nANSWER = float(np.linalg.det([[2,1],[1,3]]))", "timeout_s": 10 }
// response
{ "ok": true, "value": 5.0, "duration_ms": 412 }
{ "ok": false, "error": { "kind": "runtime", "message": "ZeroDivisionError: division by zero", "line": 3 } }
```

`error.kind`: `syntax` | `import` (not in the allowlist) | `runtime` | `no_answer` (no `ANSWER` variable) | `not_scalar` | `not_finite` | `timeout` | `memory`.

### `POST /manim/render-latex`

Checks a whole storyboard's formulas in one call (video step 2).

```json
// request
{ "formulas": ["\\mathbf{a}\\cdot\\mathbf{b}", "\\sum_i a_i b_i"] }
// response
{ "results": [ { "ok": true }, { "ok": false, "error": "Undefined control sequence \\sumx (line 1)" } ] }
```

### `POST /manim/render-scene`

```json
// request
{
  "code": "from manim import *\nfrom lesson import *\n...",
  "storyboard": { "scene_index": 2, "start_state": [...], "steps": [...] },   // the backend's computed data
  "quality": "draft",          // draft = -ql 480p15, final = -qm 720p30
  "seed": 1234
}
// response, success
{
  "ok": true,
  "video_b64": "...", "srt": "1\n00:00:00,000 --> 00:00:03,500\n...",
  "duration_s": 18.0, "width": 854, "height": 480,
  "step_end_times": [3.5, 7.0, 12.0, 18.0],
  "frames": [ { "step": 0, "png_b64": "..." }, ... ],     // final quality only (V5)
  "render_ms": 41250
}
// response, failure (X3): the backend turns it into the V4 <error_report>
{
  "ok": false,
  "error": { "kind": "layout", "step": 3, "ids": ["v_label", "formula_1"],
             "message": "\"v_label\" (text) overlaps \"formula_1\" (formula)",
             "line": null, "traceback": null }
}
```

`error.kind` is exactly the V4 vocabulary: `syntax` | `import` | `runtime` | `state` | `timing` | `layout` | `timeout` (+ `memory`, reported to V4 as `timeout`-like "too heavy"). For `runtime`, `line` is the line in the generated file and `traceback` is trimmed to frames in that file plus the innermost Manim frame (§6).

### `POST /video/assemble` (multipart)

Parts: `scene_0.mp4` … `scene_N.mp4`, `scene_0.srt` … (form field `manifest` gives the order). Response: `{ "ok": true, "video_b64": "...", "srt": "...", "duration_s": 121.4 }`.

### `GET /lesson/api`

`{ "lesson_version": "0.3.0+<sha8>", "manim_version": "0.22.1", "api_doc": "<text for {{helper_api}}>" }`. Generated from the library's docstrings at startup (§7.5). The backend includes `lesson_version` in the video's `prompt_version`, so a library change is traceable like a prompt change.

### `GET /health`

`{ "status": "ok", "manim_version": "0.22.1", "queues": { "render": {"running": 1, "waiting": 0}, "python": {...}, "latex": {...} } }`. Used by the backend's `GET /api/health` and the compose healthcheck.

**HTTP errors:** `400` invalid request (e.g. storyboard fails validation), `413` too large, `503` queue wait exceeded (`Retry-After`), `500` sandbox bug. The backend's `SandboxClient` retries `503` and `5xx`, never `200 ok:false`.

## 4. Running Python code (`/python/run`)

1. **Static check** (AST, before starting a process; X1):
   - parses (`syntax`), at most 200 lines;
   - imports only `math`, `fractions`, `numpy`, `sympy` (`import`);
   - no names `open`, `exec`, `eval`, `compile`, `__import__`, `input`, `breakpoint`, and no attribute starting with `__` (gives a clear message for the obvious cases).
2. **Run** `python -I runner_python.py` in a fresh temp dir. `-I` (isolated mode) ignores `PYTHON*` variables and the user site directory. The runner reads the code from stdin, `exec`s it in a fresh namespace, then reads `ANSWER`.
3. **The result comes back on a separate pipe** (fd 3), not stdout: the code can print anything, and printing a fake result line must not be possible.
4. **Coerce the value:** `int`, `float`, NumPy scalar, 0-d / single-element array, SymPy number (`float(sympy.N(x))`) → `float`. Anything else → `not_scalar`; `nan`/`inf` → `not_finite`. Comparing it to `stated_answer` is the backend's job (test-pipeline.md §4).
5. **Limits:** 10 s wall, 8 s CPU (`RLIMIT_CPU`), 512 MB address space (`RLIMIT_AS`), 64 processes, 10 MB file size, 64 KB captured output.

SymPy's import takes ~0.5–1 s. That is acceptable for 1–5 runs per test; if it isn't, a pre-forked worker that has already imported NumPy/SymPy is the optimisation (not v1).

## 5. LaTeX check (`/manim/render-latex`)

- One child process builds `MathTex(f)` for each formula in its own temp `tex_dir` (X6). Constructing a `MathTex` already runs LaTeX and `dvisvgm`; no video is rendered. The skill: `Tex`/`MathTex` need a working TeX toolchain including `dvisvgm` — the `manimcommunity/manim` image ships one; the build checks it with `python -m manim checkhealth` (§9).
- Per formula: `ok`, or the first `! …` error line of the LaTeX log with its line number.
- **LaTeX is code too.** The formulas come from the LLM. TeX's file access is restricted through kpathsea settings in the environment: `shell_escape=f` (no `\write18`), `openin_any=p` and `openout_any=p` ("paranoid": no reading or writing outside the working directory, so `\input{/etc/passwd}` fails). The same settings apply in scene renders, where `MathTex` compiles too.
- Limits: 30 s for the whole batch, 50 formulas, 500 characters each.

## 6. Rendering a scene (`/manim/render-scene`)

### 6.1 Steps

1. **Validate** the request: the storyboard against its Pydantic model (a copy of the backend's, architecture.md §8: no shared code); code ≤ 600 lines.
2. **Static check** (AST): exactly one class `GeneratedScene(LessonScene)` with `construct`; imports only `from manim import *`, `from lesson import *`, `import numpy as np`; the `with self.step(k)` blocks use k = 0…n−1 in order. The backend runs the same checks before calling (video-pipeline.md step 3); repeating them here costs nothing and keeps the sandbox safe from a buggy caller.
3. **Write** `scene.py` and `storyboard.json` into a fresh temp dir (`/tmp/run-<uuid>/`, mode 700).
4. **Render** in a child process:
   ```text
   python -I -m manim render <-ql | -qm> --format mp4 --renderer cairo
          --media_dir /tmp/run-<uuid>/media --seed <seed>
          --progress_bar none --disable_caching
          scene.py GeneratedScene
   env: LESSON_STORYBOARD=/tmp/run-<uuid>/storyboard.json
        LESSON_REPORT=/tmp/run-<uuid>/report.json
        HOME=/tmp/run-<uuid>  TEXMFVAR=/tmp/run-<uuid>/texmf  + the TeX settings of §5
   ```
   - `-I` ignores `PYTHONPATH`; `lesson` is importable through a `.pth` file in site-packages instead (§8). A test renders a scene that imports `lesson` under `-I`.
   - `-ql` (480p15) for drafts, `-qm` (720p30) for the final render (skill presets; video-pipeline.md steps 4–5).
   - `--renderer cairo`: the skill's portable default; OpenGL needs a display the container doesn't have.
   - `--seed`: renders are reproducible, so a re-render after a fix differs only by the fix.
   - `--disable_caching`: the run directory is thrown away anyway; Manim's partial-movie cache only costs disk here.
   - Timeouts: draft 120 s, final 300 s; `RLIMIT_CPU` slightly above; 2 GB address space; 256 processes (LaTeX and the encoder start children).
5. **Read the outcome** (§6.2).
6. **Verify the artifact** (the skill: a successful command doesn't verify an animation; check that the file exists, decodes, and has the intended dimensions and duration), using PyAV:
   - exactly one MP4 under `media/videos/**/GeneratedScene.mp4`;
   - decodes completely; size 854×480 (draft) or 1280×720 (final);
   - duration = the storyboard's step durations summed, ± 0.5 s.
   A failure here is `runtime` with message "rendered video is invalid: …".
7. **Final quality only:** cut the step-end frames at `step_end_times` from the decoded video (X5): the frame *displayed* at each time, by presentation timestamp, not one estimated from the average fps (the skill's inspection method). Read the `.srt` that Manim wrote from the subcaptions (§7.3).
8. **Respond**, then delete the run directory (in a `finally`, also on cancel).

### 6.2 Turning a failure into an error report

| Source | `kind` | How it is detected |
|---|---|---|
| A `lesson` check fails (state, timing, layout, step order) | as raised | the library writes `report.json` (kind, step, ids, message) before raising `LessonCheckError` |
| Python exception in the scene | `runtime` | non-zero exit, no report file: parse the traceback from stderr |
| `NameError`/`AttributeError` on a Manim name | `runtime` | same; the message names the missing name, which is what V4 needs (e.g. `GrowVector`) |
| Timeout / CPU limit | `timeout` | killed by the runner |
| Out of memory | `memory` | `MemoryError` or killed by `RLIMIT_AS` |

**Traceback trimming:** keep frames whose file is `scene.py` (with the source line), plus the innermost frame, so V4 sees *where in its code* and *what Manim complained about*, not 40 frames of Manim internals. Cap at 2 000 characters.

## 7. The `lesson` helper library

The library is the biggest lever for render reliability (video-pipeline.md "Infrastructure"). It runs inside the scene process and implements the contract in video-pipeline.md ("Helper library contract").

### 7.1 Layout

```
sandbox/lesson/
├── __init__.py        # the public API: LessonScene, place, COLORS, SIZES, components (star-import target)
├── scene.py           # LessonScene: reg/get/unreg/replace, step(k), play/wait accounting
├── storyboard.py      # load LESSON_STORYBOARD; Pydantic models; expected ids per step
├── layout.py          # zones in scene units, place(), safe area, bounding-box helpers
├── checks.py          # state, layout and timing checks → LessonCheckError(kind, step, ids, message)
├── subtitles.py       # subtitle band: line breaking, drawing, subcaptions
├── theme.py           # COLORS, SIZES, font, background
├── components/        # TitleCard, VectorOnAxes, MatrixTransform, FormulaReveal, HighlightTerm, ...
└── api_doc.py         # builds the /lesson/api text from the public docstrings
```

### 7.2 Frame, zones and theme

- 16:9 frame in **scene units**: `config.frame_width ≈ 14.22`, `frame_height = 8` (the skill: frame dimensions are scene units, separate from output pixels, so layout is the same at 480p and 720p).
- Zones (scene units, y from top to bottom): `title` 0.9 high at the top; `main` the centre; `left` / `right` its halves; `bottom` 0.7 high above the subtitle band; **subtitle band** 1.0 high at the bottom, only for the library. A 0.4 margin on every side is the safe area.
- `place(mob, zone, align)` scales the object *down* (never up) to fit the zone with a margin, then positions it. The skill: if content doesn't fit at a readable size, split it rather than shrinking everything. So `place` raises a `layout` error if fitting needs a scale below 0.5, instead of producing unreadable text.
- `COLORS` (blue, orange, green, red, purple, yellow, grey, white) are picked for contrast on the dark background; `SIZES` small/medium/large = 28/36/48 pt. One font, installed in the image and checked for glyph coverage (the skill: `Text` uses Pango and the installed fonts; check that every glyph exists). `Text` needs no TeX; `MathTex` is used only for formulas.

### 7.3 `LessonScene`

```python
class LessonScene(Scene):
    def reg(self, id, mob) -> Mobject          # register a storyboard id
    def get(self, id) -> Mobject
    def unreg(self, id) -> Mobject             # unregister; caller animates it out
    def replace(self, id, new, anim=ReplacementTransform, **kw) -> Animation
        # returns anim(old, new) and re-registers id → new
    def step(self, k) -> ContextManager
```

**Object identity (`replace`).** The skill: `Transform(a, b)` keeps `a` as the live object; `ReplacementTransform(a, b)` removes `a` and makes `b` live. If the LLM writes `ReplacementTransform(get("v"), new_v)` without re-registering, the registry still points at the removed object. So:
- `replace()` does the swap and the re-registration in one call; the V3 guide tells the model to use it for replacements;
- the state check (below) also verifies that each registered mobject is actually on screen (in the scene's mobject family). A stale registration becomes a clear `state` error ("'v' is registered but not on screen; use self.replace for ReplacementTransform") instead of a wrong video.

**Time accounting.** `LessonScene` overrides `play()` and `wait()` (public APIs) to add each call's run time to a per-step counter. It does not read renderer internals (X5).

**What `with self.step(k):` does:**

| When | Action | Error kind |
|---|---|---|
| enter | k is the next expected step | `state` ("steps out of order") |
| exit | animations took ≤ duration + 0.25 s | `timing` ("step 4 animations take 6.5 s; the step lasts 4.0 s") |
| exit | registered ids = the storyboard's computed state after step k; every registered mobject is on screen | `state` |
| exit | every registered object is inside the safe area and outside the subtitle band (bounding boxes incl. stroke) | `layout` (names id, side, coordinate and limit) |
| exit | no two text/formula objects' bounding boxes overlap (a small tolerance) | `layout` (names both ids) |
| exit | the narration of step k is shown in the subtitle band and added with `self.add_subcaption(text, duration=…)`; then `wait()` pads the step to its exact duration | — |
| exit | the step-end time is recorded in `report.json` → `step_end_times` | — |

The first failed check writes `report.json` and raises `LessonCheckError` (video-pipeline.md: the first failing step stops the render).

**Subtitles.** The skill: `Text(…, width=…)` scales a line, it does not wrap it. `subtitles.py` therefore breaks the narration into at most 2 lines at word boundaries, measured with the real font, and shortens nothing (the storyboard's 2.5 words/s limit keeps it short). Subtitles fade in and out within the band; they are burned into the video (US-19, US-23). Manim writes the subcaptions as an `.srt` next to the video, which is the free by-product video-pipeline.md step 5 mentions.

**Checked at step ends only.** Overlaps *during* motion (e.g. a moving label crossing a formula halfway) are not caught; the skill recommends inspecting transition midpoints. The V5 review also sees only step-end frames. Accepted for v1; a sampled midpoint check is a later improvement if the evaluation set shows such defects.

### 7.4 Components

Each component is a function or `VGroup` subclass with a docstring that becomes part of `{{helper_api}}`. The first set comes from the six spec topics (video-pipeline.md "Open questions"): `TitleCard`, `VectorOnAxes` (axes + labelled vectors from coordinates), `MatrixTransform` (grid + `ApplyMatrix`), `FormulaReveal` (split `MathTex`, reveal parts), `HighlightTerm` (`Indicate`/`SurroundingRectangle` on a formula part), `BarChart`-like `ProbabilityBars` (softmax, KL), `NumberLineValue`. Rules for all components:
- layout through `place()`, colours from `COLORS`, sizes from `SIZES`;
- `Text` labels where TeX isn't needed (the skill: default axis numbers use TeX; pass `Text` labels explicitly);
- no randomness, no files, no updaters left running after the step.

### 7.5 API doc and versioning

`api_doc.py` collects the signatures and docstrings of everything in `lesson.__all__` into the `{{helper_api}}` text. `lesson_version` = the package version + a hash of that text, so any change to the documented API changes the video's `prompt_version` (§3).

## 8. Container and isolation

```dockerfile
FROM manimcommunity/manim:v0.22.1
USER root
# ffmpeg: needed for /video/assemble (concat). Since 0.19 Manim encodes through PyAV and
# doesn't need it, so the image may not ship it; install only if missing.
RUN command -v ffmpeg || (apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*)
RUN apt-get update && apt-get install -y --no-install-recommends fonts-inter && rm -rf /var/lib/apt/lists/*
COPY requirements.lock /tmp/        # fastapi, uvicorn, sympy, pydantic, python-multipart (hashes, uv export)
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements.lock
COPY src/ /app/src/
COPY lesson/ /opt/lessonlib/lesson/
# Renders run with `python -I`, which ignores PYTHONPATH. A .pth file in site-packages is still
# read in isolated mode (only -S turns it off), so it makes `lesson` importable for the scenes.
RUN echo /opt/lessonlib > "$(python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')/lesson.pth"
ENV PYTHONPATH=/app/src shell_escape=f openin_any=p openout_any=p PYTHONUNBUFFERED=1
WORKDIR /tmp                        # the root filesystem is read-only; /tmp is the only writable place
USER manimuser
# Build fails if LaTeX/dvisvgm/Cairo are broken. checkhealth exits 0 even when a check fails and
# ends with an interactive prompt (which aborts without stdin), so its output is checked instead.
RUN python -m manim checkhealth < /dev/null > /tmp/checkhealth.log 2>&1; \
    cat /tmp/checkhealth.log; grep -q "No problems detected" /tmp/checkhealth.log; \
    status=$?; rm -f /tmp/checkhealth.log; exit $status
CMD ["uvicorn", "sandbox.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
```

**Python version:** the base image ships Python **3.14**, so `sandbox/pyproject.toml` requires `>=3.14,<3.15`. `uv lock` keeps only wheels that match `requires-python`; locked for another version, `requirements.lock` has no wheel for the image and pip tries a source build, which fails (no compiler in the image).

`compose.yaml` (sandbox service):

| Setting | Value | Why |
|---|---|---|
| `networks` | `sandbox_net` only (`internal: true`) | no internet, no provider, no `web` (architecture.md §2) |
| `ports` | none | only the backend reaches it |
| `volumes` | **none** | X6, D8 |
| `read_only: true` + `tmpfs: /tmp:size=1g,mode=1777` | | code can write only to `/tmp`, which is lost on restart |
| `user` | the image's non-root `manimuser` | |
| `cap_drop: [ALL]`, `security_opt: [no-new-privileges:true]` | | nothing to escalate with |
| `cpus`, `mem_limit`, `pids_limit` | 1.5 / 3 GB / 512 (2-vCPU VPS) | protects the backend and `web` on the same server |
| `init: true` | | reaps the killed render processes |
| `restart: unless-stopped` + healthcheck on `/health` | | see residual risk below |
| `environment` | only `RENDER_CONCURRENCY` (X8: 1, or 2 on 4 vCPU); never `env_file` | the sandbox gets no secret, not even indirectly |

**Residual risks (accepted, architecture.md §4):**
- Runs share one user, so a scene could read another run's temp files (scene code and storyboards: math content) or send signals to the service process. A killed service is restarted by compose; the backend sees `5xx` and retries. *Upgrade path if needed:* a pool of run users (one per concurrency slot), which needs `CAP_SETUID`/`CAP_SETGID` for the service.
- A render can use its full CPU share for its timeout. The concurrency limit (X8) bounds the total.

## 9. Package layout and testing

```
sandbox/
├── Dockerfile  pyproject.toml  requirements.lock
├── src/sandbox/
│   ├── main.py             # app, endpoints, queues (X8)
│   ├── schemas.py          # request/response models (copies of the backend's contract)
│   ├── procs.py            # child processes: temp dir, rlimits, process group, timeout, disconnect, output caps
│   ├── static_checks.py    # AST checks (§4, §6.1)
│   ├── python_runner.py    # /python/run + runner_python.py (the child side)
│   ├── latex.py            # /manim/render-latex
│   ├── manim_runner.py     # /manim/render-scene: CLI call, report, traceback trimming
│   ├── media.py            # PyAV: verify artifact, cut frames by timestamp, durations
│   └── assemble.py         # ffmpeg concat (demuxer, -c copy), .srt merge with real offsets
├── lesson/                 # §7
└── tests/
```

**Assembly detail:** the scenes come from the same render settings, so ffmpeg's concat demuxer can join them without re-encoding (`-c copy`); the `.srt` parts are shifted by each scene's **measured** duration (PyAV), not the planned one. The file names in the concat list are ours (`scene_00.mp4`…), never the uploaded names.

| Test | What | Speed |
|---|---|---|
| `procs` | timeout kills the group; fork bomb stops at `pids`; memory bomb → `memory`; 10 MB of `print` is capped; disconnect kills the child | fast |
| `python_runner` | every `error.kind`; SymPy/NumPy coercion; fake result printed on stdout is ignored | fast |
| `static_checks` | allowlists, step order, class shape | fast |
| `lesson.checks` | state / timing / layout checks on constructed mobjects, without rendering (a `Scene` can build mobjects without a renderer run) | fast |
| `lesson` components | each component rendered at `-ql` with `--format png` (last frame) and checked for being inside its zone | slow (`-m render`) |
| Scene golden tests | 3–5 hand-written scenes in the six spec topics rendered draft + final; artifact verified (§6.1 step 6); frames saved for a human look | slow |
| Failure fixtures | scenes that break each check produce the exact V4 error report | slow |
| **Isolation** (in the real container) | `socket.create_connection(("1.1.1.1", 53))` fails; writing outside `/tmp` fails; `/proc/self/environ` has no secrets; `\input{/etc/passwd}` and `\write18` fail in a formula | compose test, before release |

The skill's `scripts/video_inspection.py` is the manual tool for looking at golden renders while building the library (contact sheets at the intended width).

## 10. Backend side (`SandboxClient`)

- One `httpx.AsyncClient` with timeouts slightly above the sandbox's own (python 15 s, latex 40 s, draft render 150 s, final 330 s, assemble 120 s) **plus the queue wait**; the request is cancelled with the job (architecture.md §5).
- Retries: `503` (busy, honour `Retry-After`) and connection errors, with backoff, up to 3. `200 ok:false` is never retried by the client; the pipeline decides (V4).
- `FakeSandbox` for pipeline tests (backend.md §8).

## 11. Build order

1. Image + `procs.py` + `/health`, and the isolation tests in the container (the boundary first).
2. `/python/run` (small, unblocks the test pipeline).
3. `lesson` core: `layout`, `theme`, `LessonScene` with `step()` checks, subtitles; golden scenes by hand (use the Manim skill).
4. `/manim/render-scene` + `/manim/render-latex` + artifact verification and frame cutting.
5. Components, driven by the six spec topics; `/lesson/api`.
6. `/video/assemble`.

## 12. Changes this doc made in the other docs (applied 2026-12-05)

| Doc | Change | Reason |
|---|---|---|
| architecture.md §2 (Volumes) | Remove the `manim_cache` volume; the sandbox has no volume at all. | X6: a shared writable LaTeX cache lets one learner's generated code alter another learner's formulas. |
| architecture.md §4 | Add `GET /health`; responses carry generated-code failures as `200 ok:false` (X3); TeX file access restricted (`shell_escape=f`, `openin_any=p`, `openout_any=p`). | X3, §5. |
| video-pipeline.md (helper contract) | Add `self.replace(id, new, anim)`; the state check also requires registered objects to be on screen; step-end frames are cut from the final video, not saved by `step()`; `lesson_version` goes into `prompt_version`. | §7.3, X5, §7.5. |
| video-pipeline.md (Infrastructure) | "keep Manim's LaTeX cache on a persistent volume" → no shared cache. | X6. |
