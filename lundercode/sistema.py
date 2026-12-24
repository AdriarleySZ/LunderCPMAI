"""Números do computador para os medidores do HUD (CPU, memória, disco, bateria).

Usa o psutil se estiver instalado; sem ele, usa o que dá com a biblioteca padrão (Linux: /proc, Windows: ctypes).
Sem nada disponível, o campo vem None e a tela mostra um traço.
"""

import ctypes
import os
import shutil
import threading
import time
from pathlib import Path

try:
    import psutil
except Exception:   # sem psutil: segue com o básico
    psutil = None

EH_WINDOWS = os.name == "nt"
_trava = threading.Lock()
_ant = {"idle": None, "total": None}


def _cpu_amostra() -> tuple[int, int] | None:
    """(tempo ocioso, tempo total) acumulados; a porcentagem sai da diferença entre duas leituras."""
    try:
        if EH_WINDOWS:
            class FT(ctypes.Structure):
                _fields_ = [("lo", ctypes.c_uint32), ("hi", ctypes.c_uint32)]
            i, k, u = FT(), FT(), FT()
            if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u)):
                return None
            v = lambda f: (f.hi << 32) | f.lo   # noqa: E731
            return v(i), v(k) + v(u)             # no Windows o tempo "kernel" já inclui o ocioso
        with open("/proc/stat", encoding="utf-8") as f:
            n = [int(x) for x in f.readline().split()[1:]]
        return n[3] + (n[4] if len(n) > 4 else 0), sum(n[:8])
    except Exception:
        return None


def _cpu() -> float | None:
    if psutil:
        try:
            return float(psutil.cpu_percent(interval=None))
        except Exception:
            pass
    a = _cpu_amostra()
    if not a:
        try:
            return min(100.0, os.getloadavg()[0] * 100 / (os.cpu_count() or 1))
        except (OSError, AttributeError):
            return None
    with _trava:
        ia, ta = _ant["idle"], _ant["total"]
        _ant["idle"], _ant["total"] = a
    if ia is None or a[1] <= ta:
        return None
    return max(0.0, min(100.0, 100.0 * (1 - (a[0] - ia) / (a[1] - ta))))


