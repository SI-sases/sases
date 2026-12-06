import os
import sqlite3
from core.bootstrap import create_app

app = create_app()
c = sqlite3.connect(os.environ["SASES_DB_PATH"])
tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%credit%'")]
c.close()
print("routes", len(app.routes))
print("credit_tables", tables)
