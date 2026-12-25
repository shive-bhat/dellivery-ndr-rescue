"""Delete conversations nobody answered (auto-started by the poller) so the console starts clean.
Usage on the VM:  sudo docker compose -f deploy/docker-compose.yml exec app python scripts/reset_demo.py
Judge/eval conversations and anything a customer replied to are kept."""
import sqlite3, os
p = os.environ.get("DB_PATH", "./data/app.db")
c = sqlite3.connect(p)
ids = [r[0] for r in c.execute("SELECT id FROM conversations WHERE channel='poll' AND last_in_ts IS NULL")]
for t, col in (("messages", "conv_id"), ("timeline", "conv_id"), ("conversations", "id")):
    c.executemany(f"DELETE FROM {t} WHERE {col}=?", [(i,) for i in ids])
c.commit()
print(f"removed {len(ids)} unanswered auto-started conversations")
