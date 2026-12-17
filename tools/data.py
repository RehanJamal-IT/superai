"""Big-data tools (DuckDB). Works on CSV / Parquet / JSON / Excel of ANY size without loading into RAM."""
import os
import re

from core.permissions import permissions
from tools.registry import tool

_con = None


def _db():
    global _con
    if _con is None:
        import duckdb
        from core.config import DATA_DIR
        _con = duckdb.connect(os.path.join(DATA_DIR, "analysis.duckdb"))
        # use the laptop's power: many threads, big memory budget, spill to D: when needed
        _con.execute(f"SET threads={os.cpu_count() or 8}")
        _con.execute("SET memory_limit='40GB'")
        _con.execute(f"SET temp_directory='{os.path.join(DATA_DIR, 'duckdb_tmp').replace(chr(92), '/')}'")
        from core.config import ROOT
        ext_dir = os.path.join(ROOT, "duckdb_ext")          # bundled in the offline installer
        if os.path.isdir(ext_dir):
            _con.execute(f"SET extension_directory='{ext_dir.replace(chr(92), '/')}'")
        try:
            _con.execute("INSTALL excel; LOAD excel;")
        except Exception:
            pass
    return _con


def _reader(path):
    ext = os.path.splitext(path)[1].lower()
    p = path.replace("\\", "/")
    if ext in (".csv", ".tsv", ".txt", ".log"):
        return f"read_csv_auto('{p}', sample_size=200000, ignore_errors=true)"
    if ext == ".parquet":
        return f"read_parquet('{p}')"
    if ext in (".json", ".jsonl", ".ndjson"):
        return f"read_json_auto('{p}')"
    if ext in (".xlsx", ".xls"):
        return f"read_xlsx('{p}')"
    raise ValueError(f"Unsupported data file type: {ext}")


def _check_sql_paths(sql):
    for lit in re.findall(r"'([^']+)'", sql):
        if re.match(r"^[A-Za-z]:[\\/]|^\\\\|^/", lit) or "." in os.path.basename(lit) and ("/" in lit or "\\" in lit):
            permissions.check_path(lit)
    if re.search(r"\b(ATTACH|INSTALL|LOAD|COPY|EXPORT)\b", sql, re.I):
        permissions.require("write_files", f"Data SQL with file side-effects: {sql[:200]}")


@tool("Understand a data file of any size: row count, columns, types, sample rows and statistics.",
      {"path": ("string", "CSV / Parquet / JSON / Excel file path")})
def data_profile(path):
    p = permissions.check_path(path)
    permissions.require("read_files", f"Analyse {path}")
    con, src = _db(), _reader(p)
    size = os.path.getsize(p) / 1024 ** 2
    cols = con.execute(f"DESCRIBE SELECT * FROM {src}").fetchall()
    count = con.execute(f"SELECT COUNT(*) FROM {src}").fetchone()[0]
    sample = con.execute(f"SELECT * FROM {src} LIMIT 5").fetchdf().to_string(max_colwidth=40)
    try:
        stats = con.execute(f"SUMMARIZE SELECT * FROM {src}").fetchdf()[
            ["column_name", "min", "max", "approx_unique", "avg", "null_percentage"]].to_string(max_colwidth=30)
    except Exception as e:
        stats = f"(stats unavailable: {e})"
    return (f"File: {path} ({size:.1f} MB) rows={count:,}\n"
            f"Columns:\n" + "\n".join(f"  {c[0]}: {c[1]}" for c in cols) +
            f"\n\nSample:\n{sample}\n\nStats:\n{stats}\n\n"
            f"Query it with query_data using FROM {src}")


@tool("Run DuckDB SQL on data files. Refer to files like: SELECT col, SUM(x) FROM 'D:/data/sales.csv' GROUP BY col. "
      "Excel: FROM read_xlsx('D:/file.xlsx'). Save results: COPY (SELECT ...) TO 'D:/out.csv'.",
      {"sql": ("string", "DuckDB SQL query"), "max_rows": ("integer", "Rows to show (default 50)")})
def query_data(sql, max_rows=50):
    _check_sql_paths(sql)
    permissions.require("read_files", f"SQL: {sql[:200]}")
    df = _db().execute(sql).fetchdf() if sql.strip().lower().startswith(("select", "with", "describe", "summarize", "from")) else None
    if df is None:
        _db().execute(sql)
        return "OK"
    n = len(df)
    return f"{n} rows\n" + df.head(int(max_rows or 50)).to_string(max_colwidth=60)


@tool("Create a chart image (PNG) from a SQL query result.",
      {"sql": ("string", "DuckDB SQL that returns x and y columns"),
       "kind": ("string", "line | bar | scatter | pie"),
       "output_path": ("string", "PNG path to save"),
       "title": ("string", "Chart title")})
def make_chart(sql, kind, output_path, title=""):
    _check_sql_paths(sql)
    out = permissions.check_path(output_path)
    permissions.require("write_files", f"Save chart {output_path}")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    df = _db().execute(sql).fetchdf()
    x, ys = df.columns[0], df.columns[1:]
    fig, ax = plt.subplots(figsize=(11, 6))
    if kind == "pie":
        ax.pie(df[ys[0]], labels=df[x], autopct="%1.1f%%")
    elif kind == "bar":
        df.plot.bar(x=x, y=list(ys), ax=ax)
    elif kind == "scatter":
        df.plot.scatter(x=x, y=ys[0], ax=ax)
    else:
        df.plot(x=x, y=list(ys), ax=ax)
    ax.set_title(title)
    fig.tight_layout()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return f"Chart saved: {output_path}"
