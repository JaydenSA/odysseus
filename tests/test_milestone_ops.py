import os, sqlite3, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from app.ops import backup as ops

class TestBackupHelpers(unittest.TestCase):
    def test_backup_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); db=root/"main.db"; backup_dir=root/"backups"
            con=sqlite3.connect(db); con.execute("CREATE TABLE sample (value TEXT)")
            con.execute("INSERT INTO sample VALUES ('before')"); con.commit(); con.close()
            with patch.object(ops, "DB_PATH", db), patch.object(ops, "BACKUP_DIR", backup_dir):
                saved=ops.backup_database()
                con=sqlite3.connect(db); con.execute("UPDATE sample SET value='after'"); con.commit(); con.close()
                ops.restore_database(str(saved))
                con=sqlite3.connect(db)
                self.assertEqual(con.execute("SELECT value FROM sample").fetchone()[0], "before")
                con.close()
