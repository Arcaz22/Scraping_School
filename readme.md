# Scraper Sekolah Swasta Indonesia (DKI Jakarta)

Pipeline Python untuk mengambil daftar **sekolah swasta** dari portal resmi
[Kemendikdasmen Data Referensi](https://referensi.data.kemendikdasmen.go.id/pendidikan/dikdas),
menyimpannya ke file **Excel (.xlsx)**, dan menjaga struktur data tetap rapi dengan folder cache, interim CSV, dan output final.

## 📂 Struktur Folder
```
├─ README.md
├─ requirements.txt
├─ .env.example
├─ data/
│ ├─ raw_html/ # cache HTML mentah hasil fetch
│ ├─ interim_csv/ # hasil parsing per halaman (sementara)
│ └─ processed/ # hasil akhir (Excel .xlsx)
├─ logs/
│ └─ app.log # log scraping
└─ src/
├─ main.py # entrypoint CLI
├─ config.py # konfigurasi dasar (BASE_URL, headers, rate limit)
├─ utils/ # helper: logging, sleep, IO
├─ scraper/ # fungsi scraping (fetch, discover, parse)
└─ pipeline/ # orkestrasi scraping + export Excel
```

## 🛠️ Config
1. Depedencies
    ```sh
    pip install -r requirements.txt
    ```
2. Environtment
    ```sh
    USER_AGENT=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36 Edg/120.0.0.0
    RATE_MIN=0.7
    RATE_MAX=1.6
    ```

## 🚀 Run Bot
1. Scraping 1 data
    ```sh
    python3 -m main --prov "D.K.I. Jakarta"
    ```
1. scraping phone on gmaps
    ```sh
    python -m main --prov "D.K.I. Jakarta" --export-only --enrich-phone --deep-detail --skip-not-found
    ```
2. another export(merging scraping)
    ```sh
    python3 -m main --export-only
    ```