def _ram() -> tuple[float | None, int | None]:
    if psutil:
        try:
            m = psutil.virtual_memory()
            return float(m.percent), int(m.total)
        except Exception:
            pass
    try:
        if EH_WINDOWS:
            class MS(ctypes.Structure):
                _fields_ = [("tam", ctypes.c_uint32), ("carga", ctypes.c_uint32), ("total", ctypes.c_uint64), ("livre", ctypes.c_uint64),
                            ("pt", ctypes.c_uint64), ("pl", ctypes.c_uint64), ("vt", ctypes.c_uint64), ("vl", ctypes.c_uint64), ("ex", ctypes.c_uint64)]
            m = MS(); m.tam = ctypes.sizeof(MS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return float(m.carga), int(m.total)
        info = {}
        with open("/proc/meminfo", encoding="utf-8") as f:
            for linha in f:
                k, _, v = linha.partition(":")
                info[k] = int(v.split()[0]) * 1024
        return 100.0 * (1 - info["MemAvailable"] / info["MemTotal"]), info["MemTotal"]
    except Exception:
        return None, None


def _bateria() -> tuple[float | None, bool | None]:
    if psutil:
        try:
            b = psutil.sensors_battery()
            if b:
                return float(b.percent), bool(b.power_plugged)
        except Exception:
            pass
    try:
        for p in Path("/sys/class/power_supply").glob("BAT*"):
            return float((p / "capacity").read_text().strip()), (p / "status").read_text().strip() in ("Charging", "Full")
    except Exception:
        pass
    return None, None


def _ligado_ha() -> int | None:
    try:
        if psutil:
            return int(time.time() - psutil.boot_time())
        if EH_WINDOWS:
            return int(ctypes.windll.kernel32.GetTickCount64() / 1000)
        with open("/proc/uptime", encoding="utf-8") as f:
            return int(float(f.read().split()[0]))
    except Exception:
        return None


def ler() -> dict:
    ram, total = _ram()
    bat, ligado = _bateria()
    try:
        d = shutil.disk_usage(Path.home().anchor or "/")
        disco = 100.0 * d.used / d.total
    except Exception:
        disco = None
    arred = lambda x: None if x is None else round(x, 1)   # noqa: E731
    return {"cpu": arred(_cpu()), "ram": arred(ram), "ram_total": total, "disco": arred(disco), "bateria": arred(bat),
            "na_tomada": ligado, "nucleos": os.cpu_count(), "ligado_ha": _ligado_ha(), "t": time.time()}


_rede_ant: dict = {}
_cache_proc: dict = {}


def _rede() -> dict | None:
    """Velocidade da rede em bytes/s (diferença entre duas leituras)."""
    if not psutil:
        return None
    try:
        c = psutil.net_io_counters()
        agora = time.time()
        ant = _rede_ant.get("v")
        _rede_ant["v"] = (agora, c.bytes_recv, c.bytes_sent)
        if not ant or agora <= ant[0]:
            return {"baixa": 0, "sobe": 0}
        dt = agora - ant[0]
        return {"baixa": max(0, int((c.bytes_recv - ant[1]) / dt)), "sobe": max(0, int((c.bytes_sent - ant[2]) / dt))}
    except Exception:
        return None


def _processos(maximo: int = 5) -> dict:
    """Os mais pesados em CPU, mais a soma da própria LunderCode (para ver quanto ela está custando)."""
    if not psutil:
        return {"top": [], "lundercode": None}
    n_cpu = os.cpu_count() or 1
    lista = []
    try:
        for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info"]):
            try:
                i = p.info
                nome = str(i.get("name") or "?")
                if nome.lower() in ("system idle process", "idle"):
                    continue
                cpu = float(i.get("cpu_percent") or 0.0) / n_cpu      # % do computador inteiro, como o Gerenciador de Tarefas
                ram = int(getattr(i.get("memory_info"), "rss", 0) or 0)
                lista.append({"nome": nome[:40], "cpu": round(cpu, 1), "ram": ram})
            except (psutil.Error, OSError):
                continue
    except Exception:
        return {"top": [], "lundercode": None}
    lista.sort(key=lambda x: (x["cpu"], x["ram"]), reverse=True)
    topo, vistos = [], set()
    for x in lista:                    # junta processos com o mesmo nome (ex.: chrome tem dezenas)
        if x["nome"] in vistos:
            continue
        vistos.add(x["nome"])
        mesmos = [y for y in lista if y["nome"] == x["nome"]]
        topo.append({"nome": x["nome"], "cpu": round(sum(y["cpu"] for y in mesmos), 1), "ram": sum(y["ram"] for y in mesmos), "n": len(mesmos)})
    topo.sort(key=lambda x: (x["cpu"], x["ram"]), reverse=True)
    try:
        eu = psutil.Process()
        filhos = [eu] + eu.children(recursive=True)
        e_cpu = sum(c.cpu_percent(interval=None) for c in filhos if c.is_running()) / n_cpu
        e_ram = sum(c.memory_info().rss for c in filhos if c.is_running())
        lundercode = {"cpu": round(e_cpu, 1), "ram": int(e_ram)}
    except (psutil.Error, OSError):
        lundercode = None
    return {"top": topo[:maximo], "lundercode": lundercode}


def _temperatura() -> float | None:
    if not psutil or not hasattr(psutil, "sensors_temperatures"):
        return None
    try:
        for lista in (psutil.sensors_temperatures() or {}).values():
            for t in lista:
                if t.current and 10 < t.current < 120:
                    return round(float(t.current), 0)
    except Exception:
        pass
    return None


def ler_detalhado() -> dict:
    """ler() + rede, processos mais pesados, uso da IA e memória em bytes (painel lateral do chat)."""
    r = ler()
    d = {}
    try:
        u = shutil.disk_usage(Path.home().anchor or "/")
        d = {"disco_total": u.total, "disco_livre": u.free}
    except Exception:
        pass
    if r.get("ram") is not None and r.get("ram_total"):
        r["ram_usada"] = int(r["ram_total"] * r["ram"] / 100)
    r.update(d)
    r["rede"] = _rede()
    r["temperatura"] = _temperatura()
    agora = time.time()
    if agora - _cache_proc.get("t", 0) > 2.5:       # varrer todos os processos custa; várias abas não repetem a varredura
        _cache_proc.update(t=agora, v=_processos())
    r.update(_cache_proc["v"])
    return r


_cpu()   # a primeira leitura só serve de ponto de partida
