from pathlib import Path
import pandas as pd

def save_html_cache(key: str, html: str):
    p = Path("data/raw_html") / f"{key}.html"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(html, encoding="utf-8")

def read_html_cache(key: str) -> str | None:
    p = Path("data/raw_html") / f"{key}.html"
    return p.read_text(encoding="utf-8") if p.exists() else None

def html_cache_exists(key: str) -> bool:
    p = Path("data/raw_html") / f"{key}.html"
    return p.exists()

def write_csv_rows(rows: list[dict], name: str, prov_slug: str = None):
    base = Path("data/interim_csv") / prov_slug if prov_slug else Path("data/interim_csv")
    base.mkdir(parents=True, exist_ok=True)
    p = base / f"{name}.csv"
    pd.DataFrame(rows).to_csv(p, index=False, encoding="utf-8")
    return p

def interim_csv_exists(name: str, prov_slug: str = None) -> bool:
    base = Path("data/interim_csv") / prov_slug if prov_slug else Path("data/interim_csv")
    return (base / f"{name}.csv").exists()

def load_all_province_frames():
    base = Path("data/interim_csv")
    frames = {}
    if not base.exists():
        return frames
    for prov_dir in base.iterdir():
        if prov_dir.is_dir():
            files = list(prov_dir.glob("*.csv"))
            if not files:
                continue
            dfs = [pd.read_csv(f) for f in files]
            if dfs:
                frames[prov_dir.name] = pd.concat(dfs, ignore_index=True)
    return frames

def save_enriched_master(df: pd.DataFrame, prov_slug: str):
    base = Path("data/enriched") / prov_slug
    base.mkdir(parents=True, exist_ok=True)
    p = base / "master_enriched.csv"
    df.to_csv(p, index=False, encoding="utf-8")
    return p
