from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
import re
import pandas as pd
from openpyxl.utils import get_column_letter
from slugify import slugify

from src.utils.serpapi import SerpApiClient
from src.config import SERPAPI_KEY


def _autofit(ws):
    for col in ws.columns:
        max_len = 0
        letter = get_column_letter(col[0].column)
        for cell in col:
            val = "" if cell.value is None else str(cell.value)
            max_len = max(max_len, len(val))
        ws.column_dimensions[letter].width = min(max_len + 2, 60)


def _cache_key_from_row(row: pd.Series) -> str:
    npsn = str(row.get("npsn") or "").strip()
    if npsn and npsn.lower() not in ("nan", "none", "null", ""):
        return f"npsn:{npsn}"
    base = f"{row.get('nama_sekolah','')} {row.get('kelurahan_desa','') or row.get('alamat','')}".strip()
    return "nameaddr:" + slugify(base).replace("-", "")[:64]


def _attach_phone_column(
    df: pd.DataFrame,
    client: SerpApiClient,
    *,
    deep_detail: bool = False,
    location_hint: str = "",
) -> pd.DataFrame:
    if df.empty:
        return df

    for col in ("phone", "place_id"):
        if col not in df.columns:
            df[col] = None

    if "npsn" in df.columns:
        df["npsn"] = df["npsn"].astype(str).str.replace(r"\.0$", "", regex=True)

    # hanya proses baris yang belum ada 'phone'
    need = df[df["phone"].isna()].copy()
    if need.empty:
        return df

    # kelompokkan berdasarkan key (hemat budget)
    groups: dict[str, list[int]] = {}
    for idx, row in need.iterrows():
        key = _cache_key_from_row(row)
        groups.setdefault(key, []).append(idx)

    for key, idxs in groups.items():
        if client.used >= client.budget:
            print(f"[SerpApi] Budget exhausted at used={client.used}/{client.budget}. Remaining groups skipped.")
            break

        r0 = df.loc[idxs[0]]

        name = (r0.get("nama_sekolah") or "").strip()
        if not name:
            continue

        kel = (r0.get("kelurahan_desa") or "").strip()
        alamat = (r0.get("alamat") or "").strip()

        # query hints
        q_kel = kel if len(kel) >= 3 else ""
        q_alamat = alamat if len(alamat) >= 5 else ""
        kota = (r0.get("kota") or r0.get("kabupaten") or "").strip()

        res = client.find_phone(
            name=name,
            kelurahan=q_kel or q_alamat,
            kota=kota,
            location_hint=location_hint,   # ⬅️ gunakan nama sheet / provinsi / wilayah
            deep_detail=deep_detail,
            cache_key=key,
        )

        for i in idxs:
            df.at[i, "phone"] = res.get("phone")
            df.at[i, "place_id"] = res.get("place_id")

    return df


def enrich_excel(input_excel: str | Path, output_excel: str | Path | None = None, deep_detail: bool = False) -> Path:
    input_excel = Path(input_excel)
    if not input_excel.exists():
        raise FileNotFoundError(input_excel)

    if output_excel is None:
        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        output_excel = input_excel.with_name(input_excel.stem + f"_enriched_{ts}.xlsx")

    output_excel = Path(output_excel)
    output_excel.parent.mkdir(parents=True, exist_ok=True)

    client = SerpApiClient() if SERPAPI_KEY else None
    xls = pd.ExcelFile(input_excel)

    with pd.ExcelWriter(output_excel, engine="openpyxl") as writer:
        for sheet in xls.sheet_names:
            df = pd.read_excel(input_excel, sheet_name=sheet)

            subset_cols = [c for c in ["npsn", "nama_sekolah"] if c in df.columns]
            if subset_cols:
                df = df.drop_duplicates(subset=subset_cols, keep="first")
            else:
                df = df.drop_duplicates(keep="first")

            # gunakan nama sheet sebagai location_hint (biasanya nama provinsi/kab)
            sheet_hint = re.sub(r"[_\-]+", " ", sheet).strip()

            if client is not None and not df.empty:
                df = _attach_phone_column(df, client, deep_detail=deep_detail, location_hint=sheet_hint)

            safe_sheet = re.sub(r"[^A-Za-z0-9_]", "_", sheet.upper())[:31]
            df.to_excel(writer, index=False, sheet_name=safe_sheet)
            ws = writer.book[safe_sheet]
            ws.freeze_panes = "A2"
            _autofit(ws)

    return output_excel


def main():
    p = argparse.ArgumentParser(description="Enrich nomor telepon dari Excel lama (SerpApi)")
    p.add_argument("--in", dest="input_excel", required=True, help="Path Excel sumber")
    p.add_argument("--out", dest="output_excel", help="Path Excel output (opsional)")
    p.add_argument("--deep-detail", action="store_true", help="Panggil detail tempat jika perlu")
    args = p.parse_args()

    out = enrich_excel(args.input_excel, args.output_excel, deep_detail=args.deep_detail)
    print(f"Enriched Excel saved: {out}")


if __name__ == "__main__":
    main()
