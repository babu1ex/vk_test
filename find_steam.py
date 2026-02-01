from pathlib import Path
import winreg
import re
import time

rate_re = re.compile(r"Current download rate:\s*([0-9]+(?:\.[0-9]+)?)\s*([KMG]?bps)", re.I)

def find_logs_folder():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as reg_key:
            steam_path, _ = winreg.QueryValueEx(reg_key, "SteamPath")
            steam_path = Path(steam_path)
            if steam_path.exists():
                print('Нашел путь в реестре')
            else:
                user_path = input("Введи путь ручками:")
                steam_path = Path(user_path)
    except:
        print("Ошибка поиска пути")
        pass
    log_path = steam_path / "logs" / "content_log.txt"
    return log_path



def get_download_rate(log_path: Path):
    if not log_path.exists():
        return None

    last = None
    with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            m = rate_re.search(line)
            if m:
                last = f"{m.group(1)} {m.group(2)}"
    return last


def main():
    log_path = find_logs_folder()
    print("Log:", log_path)

    for i in range(6):
        rate = get_download_rate(log_path)
        t = time.strftime("%H:%M:%S")

        if rate:
            print(f"[{t}] Current download rate: {rate}")
        else:
            print(f"[{t}] rate not found")

        if i < 5:
            time.sleep(60)

if __name__ == "__main__":
    main()
