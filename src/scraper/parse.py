from bs4 import BeautifulSoup

def parse_swasta_rows(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    table = soup.select_one("table")
    if not table:
        return []

    headers = [th.get_text(" ", strip=True).lower() for th in table.select("tr th")]
    def find_idx(names):
        for i, h in enumerate(headers):
            for n in names:
                if n in h:
                    return i
        return None

    idx_npsn   = find_idx(["npsn"])
    idx_nama   = find_idx(["nama satuan pendidikan", "nama"])
    idx_alamat = find_idx(["alamat"])
    idx_status = find_idx(["status"])
    idx_kel    = find_idx(["kelurahan", "desa", "kelurahan/desa"])

    rows = []
    for tr in table.select("tr")[1:]:
        tds = [td.get_text(" ", strip=True) for td in tr.select("td")]
        if not tds or idx_status is None or idx_status >= len(tds):
            continue
        if tds[idx_status].strip().upper() != "SWASTA":
            continue

        rows.append({
            "npsn": tds[idx_npsn] if idx_npsn is not None and idx_npsn < len(tds) else "",
            "nama_sekolah": tds[idx_nama] if idx_nama is not None and idx_nama < len(tds) else "",
            "alamat": tds[idx_alamat] if idx_alamat is not None and idx_alamat < len(tds) else "",
            "kelurahan_desa": tds[idx_kel] if idx_kel is not None and idx_kel < len(tds) else "",
            "status": tds[idx_status],
        })
    return rows
