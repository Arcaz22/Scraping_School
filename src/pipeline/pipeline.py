import logging
from pathlib import Path
from slugify import slugify

from src.scraper.client import fetch
from src.scraper.discover import discover_leaf_pages_for_province
from src.scraper.parse import parse_swasta_rows
from src.utils.io import (
    save_html_cache, read_html_cache, html_cache_exists,
    write_csv_rows, interim_csv_exists
)
from src.utils.throttle import polite_sleep

log = logging.getLogger("app")

def _slugify_prov(name: str) -> str:
    # ringankan: "D.K.I. Jakarta" -> "dkijakarta", "Jawa Barat" -> "jawabarat"
    s = slugify(name).replace("-", "")
    return s[:16]  # pendek saja

def run_pipeline_for_province(province_name: str, force: bool = False, from_cache_only: bool = False):
    prov_slug = _slugify_prov(province_name)

    # pre-create
    Path(f"data/raw_html").mkdir(parents=True, exist_ok=True)
    Path(f"data/interim_csv/{prov_slug}").mkdir(parents=True, exist_ok=True)
    Path("data/processed").mkdir(parents=True, exist_ok=True)

    log.info("Menemukan halaman leaf untuk provinsi: %s ...", province_name)
    leaves = discover_leaf_pages_for_province(province_name)
    log.info("Ditemukan %d halaman kecamatan (leaf) untuk %s.", len(leaves), province_name)

    total_rows = 0
    for idx, (url, key) in enumerate(leaves, start=1):
        log.info("[%d/%d] %s", idx, len(leaves), url)

        # === RESUME: skip kalau CSV interim sudah ada & tidak force ===
        if not force and interim_csv_exists(key, prov_slug=prov_slug):
            log.info("Lewati (sudah ada CSV): %s", key)
            continue

        html = None

        # === PRIORITAS FROM-CACHE-ONLY ===
        if from_cache_only:
            if html_cache_exists(key):
                html = read_html_cache(key)
            else:
                log.warning("Lewati (from-cache-only & cache tidak ada): %s", key)
                continue
        else:
            # Coba fetch; kalau gagal dan ada cache → pakai cache
            try:
                html = fetch(url)
                save_html_cache(key, html)
            except Exception as e:
                log.error("Fetch gagal %s: %s", url, e)
                if html_cache_exists(key):
                    log.info("Gunakan HTML cache: %s", key)
                    html = read_html_cache(key)
                else:
                    log.warning("Lewati (tidak ada cache): %s", key)
                    polite_sleep()
                    continue

        # Parse
        rows = parse_swasta_rows(html or "")
        if rows:
            write_csv_rows(rows, name=key, prov_slug=prov_slug)
            total_rows += len(rows)
        else:
            log.warning("Tidak ada baris SWASTA di: %s", url)

        polite_sleep()

    log.info("Selesai %s. Total baris SWASTA tersimpan: %d", province_name, total_rows)
