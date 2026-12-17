// SplatCaster como programa: janela própria, bandeja e o servidor Python que vem dentro do instalador.
// Fechar a janela deixa na bandeja; "Sair" encerra o servidor. Os jobs da fila são processos à parte e seguem.
const { app, BrowserWindow, Menu, Tray, dialog, ipcMain, nativeImage, shell } = require("electron");
const { spawn } = require("child_process");
const fs = require("fs"), net = require("net"), os = require("os"), path = require("path");

const WIN = process.platform === "win32";
const pt = () => app.getLocale().toLowerCase().startsWith("pt");
const T = (a, b) => pt() ? a : b;
const BASE = process.env.SPLATCASTER_BASE || path.join(os.homedir(), "SplatCaster");  // config, cenas e motores baixados
const CONFIG = path.join(BASE, "splatcaster.json"), LOG = path.join(BASE, "servidor.log");
const REC = app.isPackaged ? process.resourcesPath : null;  // sem empacotar: o repositório e o Python do PATH
const SERVIDOR = REC ? path.join(REC, "servidor") : path.join(__dirname, "..");
const PYTHON = REC ? path.join(REC, "python", WIN ? "python.exe" : "bin/python3") : WIN ? "python" : "python3";

let janela, bandeja, servidor, url, saindo = false;

const livre = p => new Promise(ok => { const s = net.createServer().once("error", () => ok(0)); s.listen(p, "127.0.0.1", () => { const n = s.address().port; s.close(() => ok(n)); }); });

async function sobe() {
  fs.mkdirSync(BASE, { recursive: true });
  const porta = await livre(8775) || await livre(0);  // fixa quando dá: as preferências da tela são guardadas por endereço
  const env = { ...process.env, SPLATCASTER_PORT: porta, SPLATCASTER_CONFIG: CONFIG, SPLATCASTER_BASE: BASE, SPLATCASTER_PAI: "1", PYTHONDONTWRITEBYTECODE: "1" };
  if (REC) Object.assign(env, { PYTHONNOUSERSITE: "1", SPLATCASTER_MICROMAMBA: path.join(REC, WIN ? "micromamba.exe" : "micromamba") });
  if (REC) for (const k of ["PYTHONPATH", "PYTHONHOME"]) delete env[k];
  const log = fs.openSync(LOG, "w");
  const p = servidor = spawn(PYTHON, [path.join(SERVIDOR, "dashboard.py")], { cwd: SERVIDOR, env, stdio: ["pipe", log, log], windowsHide: true });
  fs.closeSync(log);
  let fim = null;
  p.on("error", e => { fim = e.message; }).on("exit", c => { fim ??= `exit ${c}`; if (servidor === p && url && !saindo) falha(); });
  url = null;
  const u = `http://127.0.0.1:${porta}/`;
  for (let i = 0; i < 300 && fim === null; i++) {
    try { if ((await fetch(u)).ok) { url = u; janela?.loadURL(url); return; } } catch {}
    await new Promise(r => setTimeout(r, 100));
  }
  if (servidor === p && !saindo) falha();
}
const desce = () => new Promise(ok => { const p = servidor; servidor = null; if (!p || p.exitCode !== null) return ok(); p.once("exit", ok); p.kill(); });

function falha() {
  let t = ""; try { t = fs.readFileSync(LOG, "utf8").trim().split("\n").slice(-6).join("\n"); } catch {}
  const r = dialog.showMessageBoxSync({ type: "error", title: "SplatCaster", message: T("O servidor do SplatCaster não está rodando.", "The SplatCaster server is not running."), detail: `${t}\n\n${LOG}`,
    buttons: [T("Tentar de novo", "Try again"), T("Escolher outra configuração…", "Choose another configuration…"), T("Sair", "Quit")], cancelId: 2 });
  if (r === 0) desce().then(sobe); else if (r === 1) trocaConfig(); else app.quit();
}

function trocaConfig() {  // quem já tem cenas aponta para o splatcaster.json delas; o anterior fica em .anterior
  const f = dialog.showOpenDialogSync({ title: "splatcaster.json", filters: [{ name: "splatcaster.json", extensions: ["json"] }], properties: ["openFile"] })?.[0];
  if (!f) return url || falha();
  try { JSON.parse(fs.readFileSync(f, "utf8")); } catch (e) { dialog.showErrorBox("SplatCaster", `${f}\n${e.message}`); return url || falha(); }
  if (path.resolve(f) !== path.resolve(CONFIG)) {
    if (fs.existsSync(CONFIG)) fs.copyFileSync(CONFIG, CONFIG + ".anterior");
    fs.copyFileSync(f, CONFIG);
  }
  desce().then(sobe);
}

function abre() {
  if (janela) { janela.show(); return janela.focus(); }
  janela = new BrowserWindow({ width: 1440, height: 900, minWidth: 380, minHeight: 480, backgroundColor: "#000000", icon: path.join(__dirname, "icon.png"), title: "SplatCaster", webPreferences: { preload: path.join(__dirname, "preload.js") } });
  janela.on("close", e => { if (!saindo) { e.preventDefault(); janela.hide(); } });
  const fora = u => !url || new URL(u).origin !== new URL(url).origin;
  const externo = u => { if (/^https?:/.test(u)) shell.openExternal(u); };
  janela.webContents.setWindowOpenHandler(({ url: u }) => { if (fora(u)) { externo(u); return { action: "deny" }; } return { action: "allow" }; });
  janela.webContents.on("will-navigate", (e, u) => { if (fora(u)) { e.preventDefault(); externo(u); } });
  janela.loadURL(url || "data:text/html,<body style='background:black;color:%23B5B1A9;font:16px sans-serif;display:grid;place-items:center;height:95vh'>SplatCaster</body>");
}

if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.setAppUserModelId("com.feiticariaindustrial.splatcaster");
  app.on("second-instance", abre).on("activate", abre).on("window-all-closed", () => {}).on("before-quit", () => { saindo = true; }).on("will-quit", () => servidor?.kill());
  ipcMain.handle("escolhe", async (_, nome) => (await dialog.showOpenDialog(janela, { title: String(nome), properties: ["openFile"], filters: WIN ? [{ name: String(nome), extensions: ["exe"] }] : [] })).filePaths[0]);
  app.whenReady().then(() => {
    if (WIN) Menu.setApplicationMenu(null);  // no Mac o menu padrão dá copiar, colar e sair
    bandeja = new Tray(nativeImage.createFromPath(path.join(__dirname, "icon.png")).resize({ width: WIN ? 32 : 18 }));
    bandeja.setToolTip("SplatCaster");
    bandeja.setContextMenu(Menu.buildFromTemplate([
      { label: T("Abrir", "Open"), click: abre },
      { label: T("Pasta de dados", "Data folder"), click: () => shell.openPath(BASE) },
      { label: T("Usar configuração existente…", "Use an existing configuration…"), click: trocaConfig },
      { type: "separator" }, { label: T("Sair", "Quit"), click: () => app.quit() }]));
    bandeja.on("click", () => WIN && abre());
    abre(); sobe();
  });
}
