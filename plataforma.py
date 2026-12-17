"""O que muda entre Windows e macOS: processos, prioridade, encerrar árvore, processo solto, mostrar arquivo.
  python plataforma.py   confere na máquina atual (abre e encerra um processo de teste)
"""
import os
import re
import signal
import subprocess
import sys
import threading
import time

WIN = os.name == "nt"
EXE = ".exe" if WIN else ""
NW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # sem isso cada colmap.exe de um runner sem console abriria uma janela
_PS = ("Get-CimInstance Win32_Process -Filter \"Name='python.exe' or Name='LichtFeld-Studio.exe' or Name='bash.exe'\" | "
       "ForEach-Object { \"$($_.ProcessId)`t$($_.ParentProcessId)`t$($_.Name)`t$($_.CommandLine)\" }")
_RX_PS = re.compile(r"\s*(\d+)\s+(\d+)\s+(\w{3}\s+\w{3}\s+\d+\s+[\d:]{8}\s+\d{4})\s+(.*)")
_RX_NOME = re.compile(r"(?:^|/)(python|colmap|brush_app|ffmpeg|bash)[\d.]*(?=\s|$)", re.I)


def le_ps(txt):
    """Saída de `ps -axo pid=,ppid=,lstart=,command=` -> processos que interessam ao painel.
    O nome sai com .exe também no Mac: fila, controle e testes comparam com "python.exe"."""
    out = []
    for l in txt.splitlines():
        if (m := _RX_PS.match(l)) and (n := _RX_NOME.search(m[4])):
            desde = time.strftime("%Y-%m-%dT%H:%M:%S", time.strptime(" ".join(m[3].split()), "%a %b %d %H:%M:%S %Y"))
            out.append(dict(pid=int(m[1]), ppid=int(m[2]), nome=n[1].lower() + ".exe", desde=desde, cmd=m[4]))
    return out


def processos():
    if not WIN:
        r = subprocess.run(["ps", "-axo", "pid=,ppid=,lstart=,command="], capture_output=True, text=True, errors="replace", env={**os.environ, "LC_ALL": "C"})
        return le_ps(r.stdout)
    r = subprocess.run(["powershell", "-NoProfile", "-Command", _PS], capture_output=True, text=True, errors="replace", creationflags=NW)
    out = []
    for l in r.stdout.splitlines():
        p = l.split("\t", 3)
        if len(p) >= 3 and p[0].isdigit():
            out.append(dict(pid=int(p[0]), ppid=int(p[1]) if p[1].isdigit() else 0, nome=p[2].lower(), cmd=p[3] if len(p) > 3 else ""))
    return out


def vivo(pid):
    pid = int(pid or 0)
    if pid <= 0:
        return False
    if not WIN:
        try:
            os.kill(pid, 0)
            return True
        except PermissionError:
            return True
        except OSError:
            return False
    import ctypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    code = ctypes.c_ulong()
    k.GetExitCodeProcess(h, ctypes.byref(code))
    k.CloseHandle(h)
    return code.value == 259  # STILL_ACTIVE


def solto(cmd, **kw):
    """Processo que sobrevive ao fim do servidor."""
    if not WIN:
        return subprocess.Popen(cmd, start_new_session=True, **kw)
    f = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    try:  # sai também do job object de quem abriu o servidor (terminal, agente), se ele deixar
        return subprocess.Popen(cmd, creationflags=f | subprocess.CREATE_BREAKAWAY_FROM_JOB, **kw)
    except OSError:
        return subprocess.Popen(cmd, creationflags=f, **kw)


def sai_com_o_pai():
    """Encerra este processo quando quem o abriu fecha a entrada padrão (saiu ou caiu)."""
    pai = os.fdopen(os.dup(0), "rb")  # cópia não herdável; os filhos recebem a entrada vazia:
    with open(os.devnull, "rb") as nulo:  # no Windows, um Python que herda uma entrada em leitura congela ao iniciar
        os.dup2(nulo.fileno(), 0)
    threading.Thread(target=lambda: (pai.read(), os._exit(0)), daemon=True).start()


def encerra(pid):
    """Encerra o processo aberto por solto() e os filhos dele."""
    if WIN:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, creationflags=NW)
        return
    try:
        os.killpg(int(pid), signal.SIGKILL)  # solto() abre sessão própria: grupo = PID
    except ProcessLookupError:
        pass


def prioridade_baixa():
    if WIN:
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)  # BELOW_NORMAL; os filhos herdam
    else:
        os.nice(5)


def trava(p):
    """Arquivo travado enquanto este processo viver (o sistema solta sozinho se ele cair). None = outro processo tem a trava."""
    f = open(p, "a+b")
    try:
        if WIN:
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None


def mostra(p):
    """Arquivo selecionado no Explorer ou no Finder."""
    if WIN:
        subprocess.Popen(f'explorer.exe /select,"{p}"')  # ponytail: explorer só entende /select,"caminho" numa linha crua
    else:
        subprocess.Popen(["open", "-R", str(p)])


if __name__ == "__main__":
    if sys.argv[1:] == ["filho"]:  # faz o papel do servidor aberto pelo app
        sai_com_o_pai()
        time.sleep(.5)
        print(subprocess.run([sys.executable, "-c", "print('ok')"], stdout=subprocess.PIPE, text=True).stdout.strip(), flush=True)
        time.sleep(60)
    p = subprocess.Popen([sys.executable, __file__, "filho"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    guarda = threading.Timer(15, p.kill)
    guarda.start()
    assert p.stdout.readline().strip() == "ok", "o filho do servidor congelou"
    p.stdin.close()
    assert p.wait(5) == 0, "o servidor não saiu com o pai"
    guarda.cancel()
    L = le_ps("  501     1 Tue Dec  5 09:03:07 2026     /Applications/Splat Caster.app/Contents/Resources/python/bin/python3.12 -EP splat_runner.py colmap --grupo projetos x\n"
              "  502   501 Tue Dec 15 19:03:07 2026     /Users/a/SplatCaster/data/plugins/colmap/env/bin/colmap mapper --x\n"
              "  503     1 Tue Dec 15 19:03:07 2026     /usr/libexec/pythonesque\n")
    assert [(p["pid"], p["ppid"], p["nome"]) for p in L] == [(501, 1, "python.exe"), (502, 501, "colmap.exe")], L
    assert L[0]["desde"] == "2026-12-05T09:03:07" and "splat_runner.py colmap --grupo projetos" in L[0]["cmd"]
    p = solto([sys.executable, "-c", "import time; time.sleep(60)"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert vivo(p.pid) and any(x["pid"] == p.pid and x["nome"] == "python.exe" for x in processos())
    encerra(p.pid)
    p.wait(10)
    assert not vivo(p.pid) and not vivo(0)
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        a = trava(t + "/x.lock")
        assert a and not trava(t + "/x.lock")
        a.close()
        b = trava(t + "/x.lock")
        assert b
        b.close()
    print("plataforma ok")
