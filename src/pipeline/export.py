from __future__ import annotations

from datetime import datetime
from pathlib import Path
import re
from typing import Dict, List

import pandas as pd
from openpyxl.utils import get_column_letter
from slugify import slugify

from src.utils.io import load_all_province_frames, save_enriched_master
from src.utils.serpapi import SerpApiClient
from src.config import SERPAPI_KEY


def _autofit(ws) -> None:
    """Auto-fit lebar kolom untuk worksheet openpyxl."""
    for col in ws.columns:
        max_len = 0
        letter = get_column_letter(col[0].column)
        for cell in col:
            val = "" if cell.value is None else str(cell.value)
            max_len = max(max_len, len(val))
        ws.column_dimensions[letter].width = min(max_len + 2, 60)


def _cache_key_from_row(row: pd.Series) -> str:
    """
    Kunci cache stabil:
      - prioritas NPSN bila ada (npsn:XXXX)
      - fallback: nama + alamat/kelurahan dinormalisasi (nameaddr:<slug>[:64])
    """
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
    skip_not_found: bool = False,
) -> pd.DataFrame:
    """
    Enrich kolom 'phone' (dan simpan 'place_id') dengan SerpApi.
    - Hanya memproses baris df yang phone-nya masih kosong.
    - Grouping per cache_key untuk hemat request.
    - Jika skip_not_found=True, dan cache untuk key tersebut berisi phone=None & place_id=None,
      maka grup itu di-skip (tidak request lagi).
    """
    if df.empty:
        return df

    # Pastikan kolom target ada
    for col in ("phone", "place_id"):
        if col not in df.columns:
            df[col] = None

    # Normalisasi NPSN agar tidak "12345.0"
    if "npsn" in df.columns:
        df["npsn"] = df["npsn"].astype(str).str.replace(r"\.0$", "", regex=True)

    # Hanya baris yang perlu
    need = df[df["phone"].isna()].copy()
    if need.empty:
        return df

    # Kelompokkan berdasarkan cache_key
    groups: Dict[str, List[int]] = {}
    for idx, row in need.iterrows():
        key = _cache_key_from_row(row)
        groups.setdefault(key, []).append(idx)

    for key, idxs in groups.items():
        if client.used >= client.budget:
            print(f"[SerpApi] Budget exhausted at used={client.used}/{client.budget}. Remaining groups skipped.")
            break

        # Jika diminta skip_not_found, cek cache sebelumnya
        cached = client._load_cache(key)
        if skip_not_found and cached is not None:
            c_phone = cached.get("phone")
            c_pid = cached.get("place_id")
            # Pernah gagal total → skip
            if not c_phone and not c_pid:
                print(f"[SKIP NOT FOUND] {key} -> sebelumnya phone & place_id kosong. Dilewati.")
                continue
            # Jika cache sudah ada (baik kosong phone tapi pid ada, atau sudah ada phone),
            # kita pakai itu saja (hemat token)
            if c_phone is not None or c_pid is not None:
                for i in idxs:
                    df.at[i, "phone"] = c_phone
                    df.at[i, "place_id"] = c_pid
                continue

        # Ambil row wakil dari grup
        r0 = df.loc[idxs[0]]

        name = (r0.get("nama_sekolah") or "").strip()
        if not name:
            # tanpa nama, query terlalu lemah → skip grup
            print(f"[WARN] Skip group {key} karena 'nama_sekolah' kosong.")
            continue

        kel = (r0.get("kelurahan_desa") or "").strip()
        alamat = (r0.get("alamat") or "").strip()
        kota = (r0.get("kota") or r0.get("kabupaten") or "").strip()

        # Hints query
        q_kel = kel if len(kel) >= 3 else ""
        q_alamat = alamat if len(alamat) >= 5 else ""
        kel_or_alamat = q_kel or q_alamat

        # Panggil client (akan hormati cache internal & budget)
        res = client.find_phone(
            name=name,
            kelurahan=kel_or_alamat,
            kota=kota,
            location_hint=location_hint,
            deep_detail=deep_detail,
            cache_key=key,  # penting: gunakan key stabil
        )

        for i in idxs:
            df.at[i, "phone"] = res.get("phone")
            df.at[i, "place_id"] = res.get("place_id")

    return df


def export_all_provinces_to_excel(
    enrich_phone: bool = False,
    deep_detail: bool = False,
    save_enriched: bool = False,
    skip_not_found: bool = False,
):
    """
    Gabungkan seluruh CSV interim per provinsi → Excel.
    Opsi:
      - enrich_phone: cari nomor telp via SerpApi
      - deep_detail : jika perlu, ambil detail tempat untuk nomor (butuh request tambahan)
      - save_enriched: simpan master_enriched.csv per provinsi
      - skip_not_found: lewati grup yang di cache sebelumnya phone=None & place_id=None
    """
    frames = load_all_province_frames()
    if not frames:
        return None

    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = Path("data/processed") / f"sekolah_swasta_{ts}.xlsx"
    out.parent.mkdir(parents=True, exist_ok=True)

    client = SerpApiClient() if (enrich_phone and SERPAPI_KEY) else None

    with pd.ExcelWriter(out, engine="openpyxl") as writer:
        wrote_sheet = False

        for prov_slug, df in frames.items():
            if df.empty:
                continue

            # Dedup supaya hemat request
            subset_cols = [c for c in ["npsn", "nama_sekolah"] if c in df.columns]
            if subset_cols:
                df = df.drop_duplicates(subset=subset_cols, keep="first")
            else:
                df = df.drop_duplicates(keep="first")

            # Bias lokasi berdasarkan provinsi (bagus untuk akurasi)
            prov_hint = re.sub(r"[_\-]+", " ", str(prov_slug)).strip()

            if client is not None:
                df = _attach_phone_column(
                    df,
                    client,
                    deep_detail=deep_detail,
                    location_hint=prov_hint,
                    skip_not_found=skip_not_found,
                )

            # Simpan versi enriched per provinsi kalau diminta
            if save_enriched and not df.empty:
                save_enriched_master(df, prov_slug)

            # Tulis sheet
            sheet = re.sub(r"[^A-Za-z0-9_]", "_", str(prov_slug).upper())[:31] or "SHEET"
            df.to_excel(writer, index=False, sheet_name=sheet)
            ws = writer.book[sheet]
            ws.freeze_panes = "A2"
            _autofit(ws)
            wrote_sheet = True

        # Antisipasi workbook kosong (agar tidak error saat save)
        if not wrote_sheet:
            # tulis sheet kosong minimal 1
            empty_df = pd.DataFrame({"INFO": ["Tidak ada data untuk diekspor"]})
            empty_df.to_excel(writer, index=False, sheet_name="EMPTY")

    return out
