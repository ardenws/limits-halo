# LimitsHalo

[English](README.md) / [Türkçe](README.tr.md)

**Keep your Codex usage limits visible on the Windows taskbar.**

LimitsHalo shows your remaining **5-hour and weekly Codex limits** directly on the taskbar, so you don't need to open Codex or manually check your usage.

It uses your existing signed-in Codex Desktop session locally. **No API key is required.**

## Screenshots

![Normal widget and settings](docs/screenshots/settings-normal.png)
![Compact widget and settings](docs/screenshots/settings-compact.png)
![Turkish taskbar widget](docs/screenshots/widget-turkish.png)

## Download

Download the latest Windows installer from [GitHub Releases](https://github.com/ardenws/limits-halo/releases).

> The installer is currently unsigned, so Windows SmartScreen may display a warning.

## How to use

- Your 5-hour and weekly limits are shown directly on the Windows taskbar: the limit name, its percentage, a bar, and when it resets. Limits your account does not report (for example a 5-hour window) are left out.
- When Claude limit data is available (see [Claude Code](#claude-code)), a second row appears under the Codex row with the Claude emblem. Equal limits line up in the same column; a faint “—” marks a limit one app reports and the other does not.
- Click the Codex emblem to open, focus, or minimize Codex. The Claude emblem on the second row does the same for Claude Desktop.
- **↻** marks the reset value: time left, or the day and time, depending on Settings → **Reset**. Hover over the widget for the full text, for example `WEEK 89% left · resets 6d 0h`, and the time of the last Claude update.
- Settings → **Show limit as** switches between **Remaining** and **Used so far**. In “used” mode each percentage carries a small “used” tag and the bar fills up instead of draining; its colour still warns when little is left.
- The widget takes only as much taskbar space as its content needs, up to `width` in `config.json`. When space is short it drops the ↻ icon first, then the bars, then the reset values, and only then shrinks the text.
- A new Codex notification makes the logo pulse three times, then keeps a quiet halo until you look at Codex or dismiss the notification. Settings → Alert color (Codex) → **No notifications** turns it off. LimitsHalo plays no sound.
- Open the tray menu to access **Settings**, refresh usage, manage startup behavior, or quit LimitsHalo.
- Settings are stored locally on your computer.
- In Settings, set **Taskbar** to **Light** for dark text, lines, and bars on a light taskbar, or **Dark** for the original appearance. This is a manual choice and is saved immediately. This setting is available in the current source code; the published `v0.1.0-beta` installer does not include it yet.

## Requirements

- Windows 11 (verified); Windows 10 has not been verified
- Codex Desktop installed and signed in

## Run from source

Python 3.10 or newer is required.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

On first run, `config.example.json` is copied to the local, ignored `config.json` if it does not exist. Run `main.py --quit` to close the widget. For development, `--mock` and `--test` show visibly marked example data; `--test` also lets you cycle sample percentages with a right-click.

## Settings

Right-click the tray icon and choose Settings, or open LimitsHalo Settings from Start. The separate window sends changes to the running widgets immediately.

## Claude Code

LimitsHalo also reads Claude limits from `~/.claude/mods/limit/latest.json` (written by a Claude desktop mod after each response) and `~/.claude/session-board/limits.json` if available; the newest source wins. It never runs Claude itself. Expired data is labeled “No current data”. The following optional bridge can be used when the file is missing or no longer updated.

Run `python providers/claude.py --enable` with Python 3.10+ from this checkout. If you already have a custom status line, it is left untouched and the command stops; add the bridge manually in that case. Restart Claude Code. When its [status line](https://code.claude.com/docs/en/statusline) reports limits after a response, a second row appears within ten seconds. Run `python providers/claude.py --disable` before moving this checkout; it also deletes the stored Claude data. The second row goes away by itself when Claude data has not been updated for a week.

Only used percentages and reset timestamps are stored in `%LOCALAPPDATA%\LimitsHalo\claude-limits.json`. Claude values reflect the last report. Hover for its timestamp. Expired windows disappear. Both rows share the selected time windows.

## Known limitations

- Each display needs a visible horizontal Windows taskbar with free space on the left.
- Windows 10 and multi-monitor behavior have not been fully verified.
- LimitsHalo only displays limits provided by Codex and Claude Code; it does not estimate missing usage data.
- Notification animation depends on Windows' local notification data.

## License

LimitsHalo source code is licensed under the [Apache License 2.0](LICENSE). Copyright (c) 2026 Arden Works; see [NOTICE](NOTICE).

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for third-party components and trademarks.

LimitsHalo is an independent project and is not affiliated with or endorsed by OpenAI or Anthropic.
