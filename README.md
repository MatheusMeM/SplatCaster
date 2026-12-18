# SplatCaster

A local app for Gaussian Splatting on one Windows computer with one GPU.
Drop photos or a video, and SplatCaster queues camera poses (COLMAP) and training (LichtFeld Studio or Brush), shows progress, and opens the result in its viewer.

The server listens only on `127.0.0.1`. There are no accounts and no cloud services.

## What it does

- **Projects**: every capture with its state (running, failed, ready), best PSNR and last change. Rows or cards, filters, sort, search, and colour tags.
- **Queue**: one GPU job at a time by default. A timeline, the running job with live progress and log, up next, and history.
- **Methods**: the COLMAP and LichtFeld pipeline and the presets (feature extractor, matcher, mapper, training iterations and flags).
- **Knowledge**: best result, study progress from `estado.md` files, and the Markdown documents of your study folders.
- **Settings**: interface language. English is built in. Brazilian Portuguese ships as `web/locales/pt-BR.json`.
- Detail pages: project, splat viewer (orbit, pan, zoom), media, plan, control and preset tests.

The queue has three rules: one GPU job at a time, COLMAP SIFT runs on the CPU, and training waits for the poses of the same project. You can change the first two in **Settings**, which also has the CPU threads, the VRAM limit, the image size and the viewport options. The values are in `<root>/ajustes.json`; without that file, the defaults apply.

## Install the app

The Windows installer (`.exe`) contains the window, its own Python and the server. Nothing else has to be installed first.
On the first run, the Engines page searches this computer for COLMAP, ffmpeg and a training engine (LichtFeld Studio or Brush). For each one, you use what was found, choose the file, or install it in the data folder. Nothing is downloaded before you click Install and confirm the license and size. Until the engines are in place, the queue and training stay blocked and the page says why. The official sources are:

- COLMAP (BSD-3-Clause) and ffmpeg (LGPL), from conda-forge.
- Brush (Apache-2.0), a trainer that needs no CUDA. With LichtFeld Studio configured, LichtFeld is used instead.

Scenes, engines and the configuration stay in `~/SplatCaster`. Updating or removing the app does not touch them. Closing the window keeps the app in the tray. **Quit** stops the server; a job that is running goes on.
If you already use SplatCaster from this repository, quit it and pick **Use an existing configuration** in the tray menu. Two servers cannot use the same data folder.

### Build the installer

```powershell
cd app
npm install
npm run instalador
```

`prepara.mjs` downloads the portable Python and micromamba for the current system and checks their SHA-256. The result is in `app/dist`. `.github/workflows/instaladores.yml` builds it on GitHub. `npm start` opens the app from the repository with the Python on `PATH`.

## Requirements to run from the repository

