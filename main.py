import argparse
import os
from src.utils.logging import setup_logger
from src.pipeline.pipeline import run_pipeline_for_province
from src.pipeline.export import export_all_provinces_to_excel
from src.pipeline.enrich_from_excel import enrich_excel  # jalur alternatif: enrich dari Excel lama
from src.config import SERPAPI_KEY

def main():
    parser = argparse.ArgumentParser(description="Scraper Sekolah Swasta → Excel")
    # ===== Mode scrape (Kemendikdasmen) =====
    parser.add_argument(
        "--prov", action="append",
        help="Nama provinsi; bisa lebih dari satu. Contoh: --prov 'D.K.I. Jakarta' --prov 'Jawa Barat'"
    )
    parser.add_argument(
        "--export-only", action="store_true",
        help="Hanya gabung CSV → Excel (tanpa scraping)"
    )
    parser.add_argument(
        "--force", action="store_true",
        help="Abaikan resume; proses ulang semua URL walau CSV sudah ada"
    )
    parser.add_argument(
        "--from-cache-only", action="store_true",
        help="Jangan fetch jaringan; pakai HTML cache saja (raw_html)"
    )

    # ===== Enrichment saat export dari interim_csv =====
    parser.add_argument(
        "--enrich-phone", action="store_true",
        help="Saat export, cari nomor telepon via SerpApi dan tambahkan ke Excel"
    )
    parser.add_argument(
        "--deep-detail", action="store_true",
        help="Jika perlu, panggil detail tempat (lebih akurat; menambah request)"
    )
    parser.add_argument(
        "--save-enriched", action="store_true",
        help="Simpan master_enriched.csv per provinsi ke data/enriched/<prov>/"
    )

    # ===== Jalur alternatif: enrich langsung dari Excel lama =====
    parser.add_argument(
        "--enrich-excel-in",
        help="Path Excel sumber untuk diperkaya nomor telepon (lewati scraping & interim)"
    )
    parser.add_argument(
        "--enrich-excel-out",
        help="Path Excel output hasil enrichment (opsional)"
    )

    parser.add_argument(
        "--skip-not-found",
        action="store_true",
        help="Lewati pencarian ulang untuk sekolah yang sudah pernah gagal ditemukan (phone dan place_id null)"
    )

    args = parser.parse_args()
    log = setup_logger()

    # === Mode: Enrich langsung dari Excel lama ===
    if args.enrich_excel_in:
        if args.enrich_phone:
            log.warning("--enrich-phone diabaikan karena kamu memakai --enrich-excel-in (jalur excel→excel).")
        if not SERPAPI_KEY:
            log.warning("SERPAPI_KEY kosong. Enrichment tidak akan berjalan (akan menulis Excel apa adanya).")
        out = enrich_excel(args.enrich_excel_in, args.enrich_excel_out, deep_detail=args.deep_detail)
        log.info("Excel enriched: %s", out)
        return

    # === Mode: Scrape (buat raw_html & interim_csv) kecuali user minta export-only ===
    if not args.export_only:
        if not args.prov:
            log.error("Sebutkan --prov, mis. --prov 'D.K.I. Jakarta'")
            return
        for p in args.prov:
            run_pipeline_for_province(p, force=args.force, from_cache_only=args.from_cache_only)

    # === Mode: Export gabungan dari interim_csv → Excel (opsional enrich phone) ===
    if args.enrich_phone and not SERPAPI_KEY:
        log.warning("Kamu menyalakan --enrich-phone tetapi SERPAPI_KEY kosong. "
                    "Nomor telepon tidak akan diperkaya.")
    out = export_all_provinces_to_excel(
        enrich_phone=args.enrich_phone,
        deep_detail=args.deep_detail,
        save_enriched=args.save_enriched,
    )
    if out:
        log.info("Excel tersimpan: %s", out)
    else:
        log.warning("Tidak ada data untuk diekspor (cek data/interim_csv/).")

if __name__ == "__main__":
    main()
