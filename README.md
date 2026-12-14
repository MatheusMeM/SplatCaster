# SplatCaster

A local web control panel for Gaussian Splatting on one Windows machine with one GPU.
Drop photos or a video, and SplatCaster queues camera poses (COLMAP) and training (LichtFeld Studio), shows progress, and opens the result in a browser viewer.

The server listens only on `127.0.0.1:8765`. There are no accounts and no cloud services.

## What it does

- **Projects**: every capture with its state (running, failed, ready), best PSNR and last change. Rows or cards, filters, sort, search, and colour tags.
- **Queue**: one GPU job at a time. A timeline, the running job with live progress and log, up next, and history.
- **Methods**: the COLMAP and LichtFeld pipeline and the presets (feature extractor, matcher, mapper, training iterations and flags).
- **Knowledge**: best result, study progress from `estado.md` files, and the Markdown documents of your study folders.
- **Settings**: interface language. English is built in. Brazilian Portuguese ships as `web/locales/pt-BR.json`.
- Detail pages: project, splat viewer (orbit, pan, zoom), media, plan, control and preset tests.

The server enforces three rules: one GPU job at a time, COLMAP SIFT runs on the CPU, and training waits for the poses of the same project.

## Requirements

- Windows 10 or 11, NVIDIA GPU.
- Python 3.12 or later with `pillow`, `pillow-heif`, `numpy`, `scipy`, `markdown` and, for the tray app, `pystray`.
- [COLMAP](https://github.com/colmap/colmap) (poses).
- [LichtFeld Studio](https://github.com/MrNeRF/LichtFeld-Studio) (training).
- A browser. The viewer loads three.js and GaussianSplats3D from jsDelivr. The interface loads Inter, Hanken Grotesk and JetBrains Mono from Google Fonts.

```powershell
python -m pip install pillow pillow-heif numpy scipy markdown pystray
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
| `plano.py` | Study plans (`estado.md`), documents, processes and GPU |
| `painel.pyw` | Tray app |
| `web/index.html`, `web/splatcaster.js`, `web/splatcaster.css` | Main interface |
| `web/locales/*.json` | Interface strings |
| `web/*.html` | Detail pages |
| `test_*.py` | Assert-only tests: `python test_fila.py` |

The API is plain JSON over GET and POST. POST requests need the header `X-Painel: 1` and a localhost `Host`.

## Adding a language

Copy `web/locales/en.json` to `web/locales/xx.json`, translate the values, and add the language to the list in `web/splatcaster.js`. Keys that are missing fall back to English. Plural keys take an object with `one` and `other`.

## Roadmap

These parts of the design are not built yet:

- Drag to reorder the queue, pause the queue.
- VRAM warning before a job starts.
- Rule toggles in the queue view.
- Lessons learned per project and a list of papers to watch in Knowledge.
- Agent access (MCP) and an "Ask" box.
- English text in the detail pages and in logs.

## License

No license yet. All rights reserved until one is added.
