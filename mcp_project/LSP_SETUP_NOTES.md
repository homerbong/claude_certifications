# LSP setup notes — mcp_project (Kate + pylsp)

Last updated: 2026-12-08. Resolved, and the config is now project-agnostic.

## 1. What was actually wrong

The JSON was valid, `pylsp` was fine, the venv was fine, and the project root was
right. The one fault was the **shape of the server entry**.

Kate 26.08.3 reads `command`, `root`, `rootIndicationFileNames` and `settings`
from the **language entry** `servers.python` directly. The previous config put
those keys one level deeper, inside `servers.python.servers.pylsp`. That nesting
belongs to Kate >= 26.12, not to 26.08.x.

    Kate 26.08.3 default (addons/lspclient/settings.json, tag v26.08.3):
      "python": { "command": ["pylsp","--check-parent-process"], "url": ..., "highlightingModeRegex": "^Python$" }

    master (26.12):
      "python": { "highlightingModeRegex": "^Python$", "servers": { "pylsp": {...} } }

What the wrong nesting produced:

- The file WAS read. A group-level key change took effect, so "Kate ignores my
  config" was never true. The extra `servers` key was merged in and never read.
- No `rootIndicationFileNames` reached the server -> no project root found ->
  `$HOME` fallback.
- No `settings` reached the server -> no `pylsp.jedi.environment` -> Jedi used
  the global tool interpreter -> project dependencies invisible.
- `command` still worked, because the built-in default supplied one. That is why
  the server ran and looked configured while resolving nothing.

Wire fingerprint of the fault: `initialize.rootUri = file:///home/<user>` and no
`workspace/didChangeConfiguration` in the session at all.

## 2. Working configuration

Two layers, split by lifetime: whatever is true for every project stays global,
whatever is true for this project goes in the project.

### 2.1 Global — `~/.config/kate/lspclient/settings.json`

    {
      "servers": {
        "python": {
          "highlightingModeRegex": "^Python$",
          "command": ["pylsp", "--check-parent-process"],
          "rootIndicationFileNames": ["pyproject.toml"]
        }
      }
    }

- `command`: the `pylsp` from the uv tool install, found through Kate's PATH and
  started by its resolved absolute path. Nothing machine- or project-specific in
  the JSON.
- `rootIndicationFileNames`: walks up from the open document to the directory
  holding `pyproject.toml`. That becomes `rootUri`, and Kate also starts the
  server with that directory as cwd. **An explicit `root` is not needed** —
  measured: with root indication alone, `rootUri` and cwd both land on the
  project. Keep `root` only for a project whose marker file is ambiguous or
  absent.
- No `settings` here: an interpreter path in the global file would be applied to
  every project and break them.

Against a project with no `pyproject.toml`, root indication finds nothing and
Kate falls back to `$HOME`. That is stock behaviour; add a marker or a
project-local `root` there.

### 2.2 Project — `mcp_project/.kateproject`

    {
      "lspclient": {
        "servers": {
          "python": {
            "settings": {
              "pylsp": {
                "plugins": {
                  "jedi": { "environment": "/home/amacsim/Projects/claude-certifications/mcp_project/.venv/bin/python" }
                }
              }
            }
          }
        }
      }
    }

- Merged over the global config by `json::merge`: objects deep-merge, arrays
  replace. Only the `settings` fragment is listed, so `command`, the regex and
  root indication are inherited unchanged.
- Measured: with this split, `rootUri` is still the project and
  `didChangeConfiguration` arrives carrying the venv interpreter.
- Kate must see `mcp_project` as the project folder (open that directory, not its
  parent) for the Project plugin to read this file.

Do not put a full copy of the entry here. The project layer merges last, so a
full copy silently wins over the global config and then drifts.

### 2.3 `~/.config/katerc`, group `[lspclient]`

    AllowedServerCommandLines=/home/amacsim/.local/bin/pylsp --check-parent-process
    ServerConfiguration=file:///home/amacsim/.config/kate/lspclient/settings.json

The allow list matches the resolved absolute command line, joined by spaces, not
the string written in the JSON. `"pylsp"` resolves to
`/home/amacsim/.local/bin/pylsp`, so that is the form to list. A command line
missing from the list does not start the server; it opens a permission dialog
instead.

