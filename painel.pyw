"""SplatCaster como programa: duplo clique sobe o servidor (se preciso), abre a janela e fica na bandeja.
Fechar a janela não para nada; "Sair" na bandeja encerra o servidor. Os jobs da fila são processos à parte e seguem.
  pythonw painel.pyw            janela + bandeja
  pythonw painel.pyw --bandeja  só bandeja (logon do Windows)
  python  painel.pyw --ico      grava painel.ico (atalho)
"""
import ctypes, json, os, socket, subprocess, sys, time, urllib.request, webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from splat_runner import ROOT as DATA  # cenas, fila, log e pid ficam no C: (caminho por máquina em splatcaster.json)
URL = "http://127.0.0.1:8765/"
TAREFA = "SplatCaster"
PYW = Path(sys.executable).with_name("pythonw.exe")
# Janela = navegador em modo app: zero dependência nova (pywebview exigiria pythonnet + WebView2 por cima do mesmo motor)
NAVEGADORES = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
               r"C:\Program Files\Google\Chrome\Application\chrome.exe",
               os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")]
NW = subprocess.CREATE_NO_WINDOW
SOLTO = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
u32 = ctypes.windll.user32


def aviso(txt, flags=0x40):  # MB_ICONINFORMATION; devolve 6 = Sim, 1 = OK
    return u32.MessageBoxW(0, txt, "SplatCaster", flags | 0x40000 | 0x10000)  # sempre na frente


def no_ar():
    # ponytail: porta aberta = servidor de pé. Timeout curto porque no Windows a porta fechada leva ~2 s para recusar
    try:
        socket.create_connection(("127.0.0.1", 8765), .3).close()
        return True
    except OSError:
        return False


def subir():
    """Servidor de pé em até 5 s. Se a porta já responde, não sobe outro."""
    if no_ar():
        return True
    log = open(DATA / "dashboard.log", "a", encoding="utf8")
    kw = dict(cwd=HERE, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, close_fds=True)
    try:
        subprocess.Popen([str(PYW), str(HERE / "dashboard.py")], creationflags=SOLTO | subprocess.CREATE_BREAKAWAY_FROM_JOB, **kw)
    except OSError:
        subprocess.Popen([str(PYW), str(HERE / "dashboard.py")], creationflags=SOLTO, **kw)
    log.close()
    for _ in range(50):
        if no_ar():
            return True
        time.sleep(.1)
    return False


def janela():
    nav = next((n for n in NAVEGADORES if Path(n).exists()), None)
    if nav:
        subprocess.Popen([nav, f"--app={URL}", "--window-size=1440,900"], creationflags=SOLTO)
    else:
        webbrowser.open(URL)


def abrir(*_):
    if subir():
        janela()
    else:
        aviso(f"O servidor não respondeu em 5 s.\nVeja {DATA / 'dashboard.log'}.", 0x10)


# ---------------------------------------------------------------- iniciar com o Windows (Agendador de Tarefas)
def tarefa_existe():
    return subprocess.run(["schtasks", "/Query", "/TN", TAREFA], capture_output=True, creationflags=NW).returncode == 0


def cmd_tarefa(ligar):
    if not ligar:
        return f"Unregister-ScheduledTask -TaskName '{TAREFA}' -Confirm:$false"
    return (f"$a = New-ScheduledTaskAction -Execute '{PYW}' -Argument '\"{HERE / 'painel.pyw'}\" --bandeja' -WorkingDirectory '{HERE}'; "
            f"$t = New-ScheduledTaskTrigger -AtLogOn -User \"$env:USERDOMAIN\\$env:USERNAME\"; "
            f"Register-ScheduledTask -TaskName '{TAREFA}' -Action $a -Trigger $t -Description 'SplatCaster na bandeja' -Force | Out-Null")


