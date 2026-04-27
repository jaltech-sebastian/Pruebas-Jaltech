import urllib.request
import urllib.error
import socket
import time
import logging
import signal
import sys
import os
import json
from datetime import datetime


# ─────────────────────────────────────────────
# RUTA BASE: funciona tanto en .py como en .exe
# ─────────────────────────────────────────────
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))


CONFIG_FILE  = os.path.join(BASE_DIR, "config.json")
NOMBRE_PC    = socket.gethostname()


# ─────────────────────────────────────────────
# VALORES POR DEFECTO
# ─────────────────────────────────────────────
DEFAULTS = {
    "direccion"    : "http://10.0.0.8/sljaltech/App/Formas/Login",
    "intervalo_seg": 10,
    "timeout_seg"  : 5,
    "log_dir"      : r"S:\z-Seguimiento\wms",
    "log_prefijo"  : "ping"
}


# ─────────────────────────────────────────────
# CARGAR / CREAR config.json
# ─────────────────────────────────────────────
def cargar_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            for k, v in DEFAULTS.items():
                cfg.setdefault(k, v)
            return cfg
        except Exception as e:
            print(f"[AVISO] Error al leer config.json: {e}. Usando valores por defecto.")
    else:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(DEFAULTS, f, indent=4, ensure_ascii=False)
        print(f"[INFO] Archivo de configuración creado en: {CONFIG_FILE}")
        print("[INFO] Edítalo con cualquier editor de texto y reinicia el programa.\n")
    return DEFAULTS.copy()


cfg          = cargar_config()
DIRECCION    = cfg["direccion"]
INTERVALO    = int(cfg["intervalo_seg"])
TIMEOUT      = int(cfg["timeout_seg"])
LOG_DIR      = cfg["log_dir"]
LOG_PREFIJO  = cfg["log_prefijo"]


LOG_FILE = os.path.join(LOG_DIR, f"{LOG_PREFIJO}_{NOMBRE_PC}.txt")

os.makedirs(LOG_DIR, exist_ok=True)


# ─────────────────────────────────────────────
# LOGGING
# ─────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# MANEJO DE SEÑALES
# ─────────────────────────────────────────────
_running = True


def detener(signum=None, frame=None):
    global _running
    _running = False
    sys.exit(0)


signal.signal(signal.SIGINT,  detener)
signal.signal(signal.SIGTERM, detener)


if sys.platform == "win32":
    try:
        import win32api
        win32api.SetConsoleCtrlHandler(lambda _: detener() or True, True)
    except ImportError:
        pass


# ─────────────────────────────────────────────
# FUNCIONES
# ─────────────────────────────────────────────
def normalizar_url(direccion: str) -> str:
    if "://" not in direccion:
        direccion = "http://" + direccion
    return direccion


def ping_http(url: str, timeout: int = 5):
    start = time.time()
    try:
        req = urllib.request.urlopen(url, timeout=timeout)
        ms = round((time.time() - start) * 1000, 2)
        return req.status, ms
    except urllib.error.HTTPError as e:
        ms = round((time.time() - start) * 1000, 2)
        return e.code, ms
    except urllib.error.URLError as e:
        return None, f"URLError: {e.reason}"
    except socket.timeout:
        return None, "Timeout de conexión"
    except Exception as e:
        return None, f"Error inesperado: {e}"


def monitorear():
    global _running
    url = normalizar_url(DIRECCION)

    ultimo_estado = None
    UMBRAL_MS = 100  # ← umbral de tiempo de respuesta

    while _running:
        status, dato = ping_http(url, TIMEOUT)

        if status and status < 400:
            # Verificar si el tiempo supera el umbral
            if isinstance(dato, (int, float)) and dato > UMBRAL_MS:
                logger.warning(
                    f"[{NOMBRE_PC}] ⚠️ RESPUESTA LENTA [{status}] — {dato} ms (>{UMBRAL_MS} ms) — {url}"
                )

            if ultimo_estado == "caido":
                logger.warning(f"[{NOMBRE_PC}] 🔄 SERVICIO RESTAURADO — {url}")
            ultimo_estado = "activo"

        else:
            razon = f"HTTP {status}" if status else dato
            logger.error(f"[{NOMBRE_PC}] ❌ FALLO — {razon} — {url}")
            if ultimo_estado != "caido":
                logger.error(
                    f"[{NOMBRE_PC}] 🚨 SERVICIO CAÍDO en "
                    f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} — Razón: {razon}"
                )
            ultimo_estado = "caido"

        for _ in range(INTERVALO * 10):
            if not _running:
                break
            time.sleep(0.1)


if __name__ == "__main__":
    monitorear()