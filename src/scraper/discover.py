# src/scraper/discover.py
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import re

from src.config import BASE_URL
from src.scraper.client import fetch
from src.utils.throttle import polite_sleep

# Pola URL per level:
#   .../<prov_code>/1   = halaman provinsi
#   .../<kota_code>/2   = halaman kota/kab
#   .../<kec_code>/3    = halaman kecamatan (LEAF → ada tabel sekolah)
RE_PROV = re.compile(r"/pendidikan/dikdas/\d{6}/1/?$")
RE_KOTA = re.compile(r"/pendidikan/dikdas/\d{6}/2/?$")
RE_KEC  = re.compile(r"/pendidikan/dikdas/\d{6}/3/?$")

def _abs(base, href):
    return urljoin(base, href)

def _links(html: str, base: str):
    """Kembalikan pasangan (text, absolute_url) untuk semua <a href>."""
    soup = BeautifulSoup(html, "lxml")
    for a in soup.select("a[href]"):
        href = a.get("href")
        if not href:
            continue
        yield a.get_text(" ", strip=True), _abs(base, href)

def _canon(s: str) -> str:
    """
    Normalisasi teks: lowercase, buang 'prov/prov.' dan semua non-alfanumerik.
    'D.K.I. Jakarta' -> 'dkijakarta', 'Jawa Barat' -> 'jawabarat'
    """
    s = s.lower()
    s = s.replace("prov.", "").replace("prov", "")
    s = re.sub(r"[^a-z0-9]+", "", s)
    return s

def _find_province_url_by_name(province_name: str) -> str | None:
    """Cari URL halaman provinsi (level /.../1) berdasarkan teks nama provinsi di halaman utama."""
    html = fetch(BASE_URL)
    target = _canon(province_name)

    candidates = []
    for text, url in _links(html, BASE_URL):
        if not RE_PROV.search(url):
            continue
        ctext = _canon(text)
        candidates.append((ctext, url, text))

    # Prioritas: exact canonical match
    for ctext, url, _ in candidates:
        if ctext == target or ctext.endswith(target) or target.endswith(ctext):
            return url
    # Fallback: substring match
    for ctext, url, _ in candidates:
        if target in ctext:
            return url
    return None

def discover_leaf_pages_for_province(province_name: str) -> list[tuple[str, str]]:
    """
    Alur:
      1) Temukan URL provinsi (level /.../1) dari halaman utama.
      2) Dari provinsi → kumpulkan semua link kota/kab (level /.../2).
      3) Dari tiap kota/kab → kumpulkan semua link kecamatan (level /.../3).
      4) Kembalikan list [(url_leaf, key_simpan)], dimana leaf = halaman daftar sekolah.
    """
    prov_url = _find_province_url_by_name(province_name)
    if not prov_url:
        raise ValueError(f"Tidak menemukan URL provinsi untuk: {province_name}")

    # 2) Kumpulkan link kota/kab
    prov_html = fetch(prov_url)
    kota_urls = []
    for _, url in _links(prov_html, prov_url):
        if RE_KOTA.search(url):
            kota_urls.append(url)
    kota_urls = sorted(set(kota_urls))

    # 3) Dari tiap kota/kab → kumpulkan link kecamatan (leaf)
    results = []
    seen = set()
    for ku in kota_urls:
        polite_sleep()
        kh = fetch(ku)
        for _, url in _links(kh, ku):
            if RE_KEC.search(url) and url not in seen:
                # key aman untuk nama file
                key = url.replace("https://", "").replace("http://", "").replace("/", "_")
                results.append((url, key))
                seen.add(url)

    return results