def alterna_tarefa(icon, item):
    ligar = not tarefa_existe()
    cmd = cmd_tarefa(ligar)
    oque = "Criar uma tarefa no Agendador de Tarefas que abre o painel na bandeja quando você entra no Windows" if ligar \
        else "Remover a tarefa do Agendador de Tarefas"
    if aviso(f"{oque}.\n\nComando (PowerShell):\n\n{cmd}\n\nExecutar?", 0x21) != 1:  # OK/Cancelar
        return
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, errors="replace", creationflags=NW)
    if r.returncode != 0:
        aviso(f"Não deu certo:\n\n{(r.stderr or r.stdout).strip()[:800]}", 0x10)
    icon.update_menu()


# ---------------------------------------------------------------- sair
def json_de(path):
    with urllib.request.urlopen(URL + path, timeout=15) as r:
        return json.load(r)


def pid_servidor():
    try:
        pid = int((DATA / "dashboard.pid").read_text())
    except (OSError, ValueError):
        return None
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, pid)
    if not h:
        return None
    buf, n = ctypes.create_unicode_buffer(1024), ctypes.c_ulong(1024)
    ok = k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n))
    k.CloseHandle(h)
    return pid if ok and Path(buf.value).name.lower() in ("python.exe", "pythonw.exe") else None  # PID reaproveitado não engana


def sair(icon, item):
    if no_ar():
        rodando = [j for j in json_de("api/fila")["jobs"] if j["status"] == "rodando"]
        if rodando:
            try:
                fim = {i["id"]: i.get("fim") for f in json_de("api/controle")["faixas"].values() for i in f if i.get("id")}
            except OSError:
                fim = {}
            nome = {"colmap": "COLMAP", "lichtfeld": "LichtFeld", "teste": "Teste"}
            linhas = "\n".join(f"  {j['n']}{' · ' + j['preset'] if j.get('preset') else ''} ({nome.get(j['etapa'], j['etapa'])})"
                               f" · previsto {time.strftime('%H:%M', time.localtime(fim[j['id']])) if fim.get(j['id']) else '?'}"
                               for j in rodando)
            if aviso(f"Rodando agora:\n{linhas}\n\nO que já roda termina sozinho, mesmo sem o servidor. O que está na fila "
                     "só começa quando o painel abrir de novo.\n\nEncerrar o servidor?", 0x24) != 6:  # Sim/Não
                return
        if pid := pid_servidor():
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, creationflags=NW)  # sem /T: os jobs ficam
    icon.stop()


def icone(px=64):
    """Moldura tracejada verde sobre preto com três pontos (gaussianas): identidade do fi.css."""
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (px, px), (0, 0, 0, 255))
    d, s = ImageDraw.Draw(im), px / 64
    for i in range(0, 56, 8):  # tracejado
        for a, b in (((4 + i) * s, 4 * s), ((4 + i) * s, 59 * s)):
            d.rectangle([a, b, a + 4 * s, b + 1.5 * s], fill="#A8E05E")
        for a, b in ((4 * s, (4 + i) * s), (59 * s, (4 + i) * s)):
            d.rectangle([a, b, a + 1.5 * s, b + 4 * s], fill="#A8E05E")
    for x, y, r, c in ((24, 36, 11, "#A8E05E"), (40, 26, 8, "#F7F5EB"), (42, 42, 6, "#B7AED9")):
        d.ellipse([(x - r) * s, (y - r) * s, (x + r) * s, (y + r) * s], fill=c)
    return im


def bandeja():
    import pystray
    M = pystray.MenuItem
    pystray.Icon("splatcaster", icone(), "SplatCaster", pystray.Menu(
        M("Abrir painel", abrir, default=True),
        M(f"Abrir pasta {DATA}", lambda *_: os.startfile(DATA)),
        M("Iniciar com o Windows", alterna_tarefa, checked=lambda item: tarefa_existe()),
        pystray.Menu.SEPARATOR,
        M("Sair", sair))).run()


if __name__ == "__main__":
    if "--ico" in sys.argv:
        icone(256).save(HERE / "painel.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (256, 256)])
        sys.exit()
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)  # windll.GetLastError() pode vir zerado pelo interpretador
    _mutex = k32.CreateMutexW(None, False, "Local\\PainelDeSplatsBandeja")
    ja_tem_bandeja = ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS
    if "--bandeja" in sys.argv:
        subir()
    else:
        abrir()
    if not ja_tem_bandeja:
        bandeja()
