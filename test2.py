from pathlib import Path
import winreg
import re
import threading
import time

LIB_RE = re.compile(r'"path"\s*"([^"]+)"', re.I)
NAME_RE = re.compile(r'"\s*name\s*"\s*"([^"]+)"', re.I)

RATE_RE = re.compile(r"Current download rate:\s*([0-9]+(?:\.[0-9]+)?)\s*([KMG]?bps)", re.I)
APPID_RE = re.compile(r"\bAppID\s+(\d+)\b", re.I)
UPDATE_RE = re.compile(r"\bApp update changed\s*:\s*(.+)$", re.I)

def get_steam_root():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            p, _ = winreg.QueryValueEx(k, "SteamPath")
            p = Path(p)
            if p.exists():
                return p
    except OSError:
        pass
    p = Path(input("Введи путь к Steam: ").strip().strip('"'))
    return p if p.exists() else None

def get_content_log_path(steam_root: Path):
    return steam_root / "logs" / "content_log.txt"

def get_library_paths(steam_root: Path):
    libs = [steam_root]
    vdf = steam_root / "steamapps" / "libraryfolders.vdf"
    if vdf.exists():
        text = vdf.read_text(encoding="utf-8", errors="ignore")
        for m in LIB_RE.finditer(text):
            p = Path(m.group(1).replace("\\\\", "\\"))
            if p.exists():
                libs.append(p)

    seen = set()
    out = []
    for p in libs:
        s = str(p).lower()
        if s not in seen:
            seen.add(s)
            out.append(p)
    return out

def get_game_name(libraries, appid: int):
    for lib in libraries:
        manifest = lib / "steamapps" / f"appmanifest_{appid}.acf"
        if manifest.exists():
            txt = manifest.read_text(encoding="utf-8", errors="ignore")
            m = NAME_RE.search(txt)
            if m:
                return m.group(1)
    return None

def read_last_rate(log_path: Path):
    if not log_path.exists():
        return None
    last = None
    with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            m = RATE_RE.search(line)
            if m:
                last = (float(m.group(1)), m.group(2))
    return last

def read_last_appid(log_path: Path):
    if not log_path.exists():
        return None
    last = None
    with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            m = APPID_RE.search(line)
            if m:
                last = int(m.group(1))
    return last

def event_from_update_text(update_text: str):
    t = update_text.lower()

    if "none" in t or "suspended" in t or "paused" in t:
        return "Загрузка остановлена"

    if "stopping" in t:
        return "Остановка загрузки"

    active_words = [
        "downloading", "preallocating", "reconfiguring", "staging",
        "running update", "update required", "update started", "files missing"
    ]
    if any(w in t for w in active_words):
        return "Загрузка возобновлена"

    return None

def speed_worker(log_path: Path, libraries, stop_event: threading.Event):
    i = 0
    while i < 5 and not stop_event.is_set():
        rate = read_last_rate(log_path)
        appid = read_last_appid(log_path)

        name = None
        if appid:
            name = get_game_name(libraries, appid)

        ts = time.strftime("%H:%M:%S")

        if name:
            game_part = f" | Игра: {name}"
        elif appid:
            game_part = f" | AppID: {appid}"
        else:
            game_part = " | Игра: не удалось определить"

        if rate:
            print(f"[{ts}] Cкорость загрузки: {rate[0]:g} {rate[1]}{game_part}")
        else:
            print(f"[{ts}] Cкорость загрузки: не удалось определить{game_part}")

        i += 1
        if i < 5:
            stop_event.wait(60)

def status_worker(log_path: Path, libraries, stop_event: threading.Event):
    if not log_path.exists():
        print("content_log.txt не найден.")
        return

    current_event = None
    current_appid = None
    current_name = None

    with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
        f.seek(0, 2)

        while not stop_event.is_set():
            line = f.readline()
            if not line:
                stop_event.wait(0.2)
                continue

            m_upd = UPDATE_RE.search(line)
            if not m_upd:
                continue

            upd_text = m_upd.group(1).strip()
            ev = event_from_update_text(upd_text)
            if ev is None:
                continue

            m_app = APPID_RE.search(line)
            appid = int(m_app.group(1)) if m_app else None

            if appid and appid != current_appid:
                current_appid = appid
                current_name = get_game_name(libraries, appid) or f"appid {appid}"

            if ev != current_event:
                current_event = ev
                ts = time.strftime("%H:%M:%S")
                game = current_name or "N/A"
                print(f"[{ts}] {ev} | Игра: {game}")

def main():
    steam_root = get_steam_root()
    if not steam_root:
        print("Не удалось найти Steam.")
        return

    log_path = get_content_log_path(steam_root)
    libraries = get_library_paths(steam_root)

    print("Steam:", steam_root)
    print("Log  :", log_path)

    stop_event = threading.Event()

    t_status = threading.Thread(target=status_worker, args=(log_path, libraries, stop_event))
    t_speed = threading.Thread(target=speed_worker, args=(log_path, libraries, stop_event))

    t_status.start()
    t_speed.start()

    try:
        while t_speed.is_alive() or t_status.is_alive():
            t_speed.join(timeout=0.2)
            t_status.join(timeout=0.2)
    except KeyboardInterrupt:
        print("\nСкрипт остановлен")
        stop_event.set()
        t_speed.join(timeout=2)
        t_status.join(timeout=2)

if __name__ == "__main__":
    main()