## 3. Dependencies: the uv tool owns pylsp

`pylsp` is not a project dependency any more. `python-lsp-server` was removed
from `[dependency-groups] dev` in `pyproject.toml`, and `uv sync` pruned 16
packages from the venv (pylsp, jedi, parso, black, ujson, ...). The app
dependencies are untouched and still import.

Why this is safe:

- The server process runs in the uv tool environment. `jedi.environment` installs
  nothing into the venv; it spawns the venv interpreter once to read its
  `sys.path` (site-packages locations). Jedi itself runs inside the tool env.
- Measured after the removal: `FastM` still completes to `FastMCP`, and
  `from core import` still lists `chat, claude, cli, tools`.
- One owner for the server version. The app's pins live in `uv.lock`; the
  language server is tooling, not a runtime dependency.

Restore the dev dependency only if you switch `command` to the venv's own pylsp,
or if CI needs `uv run pylsp`.

## 4. What each layer can and cannot fix

- `jedi.environment` is a per-plugin setting. It fixes Jedi: completion, hover,
  definition, references. Plugins that run in-process in the server (pylint,
  flake8/black wrappers, if installed) execute in the tool env and will not see
  project packages.
- Local modules need no environment: Jedi resolves them from the document's own
  directory. Environment only decides *installed* packages.
- `%{Project:NativePath}`-style substitution is applied to `root`, the command
  line and `initializationOptions`, but in 26.08.3 **not** to `settings`
  (`serverinfo.settings = serverConfig.value("settings")`, no expansion; master
  added `expandSettings`). So the interpreter path cannot be made project-relative
  in the global file on this build. That is why it lives in `.kateproject`.

## 5. How to debug this class of problem

Do not read the docs and guess. Capture what the client actually sends.

Put a logging proxy at the exact path Kate launches, so the allow list still
matches, and have it log every LSP frame (argv, cwd, env, then `Content-Length`
framed messages both ways). Read three things: `initialize.rootUri`, whether
`workspace/didChangeConfiguration` exists, and that notification's payload.

Cheaper check, no proxy needed: Kate starts the server with **cwd = root**. So
`readlink /proc/<pylsp-pid>/cwd` shows the resolved root at a glance.

Two traps that cost time:

- A probe process inherits the launcher's env. Start the editor from a clean env
  dict, or an inherited `PYTHONPATH` makes the server import from unrelated
  site-packages and fabricates a second bug.
- `pkill -f '<pattern>'` also matches the shell running it. Use the `[k]ate`
  bracket form and confirm the old instance is gone before the next test run.

## 6. Verification performed

Shape bisect, fresh Kate instance per run:

- server-level `root` only -> `rootUri=file:///home/amacsim`, no settings;
- server-level `rootIndicationFileNames` only -> same;
- language-level `root` + rootIndication + settings -> project root, settings
  delivered;
- language-level rootIndication only, no `root`, no settings -> project root,
  cwd = project, settings absent (proves `root` is redundant);
- language-level rootIndication only + `.kateproject` settings -> project root,
  settings delivered (proves the layer split works).

Behaviour, direct LSP client against the uv-tool `pylsp`, clean env:

    jedi.environment set   : FastM -> FastMCP            from core import -> chat, claude, cli, tools
    jedi.environment unset : FastM -> no completions     from core import -> chat, claude, cli, tools

Same result after `uv sync` removed pylsp and jedi from the venv.

Live state after all edits: server is
`~/.local/share/uv/tools/python-lsp-server/bin/python ~/.local/bin/pylsp
--check-parent-process`, cwd = project, probe removed from `~/.local/bin/pylsp`.

## 7. Version rule to remember

Before copying any LSP server JSON, check what shape the installed build wants:

    kate --version
    curl -s https://raw.githubusercontent.com/KDE/kate/v<version>/addons/lspclient/settings.json

Flat language entries: <= 26.08.x. `servers.<lang>.servers.<name>` nesting:
>= 26.12. The online docs at docs.kde.org document the newer shape, so they do
not match an older packaged Kate.
