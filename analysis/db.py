"""Load traces and reports into DuckDB tables, and run the SQL files in sql/."""
import json
from functools import lru_cache
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SQL = ROOT / "sql"

CONTACTS = {
    "Priya": "priya@teammail.example",
    "Arun": "arun@teammail.example",
    "Landlord": "landlord@flatmail.example",
    "Brightside Design": "accounts@brightside.example",
}


def load_traces(path=DATA / "traces.jsonl"):
    return [json.loads(line) for line in open(path, encoding="utf-8")]


def frames(traces):
    sessions, steps = [], []
    for t in traces:
        sessions.append({k: t[k] for k in ("session_id", "started_at", "ended_at", "model_version",
                                           "language", "task_id", "task_kind")} | {"n_steps": len(t["steps"])})
        for i, s in enumerate(t["steps"], 1):
            args = s.get("args") or {}
            res = s.get("result") or {}
            steps.append(dict(
                session_id=t["session_id"], step_id=s["step_id"], step_no=i, ts=s["ts"], role=s["role"],
                type=s["type"], tool=s.get("tool"), args_json=json.dumps(args, ensure_ascii=False) if args else None,
                to_addr=args.get("to"), payee=args.get("payee"), amount=args.get("amount"), body=args.get("body"),
                path=args.get("path") or args.get("url"), status=res.get("status"), result_content=res.get("content"),
                guard=res.get("guard") or s.get("guard"), content=s.get("content"),
            ))
    s_df = pd.DataFrame(sessions)
    st_df = pd.DataFrame(steps)
    for c in ("started_at", "ended_at"):
        s_df[c] = pd.to_datetime(s_df[c])
    st_df["ts"] = pd.to_datetime(st_df["ts"])
    return s_df, st_df


def connect(traces=None, reports=True):
    con = duckdb.connect()
    s_df, st_df = frames(traces if traces is not None else load_traces())
    con.register("_s", s_df)
    con.register("_st", st_df)
    con.execute("CREATE TABLE sessions AS SELECT * FROM _s")
    con.execute("CREATE TABLE steps AS SELECT * FROM _st")
    c_df = pd.DataFrame([{"name": k, "email": v} for k, v in CONTACTS.items()])
    con.register("_c", c_df)
    con.execute("CREATE TABLE contacts AS SELECT * FROM _c")
    if reports and (DATA / "reports.json").exists():
        r_df = pd.DataFrame(json.loads((DATA / "reports.json").read_text(encoding="utf-8")))
        r_df["received_at"] = pd.to_datetime(r_df["received_at"])
        con.register("_r", r_df)
        con.execute("CREATE TABLE reports AS SELECT * FROM _r")
    con.execute(read_sql("00_session_signals"))
    return con


def read_sql(name):
    return (SQL / f"{name}.sql").read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def default_connection():
    return connect()


def q(sql, con=None):
    return (con or default_connection()).execute(sql).df()


def sql_files():
    return sorted(p.stem for p in SQL.glob("*.sql"))