- Windows 10 or 11. LichtFeld Studio needs an NVIDIA GPU.
- Python 3.12 or later with `pillow`, `pillow-heif`, `numpy`, `scipy`, `markdown` and, for the tray app, `pystray`.
- [COLMAP](https://github.com/colmap/colmap) (poses).
- [LichtFeld Studio](https://github.com/MrNeRF/LichtFeld-Studio) or [Brush](https://github.com/ArthurBrussee/brush) (training). COLMAP and Brush can also be installed from **Methods**; COLMAP then needs `micromamba` on `PATH`.
- A browser. three.js, GaussianSplats3D and the fonts are in `web/vendor`, with their licenses.

```powershell
python -m pip install -r requirements.txt pystray
```

## Setup

1. Copy `splatcaster.example.json` to `splatcaster.json` and set the paths:

   | Key | Meaning |
   |---|---|
   | `root` | Data folder: frames, COLMAP, datasets, training runs, queue, logs |
   | `colmap` | `colmap.exe` |
   | `lfs` | `LichtFeld-Studio.exe` |
   | `repos`, `splat_repair` | Helper repositories (optional tools) |
   | `relatorio` | Folder for the HTML batch report |
   | `path_extra` | Folders to put first on `PATH` (CUDA, cuDNN) |
   | `catalog` | Scene catalog, see `catalog.example.json` |
   | `estudos` | Root of your study folders (optional) |
   | `midias` | Extra media folders (optional) |
   | `tags` | Tag file (optional, default `<root>/tags.json`) |
   | `vram_job_mb` | Default of the free VRAM limit in Settings (optional, default 6000) |
   | `licoes`, `papers` | Lesson and paper lists (optional, default `<root>/licoes.json`, `<root>/papers.json`) |
   | `papers_busca` | arXiv query for "Find new" (optional, default `abs:"gaussian splatting"`) |
   | `scripts` | Other methods the queue can run, such as Any4D or 4DGS (optional). Each entry has `passos` (commands, run in order; `{input}` = the scene photos, `{dataset}` = its COLMAP, `{saida}` = the run folder), `cwd`, `gpu` (numbers of the steps that use the GPU), `precisa_colmap` and `resultado` (`{"ply": ...}` or `{"html": ...}`, relative to the run folder). A preset with `"script": "<name>"` runs it. Presets name a script only: the commands stay in this file, because the panel can save presets over the network. |
   | `gpu_wrap` | Command put before every GPU step, for a GPU lock shared with other tools (optional) |

   To keep the file elsewhere, set the environment variable `SPLATCASTER_CONFIG` to its path.
2. Copy `presets.example.json` to `<root>/presets.json` if you want to edit presets. Without it, the example presets are used.
3. Start the server:

   ```powershell
   python dashboard.py
   ```

   Open http://127.0.0.1:8765/.
4. Optional: `pythonw painel.pyw` starts the server, opens the window and stays in the tray. `instala.ps1` makes a desktop shortcut.

## Layout

| File | Role |
|---|---|
| `dashboard.py` | HTTP server, JSON API, queue loop |
| `splat_runner.py` | Config, catalog, scene state, COLMAP and LichtFeld stages |
| `plataforma.py` | What differs between Windows and macOS: processes, priority, lock, reveal file |
| `app/` | Desktop app (Electron): window, tray, server start, installer config |
| `plano.py` | Study plans (`estado.md`), documents, processes and GPU |
| `saber.py` | Lessons, papers (arXiv) and Ask |
| `mcp_server.py` | MCP endpoint for agents |
| `terminal.py` | Terminal of the Agents screen: opens the person's own Claude Code; `python test_terminal.py` tests it |
| `modelo.py` | The user's own AI model: settings, test, chat with the tools; `python modelo.py` runs its self-test |
| `painel.pyw` | Tray app |
| `web/index.html`, `web/splatcaster.js`, `web/splatcaster.css` | Main interface |
| `web/locales/*.json` | Interface strings |
| `web/*.html` | Detail pages |
| `test_*.py` | Assert-only tests: `python test_fila.py`, and `python saber.py` runs its self-test |

The API is plain JSON over GET and POST. POST requests need the header `X-Painel: 1` and a localhost `Host`.

## Adding a language

Copy `web/locales/en.json` to `web/locales/xx.json`, translate the values, and add the language to the list in `web/splatcaster.js`. Keys that are missing fall back to English. Plural keys take an object with `one` and `other`.

## Queue

- Drag a waiting job (or use the arrows on a phone) to change the order. The order is saved in `fila.json` and the queue loop follows it.
- **Pause queue** stops new jobs from starting. Running jobs finish. The pause is the file `<root>/fila.pausa`, so it survives a restart.
- Before the next GPU job starts, the app compares free VRAM with `vram_job_mb` and names the programs that hold VRAM (Windows GPU counters; `nvidia-smi` shows N/A per process under WDDM). By default this is a warning only. Settings has an option that makes the queue wait for free VRAM.
- By default, one GPU job runs at a time. There is no temperature limit.

## Knowledge

- **Ask** searches projects, failed jobs and the end of their logs, lessons, papers and the study documents. It returns the matching passages, each with its link. With your AI model set up (see below), the model also writes an answer that cites the passages. Type `?` and a question in the top search box to ask from any screen.
- **Lessons**: short text, optional project and an evidence link (URL, log or document path).
- **Papers**: add by arXiv id or URL (title, authors and abstract come from the arXiv API), set the status (watching, testing, tested, dropped) and a note. **Find new** lists the latest arXiv papers for `papers_busca` that are not on your list.

## Your own AI model

Each person who installs SplatCaster can plug in the AI they already use, or a local model, and let it run the app. Open **Agents**, pick the provider in **Your AI model**, paste the API key and pick the model:

| Server | API URL |
|---|---|
| OpenAI (GPT) | `https://api.openai.com/v1`, plus your API key |
| Google (Gemini) | `https://generativelanguage.googleapis.com/v1beta/openai`, plus your Gemini API key |
| Anthropic (Claude) | `https://api.anthropic.com/v1`, plus your API key (Anthropic's OpenAI-compatible layer) |
| Ollama | `http://127.0.0.1:11434/v1` |
| LM Studio | `http://127.0.0.1:1234/v1` |
| llama.cpp `llama-server` | `http://127.0.0.1:8080/v1` |
| vLLM | `http://127.0.0.1:8000/v1` |
| Other cloud provider | its OpenAI-compatible URL, plus an API key |

Any server with the OpenAI chat-completions API and tool calling works. **Test** sends one message, **List models** reads `/models`. Then talk to the model on the same screen: it reads projects, the queue, the GPU and logs, and acts with the same tools as MCP agents.

- Reading is always allowed. Changing the queue and the lists, and cancelling jobs, are two separate switches, off by default.
- Every tool call goes to the agents log with the model name.
- The settings and the API key stay in `<root>/modelo.json` on that PC. The key is never sent back to the page.
- The model also writes the Ask answers.
- A cloud provider receives what the model reads: project names, the queue, logs and the Ask passages. Use a local server to keep that on the PC.

## Your own Claude Code, in a terminal

**Agents** can also open a terminal with the official Claude Code that is already installed on the PC, connected to SplatCaster's MCP tools.

- It is Claude Code itself, unmodified, in its own interface. SplatCaster does not draw a chat over it, and sends it no message.
- Each person signs in inside Claude Code with their own account (plan or API key). The usage is theirs. SplatCaster passes keys and screen between the page and the program on this PC, keeps the last part of the screen in memory to redraw it, saves none of it to disk and sends none of it elsewhere. It does not touch Claude Code's credential files.
- Permissions are the ones of that Claude Code. It starts in its own folder, `<root>/claude_code`.
- Each time it opens, SplatCaster writes `splatcaster.md` there, a summary of the projects, queue, GPU, methods, lessons and papers. Claude Code loads it at startup through `CLAUDE.md`, so this summary goes to the model. Your own notes go in that `CLAUDE.md`: SplatCaster creates it once and never rewrites it.
- One session at a time. It goes on when you leave the page, and ends with **End session** or when the server stops.
- Needs `pip install pywinpty` (`instala.ps1` does it) and [Claude Code](https://code.claude.com/docs/en/setup).

SplatCaster has no AI of its own. It is an independent project, not made, endorsed or sponsored by Anthropic.

## Agents (MCP)

The app serves MCP on its own port: `http://127.0.0.1:8765/mcp` (Streamable HTTP, JSON responses, protocol 2026-07-28 and the 2025 revisions). Client config:

```json
{ "mcpServers": { "splatcaster": { "type": "http", "url": "http://127.0.0.1:8765/mcp" } } }
```

Claude Code: `claude mcp add --transport http splatcaster http://127.0.0.1:8765/mcp`

Tools: `list_projects`, `get_queue`, `gpu_status`, `read_log`, `list_presets`, `list_tags`, `enqueue`, `reorder_queue`, `pause_queue`, `cancel_job` (marked destructive), `list_lessons`, `add_lesson`, `list_papers`, `add_paper`, `set_paper_status`, `find_new_papers`, `ask`. Jobs go through the queue, so its rules hold. A COLMAP or LichtFeld job replaces that scene's poses or splat when it runs, as in the app. No tool deletes files or installs anything. The endpoint accepts only local `Host`, no foreign `Origin` and `Content-Type: application/json`. Every tool call is logged in `<root>/agentes.jsonl` and shown on the Agents screen.

## Status

Work in progress. There are still bugs to fix. Not yet verified end to end:

- An Any4D or 4DGS job started from the panel and followed to its end (both were run from the command line).
- The chat with a real model from OpenAI, Google or Anthropic (tested only with a fake server and fake keys).
- In the Claude Code terminal: the first sign-in, a tool call made by the model, and Claude Code installed through npm. Opening it, the MCP connection and the summary loaded at startup were checked.
- A second machine: the app has run on one PC only.
- macOS: the code has branches for it, but there is no build and nothing has run on a Mac.

## Not built yet

- Rule toggles in the queue view.
- English text in the detail pages and in logs.

## License

GPL-3.0, see `LICENSE`. Signing of the Windows installer: `CODE_SIGNING_POLICY.md`. The libraries and fonts in `web/vendor` keep their own licenses, next to them. The engines that the app downloads keep theirs, shown before the download. `web/vendor/xterm` is [xterm.js](https://github.com/xtermjs/xterm.js), MIT.
