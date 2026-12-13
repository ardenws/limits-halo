"""Claude Code status line bridge. No session text, account IDs or tokens are persisted."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile


def cache_path():
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "LimitsHalo/claude-limits.json"


def windows(data, now):
    result = {}
    for key in ("five_hour", "seven_day"):
        item = data.get(key) if isinstance(data, dict) else None
        if not isinstance(item, dict):
            continue
        used, reset = item.get("used_percentage"), item.get("resets_at")
        if (type(used) in (float, int) and 0 <= used <= 100
                and type(reset) in (float, int) and now < reset < 253402300799):
            result[key] = {"used_percentage": used, "resets_at": reset}
    return result


def atomic_save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf8") as f:
        tmp = Path(f.name)
        json.dump(data, f, ensure_ascii=False, indent=2)
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def capture(payload, path, now):
    data = payload.get("rate_limits")
    if not isinstance(data, dict):
        return ""
    limits = windows(data, now)
    atomic_save(path, limits)
    return "  ".join(f"{label} {100 - limits[key]['used_percentage']:.0f}% left"
                     for key, label in (("five_hour", "5h"), ("seven_day", "7d")) if key in limits)


def board_path():
    return Path.home() / ".claude/session-board/limits.json"


def mod_path():
    """Weekly limit shared by the Claude desktop "limit" mod after every model response."""
    return Path.home() / ".claude/mods/limit/latest.json"


def sources():
    return cache_path(), board_path(), mod_path()


def board_windows(payload, now):
    # Session board uses "rateLimits"; the limit mod writes the same entries under "limits".
    entries = payload.get("rateLimits", payload.get("limits"))
    if not isinstance(entries, list):
        return {}
    data = {}
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("kind") not in ("five_hour", "seven_day"):
            continue
        raw = entry.get("resetsAt")
        if not isinstance(raw, str):
            continue
        try:
            reset = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            continue
        if reset.tzinfo is not None:
            data[entry["kind"]] = {"used_percentage": entry.get("percentUsed"),
                                   "resets_at": reset.timestamp()}
    return windows(data, now)


def claude_available(now=None, max_age=7 * 24 * 3600):
    """A Claude source updated within the weekly window keeps the Claude row visible."""
    now = (now or datetime.now(timezone.utc)).timestamp()
    for path in sources():
        try:
            if now - path.stat().st_mtime <= max_age:
                return True
        except OSError:
            continue
    return False


def read_limits(path=None, now=None):
    from models import LimitState
    now = now or datetime.now(timezone.utc)
    if path is None:
        candidates = (read_limits(source, now) for source in sources())
        return max(filter(None, candidates), key=lambda state: state.last_updated, default=None)
    try:
        with path.open(encoding="utf8") as f:
            payload = json.load(f)
            if not isinstance(payload, dict):
                return None
            data = (board_windows(payload, now.timestamp()) if "rateLimits" in payload or "limits" in payload
                    else windows(payload, now.timestamp()))
            updated = datetime.fromtimestamp(os.fstat(f.fileno()).st_mtime, timezone.utc)
    except (OSError, ValueError, OverflowError):
        return None
    if not data:
        return None
    args = []
    for key in ("five_hour", "seven_day"):
        item = data.get(key)
        args.extend((100 - item["used_percentage"], datetime.fromtimestamp(item["resets_at"], timezone.utc))
                    if item else (None, None))
    return LimitState(*args, updated)


def configure(enable, path):
    settings = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
    command = f'"{Path(sys.executable).as_posix()}" "{Path(__file__).resolve().as_posix()}"'
    entry = {"type": "command", "command": command}
    if "statusLine" in settings and settings["statusLine"] != entry:
        raise SystemExit("Existing Claude statusLine preserved. Configure the bridge manually.")
    if enable:
        settings["statusLine"] = entry
    else:
        settings.pop("statusLine", None)
    atomic_save(path, settings)
    if not enable:
        cache_path().unlink(missing_ok=True)  # Otherwise the widget keeps an empty Claude row.


if __name__ == "__main__":
    if sys.argv[1:] in (["--enable"], ["--disable"]):
        configure(sys.argv[1] == "--enable", Path.home() / ".claude/settings.json")
    else:
        print(capture(json.load(sys.stdin), cache_path(), datetime.now(timezone.utc).timestamp()))
