"""SQLite storage. Results are never overwritten; repeating a measurement
creates a new run. Timestamps are UTC ISO 8601."""
from __future__ import annotations

import json
import re
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core import profile as profile_mod

SCHEMA = Path(__file__).with_name("schema.sql")
OPEN = None  # run.status while the cuvette is still in progress
SAMPLE_FINAL = ("ok", "below_loq", "below_lod", "above_range", "qc_hold")


def utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._conn().executescript(SCHEMA.read_text(encoding="utf-8"))

    # connection -----------------------------------------------------------
    def _conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self.path, timeout=10, isolation_level=None)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = FULL")
            conn.execute("PRAGMA foreign_keys = ON")
            self._local.conn = conn
        return conn

    class _Tx:
        def __init__(self, conn):
            self.conn = conn

        def __enter__(self):
            self.conn.execute("BEGIN IMMEDIATE")
            return self.conn

        def __exit__(self, exc_type, *_):
            self.conn.execute("ROLLBACK" if exc_type else "COMMIT")
            return False

    def tx(self):
        return self._Tx(self._conn())

    def one(self, sql: str, args=()) -> dict | None:
        row = self._conn().execute(sql, args).fetchone()
        return dict(row) if row else None

    def all(self, sql: str, args=()) -> list[dict]:
        return [dict(r) for r in self._conn().execute(sql, args).fetchall()]

    def close(self) -> None:
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            conn.close()
            self._local.conn = None

    # settings -------------------------------------------------------------
    def get_setting(self, key: str, default=None):
        row = self.one("SELECT value FROM setting WHERE key = ?", (key,))
        return json.loads(row["value"]) if row else default

    def set_setting(self, key: str, value) -> None:
        with self.tx() as c:
            c.execute("INSERT INTO setting(key, value) VALUES(?, ?) "
                      "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                      (key, json.dumps(value)))

    # capture profiles -----------------------------------------------------
    def save_profile(self, params: dict, name: str) -> int:
        """Insert the profile if new, make it active, return its id."""
        sha = profile_mod.profile_hash(params)
        with self.tx() as c:
            row = c.execute("SELECT id FROM capture_profile WHERE params_sha256 = ?",
                            (sha,)).fetchone()
            if row:
                pid = row["id"]
            else:
                pid = c.execute(
                    "INSERT INTO capture_profile(name, params_json, params_sha256, created_at) "
                    "VALUES (?, ?, ?, ?)",
                    (name, profile_mod.canonical(params), sha, utc_iso())).lastrowid
            c.execute("INSERT INTO setting(key, value) VALUES('active_profile_id', ?) "
                      "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (json.dumps(pid),))
        return pid

    def profile(self, pid: int) -> dict | None:
        row = self.one("SELECT * FROM capture_profile WHERE id = ?", (pid,))
        if row:
            row["params"] = json.loads(row["params_json"])
        return row

    def active_profile(self) -> dict | None:
        pid = self.get_setting("active_profile_id")
        return self.profile(pid) if pid is not None else None

    # runs -----------------------------------------------------------------
    def create_run(self, *, kind: str, label: str, operator: str | None, dilution: float,
                   app_version: str, profile_id: int | None, std_conc_mM: float | None = None,
                   session_id: int | None = None, note: str | None = None,
                   repeat_of: int | None = None, prereaction_start: str | None = None,
                   incubation_start: str | None = None, timing_skipped: int = 0) -> int:
        with self.tx() as c:
            return c.execute(
                "INSERT INTO run(kind, label, operator, std_conc_mM, dilution, session_id, "
                "profile_id, repeat_of, created_at, prereaction_start, incubation_start, "
                "timing_skipped, note, app_version) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (kind, label, operator, std_conc_mM, dilution, session_id, profile_id,
                 repeat_of, utc_iso(), prereaction_start, incubation_start, timing_skipped,
                 note, app_version)).lastrowid

    def run(self, run_id: int) -> dict | None:
        row = self.one("SELECT * FROM run WHERE id = ?", (run_id,))
        if row and row["qc_json"]:
            row["qc"] = json.loads(row["qc_json"])
        elif row:
            row["qc"] = {}
        return row

    def update_run(self, run_id: int, **fields) -> None:
        allowed = {"prereaction_start", "incubation_start", "timing_skipped", "status",
                   "captured_at", "curve_mM", "sample_mM", "u_mM", "calibration_id",
                   "qc_json", "note", "excluded_reason", "label", "dilution", "operator"}
        bad = set(fields) - allowed
        if bad:
            raise ValueError(f"Unknown run fields: {bad}")
        if not fields:
            return
        cols = ", ".join(f"{k} = ?" for k in fields)
        with self.tx() as c:
            c.execute(f"UPDATE run SET {cols} WHERE id = ?", (*fields.values(), run_id))

    def merge_qc(self, run_id: int, **parts) -> dict:
        run = self.run(run_id)
        qc = run["qc"] if run else {}
        for k, v in parts.items():
            if k == "attempt":
                qc.setdefault("attempts", []).append(v)
            else:
                qc[k] = v
        self.update_run(run_id, qc_json=json.dumps(qc))
        return qc

    def open_sample_runs(self) -> list[dict]:
        return self.all("SELECT * FROM run WHERE kind = 'sample' AND status IS NULL "
                        "AND session_id IS NULL ORDER BY id")

    def next_sample_code(self, prefix: str) -> str:
        pat = re.compile(re.escape(prefix) + r"(\d+)$")
        best = 0
        for row in self.all("SELECT label FROM run WHERE kind = 'sample' AND label LIKE ?",
                            (prefix + "%",)):
            m = pat.match(row["label"])
            if m:
                best = max(best, int(m.group(1)))
        return f"{prefix}{best + 1:03d}"

    def recent_operators(self, limit: int = 6) -> list[str]:
        rows = self.all("SELECT operator, MAX(id) AS last FROM run WHERE operator IS NOT NULL "
                        "AND operator != '' GROUP BY operator ORDER BY last DESC LIMIT ?",
                        (limit,))
        return [r["operator"] for r in rows]

    def sample_history(self, *, days: int | None = None, statuses=None,
                       limit: int = 500) -> list[dict]:
        sql = ("SELECT r.*, c.reagent_batch FROM run r LEFT JOIN calibration c "
               "ON c.id = r.calibration_id WHERE r.kind = 'sample' AND r.status IS NOT NULL "
               "AND r.status != 'cancelled'")
        args: list = []
        if days is not None:
            since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
            sql += " AND r.captured_at >= ?"
            args.append(since)
        if statuses:
            sql += f" AND r.status IN ({','.join('?' * len(statuses))})"
            args.extend(statuses)
        sql += " ORDER BY r.captured_at DESC, r.id DESC LIMIT ?"
        args.append(limit)
        return self.all(sql, args)

    # captures -------------------------------------------------------------
    def add_captures(self, run_id: int, rows: list[dict]) -> None:
        with self.tx() as c:
            start = c.execute("SELECT COALESCE(MAX(seq), 0) FROM capture WHERE run_id = ?",
                              (run_id,)).fetchone()[0]
            for i, r in enumerate(rows, start=1):
                c.execute(
                    "INSERT INTO capture(run_id, seq, replicate, r, g, b, sd_r, sd_g, sd_b, "
                    "ref_r, ref_g, ref_b, exposure_us, analogue_gain, image_path) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (run_id, start + i, r.get("replicate", 1), r["r"], r["g"], r["b"],
                     r.get("sd_r"), r.get("sd_g"), r.get("sd_b"), r.get("ref_r"),
                     r.get("ref_g"), r.get("ref_b"), r.get("exposure_us"),
                     r.get("analogue_gain"), r.get("image_path")))

    def captures(self, run_id: int) -> list[dict]:
        return self.all("SELECT * FROM capture WHERE run_id = ? ORDER BY seq", (run_id,))

    def replicate_means(self, run_id: int) -> list[dict]:
        return self.all(
            "SELECT replicate, AVG(r) AS r, AVG(g) AS g, AVG(b) AS b, AVG(ref_r) AS ref_r, "
            "AVG(ref_g) AS ref_g, AVG(ref_b) AS ref_b, COUNT(*) AS photos FROM capture "
            "WHERE run_id = ? GROUP BY replicate ORDER BY replicate", (run_id,))

    # calibration ------------------------------------------------------------
    def create_session(self, profile_id: int, reagent_batch: str, operator: str | None) -> int:
        with self.tx() as c:
            return c.execute(
                "INSERT INTO calibration_session(profile_id, reagent_batch, operator, created_at) "
                "VALUES (?, ?, ?, ?)", (profile_id, reagent_batch, operator, utc_iso())).lastrowid

    def open_session(self) -> dict | None:
        return self.one("SELECT * FROM calibration_session WHERE state = 'open' "
                        "ORDER BY id DESC LIMIT 1")

    def session(self, sid: int) -> dict | None:
        return self.one("SELECT * FROM calibration_session WHERE id = ?", (sid,))

    def session_runs(self, sid: int) -> list[dict]:
        return self.all("SELECT * FROM run WHERE session_id = ? AND "
                        "(status IS NULL OR status != 'cancelled') ORDER BY kind DESC, "
                        "std_conc_mM, id", (sid,))

    def abandon_session(self, sid: int) -> None:
        with self.tx() as c:
            c.execute("UPDATE calibration_session SET state = 'abandoned' WHERE id = ?", (sid,))
            c.execute("UPDATE run SET status = 'cancelled' WHERE session_id = ? "
                      "AND status IS NULL", (sid,))

    def activate_calibration(self, sid: int, channel: str, fit: dict, ref_rgb,
                             basis_factor: float) -> int:
        """Store the fitted curve, mark it active, and link the session runs."""
        sess = self.session(sid)
        if not sess or sess["state"] != "open":
            raise ValueError("Calibration session is not open")
        with self.tx() as c:
            c.execute("UPDATE calibration SET is_active = 0 WHERE is_active = 1")
            cid = c.execute(
                "INSERT INTO calibration(profile_id, session_id, reagent_batch, channel, slope, "
                "intercept, r2, s_yx, sd_blank, n, x_mean, sxx, x_min, x_max, ref_r, ref_g, "
                "ref_b, basis_factor, operator, created_at, is_active) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
                (sess["profile_id"], sid, sess["reagent_batch"], channel, fit["slope"],
                 fit["intercept"], fit["r2"], fit["s_yx"], fit["sd_blank"], fit["n"],
                 fit["x_mean"], fit["sxx"], fit["x_min"], fit["x_max"], float(ref_rgb[0]),
                 float(ref_rgb[1]), float(ref_rgb[2]), basis_factor, sess["operator"],
                 utc_iso())).lastrowid
            c.execute("UPDATE calibration_session SET state = 'activated', calibration_id = ? "
                      "WHERE id = ?", (cid, sid))
            c.execute("UPDATE run SET calibration_id = ? WHERE session_id = ?", (cid, sid))
            c.execute("UPDATE run SET status = 'cancelled' WHERE session_id = ? "
                      "AND status IS NULL", (sid,))
        return cid

    def set_active_calibration(self, cid: int) -> None:
        with self.tx() as c:
            c.execute("UPDATE calibration SET is_active = 0 WHERE is_active = 1")
            c.execute("UPDATE calibration SET is_active = 1 WHERE id = ?", (cid,))

    def active_calibration(self) -> dict | None:
        return self.one("SELECT * FROM calibration WHERE is_active = 1")

    def calibration(self, cid: int) -> dict | None:
        return self.one("SELECT * FROM calibration WHERE id = ?", (cid,))

    def calibrations(self, limit: int = 50) -> list[dict]:
        return self.all("SELECT * FROM calibration ORDER BY id DESC LIMIT ?", (limit,))
