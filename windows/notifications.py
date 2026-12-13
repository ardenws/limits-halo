"""Read only toast arrival metadata from the local Windows notification store.

The Windows notification listener API requires a packaged app capability. This
small optional adapter never reads notification payloads or changes the store.
"""
import os
from pathlib import Path
import sqlite3
from contextlib import closing

CODEX_TOASTS = "OpenAI.Codex\\_%!App"
CLAUDE_TOASTS = "Claude\\_%!Claude"


def notification_db_path():
    return Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "Windows" / "Notifications" / "wpndatabase.db"


class NotificationWatcher:
    """Report toasts from one app (an MSIX PrimaryId pattern) that arrive after the first check."""

    def __init__(self, pattern, path=None):
        self.pattern = pattern
        self.path = Path(path) if path is not None else notification_db_path()
        self.reset()

    def reset(self):
        """Treat whatever is in the store at the next check as already seen."""
        self.ready = False
        self.last_arrival = None
        self.has_toasts = False

    def check(self):
        """Return true only for a toast newer than the first observation."""
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            row = db.execute("""
                SELECT MAX(n.ArrivalTime)
                FROM Notification AS n
                JOIN NotificationHandler AS h ON h.RecordId = n.HandlerId
                WHERE n.Type = 'toast'
                  AND h.PrimaryId LIKE ? ESCAPE '\\'
            """, (self.pattern,)).fetchone()
        latest = row[0]
        self.has_toasts = latest is not None
        if not self.ready:
            # An empty store is a baseline too; the first later toast is new.
            self.ready = True
            self.last_arrival = latest
            return False
        if latest is None:
            return False
        if self.last_arrival is None or latest > self.last_arrival:
            self.last_arrival = latest
            return True
        if latest < self.last_arrival:
            self.last_arrival = latest
        return False


class CodexNotificationWatcher(NotificationWatcher):
    def __init__(self, path=None):
        super().__init__(CODEX_TOASTS, path)


class ClaudeNotificationWatcher(NotificationWatcher):
    def __init__(self, path=None):
        super().__init__(CLAUDE_TOASTS, path)
