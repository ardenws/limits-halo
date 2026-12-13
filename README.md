# LimitsHalo

[English](README.md) / [Türkçe](README.tr.md)

**Keep your Codex and Claude usage limits visible on the Windows taskbar.**

LimitsHalo shows your remaining **5-hour and weekly limits for Codex and Claude** directly on the taskbar, so you don't need to open either app or manually check your usage.

It reads Codex limits from your existing signed-in Codex Desktop session and Claude limits from local files written by Claude Code (see [Claude Code](#claude-code)). Everything stays on your computer. **No API key is required.**

*Built with Claude and Codex.*

## Screenshots

![Widget styles: Halo, Capsule, Cells, Classic, side by side and used mode](docs/screenshots/widget-styles.png)
![Settings: Look](docs/screenshots/settings-appearance.png)
![Settings: Apps and limits](docs/screenshots/settings-apps.png)
![Settings: Notifications](docs/screenshots/settings-notifications.png)

## Download

Download the latest Windows installer from [GitHub Releases](https://github.com/ardenws/limits-halo/releases).

> The installer is currently unsigned, so Windows SmartScreen may display a warning.

## How to use

- Your 5-hour and weekly limits are shown directly on the Windows taskbar: the limit name, its percentage, a gauge, and when it resets. Limits your account does not report (for example a 5-hour window) are left out.
- Codex and Claude are treated the same. When Claude limit data is available (see [Claude Code](#claude-code)), Claude gets its own emblem and values next to Codex. Settings → **Apps and limits** chooses which apps are shown and which comes first.
- **Layout**: **Stacked** puts the apps on two rows, where equal limits line up in the same column; **Side by side** puts them on one row. Either can be **Normal** or **Compact**. When the taskbar is short of room, the widget gives up the ↻ icon first, then the gauges, then the reset values; side by side it also turns compact by itself, and only then is the text made smaller.
- **Style** picks the gauge: **Halo** (a glowing ring around each app emblem, the default), **Capsule** (a glass pill of glowing liquid), **Cells** (a lit cell meter, each cell 10 %) or **Classic** (a thin bar). **Colours** picks its calm colour (Ice, Level, Violet, Mono, Muted). Amber, orange and red always take over when little is left, in every palette. The animated styles shimmer for a moment about every 20 seconds; nothing moves continuously, and **Animation → Off** stops it altogether (notification blinks have their own switch).
- Click an app's emblem to open, focus, or minimize that app (Codex or Claude Desktop).
- **↻** marks the reset value: time left, or the day and time, depending on **Reset**. Hover over the widget for the full text, for example `WEEK 89% left · resets 6d 0h`, and the time of the last Claude update.
- **Show limit as** switches between **Remaining** and **Used so far**. In “used” mode each percentage carries a small tag (`84% used`, in Turkish `%84 dolu`) and the gauge fills up instead of draining; its colour still warns when little is left.
- The widget takes only as much taskbar space as its content needs, never more than `width` in `config.json` (600 by default, up to 1200; raise it to keep side-by-side apps from turning compact). **Position** places it on the left of the taskbar buttons or on the right, next to the clock (use the right on Windows 10, where the search box takes the left).
- A new Codex or Claude Desktop notification makes that app's emblem glow three times, then keeps a quiet halo with a short reminder blink every 20 seconds until you open the app or dismiss the notification. Settings → **Notifications** picks a colour for each app or turns it **Off**. LimitsHalo plays no sound.
- Open the tray menu to access **Settings**, refresh usage, manage startup behavior, or quit LimitsHalo.
- Settings are stored locally on your computer.
- In Settings, set **Taskbar** to **Light** for dark text, lines, and gauges on a light taskbar, or **Dark** for a dark one. This is a manual choice and is saved immediately.

## Requirements

- Windows 11 (verified); Windows 10 has not been verified
- Codex Desktop installed and signed in, and/or Claude Code reporting limits (see [Claude Code](#claude-code))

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

- Each display needs a visible horizontal Windows taskbar with free space on the chosen side (left or right).
- Windows 10 and multi-monitor behavior have not been fully verified.
- LimitsHalo only displays limits provided by Codex and Claude Code; it does not estimate missing usage data.
- Notification animation depends on Windows' local notification data.

## License

LimitsHalo source code is licensed under the [Apache License 2.0](LICENSE). Copyright (c) 2026 Arden Works; see [NOTICE](NOTICE).

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for third-party components and trademarks.

LimitsHalo is an independent project and is not affiliated with or endorsed by OpenAI or Anthropic.
