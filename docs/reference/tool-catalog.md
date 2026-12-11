# Tool Catalog and Consolidation Map

- Status: Inventory / planning
- Generated from: `agi/tools.py`, `harness_modules/`
- Inventory script: `python scripts/tool_inventory.py`

## Current inventory

```text
agi ToolSpec tools: 61
harness_modules:    46
```

By family:

```text
other             32
ui/browser        13
meta              11
platform-specific  4
filesystem         1
```

The counts overlap conceptually: some tools are domain tools, some are
internal harness modules. The target is a small visible catalog, not deleting
capabilities.

## Target taxonomy

```text
core/
  fs.read, fs.write, fs.list, fs.grep
  http.request, http.download
  archive.extract, archive.create
  process.run, process.launch
  ui.capture, ui.click, ui.type
  document.read, document.write
  verify.run

domain/
  browser.*
  git.*
  repo.*
  github.*
  remote.*
  memory.*

adapter/
  platform.post(adapter="bilibili" | "douyin" | "youtube" | "reddit")

meta/
  tool.search, tool.describe
  skill.*, subagent.*, workflow.*
```

## Canonical names and aliases

| Legacy name | Canonical | Action |
|---|---|---|
| `file_read` | `fs.read` | alias |
| `file_write` | `fs.write` | alias, approval |
| `dir_tree` | `fs.list` | alias |
| `grep_code` | `fs.grep` | alias |
| `http_async`, `api_call` | `http.request` | alias |
| `http_download` | `http.download` | alias |
| `web_fetch` | `http.request` | alias |
| `screen_capture` | `ui.capture` | alias |
| `screen_click` | `ui.click` | alias |
| `screen_type` | `ui.type` | alias |
| `screen_agent`, `screen_vision` | `ui.act` | alias |
| `verify_claim/evidence/patch/syntax/ui` | `verify.run(type=...)` | alias |
| `read_user_doc`, `document.read` | `document.read` | merge |
| `run_python`, `shell.run` | `process.run` | domain alias |
| `app_launch` | `process.launch` | alias |
| `browser.bilibili_post` | `platform.post(adapter="bilibili")` | adapter |
| `browser.douyin_post` | `platform.post(adapter="douyin")` | adapter |
| `browser.youtube_post` | `platform.post(adapter="youtube")` | adapter |
| `browser.reddit_post` | `platform.post(adapter="reddit")` | adapter |

## Keep separate by risk

```text
fs.read       read-only
fs.write      write, approval
fs.delete     delete, approval
shell.run     high risk
github.merge  high risk
release       high risk
```

Do not merge across permission/risk boundaries just to reduce the count.

## Harness modules

`harness_modules` stays compatible, but should be adapted through manifests
rather than exposed directly as model-facing tools. Internal modules such as
`fake_async`, `harness_reload`, and `search_tools` must not be visible to the
model.

## Model-facing catalog

Always visible:

```text
fs.read / fs.list / fs.grep
http.request
document.read
ui.capture
verify.run
subagent.spawn / subagent.wait / subagent.retry
tool.search / tool.describe
```

Lazy:

```text
browser.*, git.*, github.*, remote.*, memory.*
```

Discovery:

```text
tool.search("open pull request")
-> top 3 tools
tool.describe(name)
tool.invoke(name, args)
```

## Migration phases

```text
P0 inventory and aliases (this document)
P1 one registry; old names remain aliases
P2 lazy catalog and tool.search
P3 remove dedicated platform tool names
P4 remove unused harness modules after telemetry
```

## Acceptance

```text
[ ] one registry
[ ] namespace.action names
[ ] old names still callable
[ ] no dedicated bilibili/douyin/youtube/reddit tool
[ ] core catalog <= 20 visible tools
[ ] lazy domain tools
[ ] tool.search/tool.describe
[ ] risk/approval preserved
[ ] frontend unchanged
```
## Platform-specific migration note

Vendor-prefixed tool registrations have been removed. Platform publishing now
goes through `platform.post` -> `agi.adapters.run`. The old browser functions
remain internal adapter implementations, not model-facing tools.

Previously hidden names:

```text
browser.reddit_post
browser.douyin_post
browser.bilibili_post
browser.youtube_post
```
 A repository search found references in:

```text
agi/adapters.py
agi/browser.py
agi/tools.py
tests/test_agi_browser_profiles.py
tests/test_agi_supervisor_profile.py
tests/test_agi_repair_gates.py
```

Do not delete them before migrating `platform.post` and those tests to the
adapter contract. Keep them hidden; add a deprecation alias only after the
call-site count reaches zero.
## Schema payload benchmark

`python scripts/tool_schema_bench.py`:

```text
default visible tools: 23
core-only tools:       14
JSON payload:          9449 -> 5602 bytes
reduction:             40.7%
```

Core mode is opt-in (`SASES_TOOL_TIER=core`). Do not make it the default until
task-success evaluations on file, download, screen, and verify workflows pass.
## Core handler checks

Manual, non-model checks through `agi.harness_bridge`:

```text
http_download  -> 280 bytes, sha256 c48f1870..., status 200
screen_capture -> 1920x1080, 157447 bytes
verify_syntax  -> python-compile, ok
```

These validate the core adapters, not model selection. Model task evaluation is
still required before making `SASES_TOOL_TIER=core` the default.
## Core model checks (opt-in)

With `SASES_TOOL_TIER=core` and a real chat model:

```text
file_read       -> returned CORE_TIER_OK
screen_capture  -> 1920x1080, 157397 bytes, file exists
verify_syntax   -> syntax_ok=true, engine=python-compile
```

So core covers file, screen, and verify task selection. Download selection and
failure paths still need a dedicated model run before switching the default.
## Click/input: primary vs fallback

Primary (cheap, default):

```text
browser.open / browser.snapshot / browser.click / browser.fill / browser.act
screen_click / screen_type
UIA or native controls
```

Fallback only (expensive, opt-in):

```text
screen_vision
visual_click
screen_agent
```

Rules:

```text
Try DOM/UIA/native first.
Use vision only after the primary path fails or the target is an image/Canvas.
At most 2 vision attempts per task; one screenshot per attempt.
Cache the located target; never loop screenshots.
Log the fallback reason.
```

The two suites coexist. Vision must not become the default input path.
