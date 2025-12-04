from __future__ import annotations

import json
import re
import hashlib
import requests

from pathlib import Path
from typing import Optional, Tuple, Any

from requests import RequestException, HTTPError, Timeout

from src.config import SERPAPI_KEY, HEADERS, SERPAPI_BUDGET
from src.utils.throttle import polite_sleep

# SerpApi endpoints (Google Maps)
_SERP_BASE  = "https://serpapi.com/search.json"               # Maps Local Results
_PLACE_BASE = "https://serpapi.com/maps-place-results.json"   # Maps Place Details


def _norm_school_name(s: str) -> str:
    s = (s or "").lower()
    # buang tipe sekolah umum supaya variasi nama tak bikin miss
    s = re.sub(r"\b(mtsn?|mis|mi|mts|sdn?|sdit|sds|smpn?|sman?)\b", " ", s)
    s = re.sub(r"[^a-z0-9]+", "", s)
    return s


class SerpApiClient:
    """
    Cache per-key:
      key stabil pakai npsn:..., file: data/serpapi_cache/<sha1>.json
    """
    def __init__(
        self,
        api_key: Optional[str] = None,
        cache_dir: Path | str = "data/serpapi_cache",
        budget: int = SERPAPI_BUDGET,
    ):
        self.api_key = api_key or SERPAPI_KEY
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.used = 0
        self.budget = max(0, budget)

    # ---------- cache ----------
    def _cache_path(self, key: str) -> Path:
        h = hashlib.sha1(key.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{h}.json"

    def _load_cache(self, key: str) -> dict | None:
        p = self._cache_path(key)
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                return None
        return None

    def _save_cache(self, key: str, data: dict):
        p = self._cache_path(key)
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    # ---------- http ----------
    def _request(self, url: str, params: dict, *, retries: int = 1) -> dict:
        if self.used >= self.budget:
            return {"__error__": "budget_exhausted"}

        params = dict(params or {})
        params["api_key"] = self.api_key

        last_err = None
        for attempt in range(retries + 1):
            try:
                resp = requests.get(url, params=params, headers=HEADERS, timeout=30)
                self.used += 1
                status = resp.status_code
                # format body bisa non-JSON pada error → bungkus
                try:
                    data = resp.json()
                except Exception:
                    txt = (resp.text or "")[:400]
                    return {"__error__": f"json_decode_error status={status} text_snippet={txt}"}

                if isinstance(data, dict) and "error" in data:
                    return {"__error__": f"serpapi_error status={status} msg={data.get('error')}"}

                if status >= 400:
                    return {"__error__": f"http_error status={status} body={str(data)[:300]}"}

                # normal case
                if isinstance(data, (dict, list)):
                    return {"__ok__": True, "__data__": data}

                # format tak terduga
                return {"__error__": f"unexpected_format type={type(data).__name__}"}

            except (Timeout, HTTPError, RequestException) as e:
                last_err = str(e)
                if attempt < retries:
                    polite_sleep()
                    continue
                return {"__error__": f"request_exception {last_err}"}
            except Exception as e:
                last_err = str(e)
                return {"__error__": f"unexpected_exception {last_err}"}

    # ---------- helpers ----------
    def _extract_places(self, payload: Any) -> list[dict]:
        """
        SerpApi Maps Local Results kadang:
          - {"local_results": {"places": [...]}}
          - {"local_results": [...]}  # langsung list
          - {"places": [...]}
          - [...]                      # edge-case (list)
        Kita normalisasikan jadi list[dict].
        """
        if not isinstance(payload, (dict, list)):
            return []
        if isinstance(payload, list):
            # edge-case: langsung list of places
            return [p for p in payload if isinstance(p, dict)]

        # dict
        if "local_results" in payload:
            lr = payload["local_results"]
            if isinstance(lr, dict) and isinstance(lr.get("places"), list):
                return [p for p in lr["places"] if isinstance(p, dict)]
            if isinstance(lr, list):
                return [p for p in lr if isinstance(p, dict)]
        if isinstance(payload.get("places"), list):
            return [p for p in payload["places"] if isinstance(p, dict)]
        return []

    def _best_candidate_phone(
        self, qnorm: str, places: list[dict], *, kelurahan_hint: str = ""
    ) -> Tuple[Optional[str], Optional[str]]:
        kel_hint = (kelurahan_hint or "").strip().lower()
        best_no_phone: Tuple[Optional[str], Optional[str]] = (None, None)

        for p in places:
            title = (p.get("title") or p.get("name") or "").strip()
            addr  = (p.get("address") or p.get("full_address") or "").lower()
            phone = p.get("phone") or p.get("phone_formatted")
            pid   = p.get("place_id") or p.get("data_id") or p.get("data_cid")

            if not title:
                continue

            tnorm = _norm_school_name(title)
            name_like = (qnorm and (qnorm in tnorm or tnorm in qnorm))
            addr_like = bool(kel_hint and addr and kel_hint in addr)

            if name_like or addr_like:
                if phone:
                    return phone, pid
                if best_no_phone == (None, None):
                    best_no_phone = (None, pid)

        return best_no_phone

    # ---------- public ----------
    def find_phone(
        self,
        name: str,
        kelurahan: str = "",
        kota: str = "",
        *,
        location_hint: str = "",
        deep_detail: bool = False,
        cache_key: str | None = None,
    ) -> dict:
        """
        Return:
          {"phone": str|None, "place_id": str|None, "source": "..."}
        """
        name = (name or "").strip()
        query = " ".join(x for x in [name, kelurahan, kota] if x).strip()
        if not query and not cache_key:
            return {"phone": None, "place_id": None, "source": "empty_query"}

        key = cache_key or query

        # 1) cache
        cached = self._load_cache(key)
        if cached is not None:
            return {"phone": cached.get("phone"), "place_id": cached.get("place_id"), "source": "cache"}

        # 2) local search
        qnorm = _norm_school_name(name)
        resp = self._request(
            _SERP_BASE,
            {
                "engine": "google_maps",
                "q": query,
                "gl": "id",
                "hl": "id",
                "google_domain": "google.co.id",
                "location": location_hint or "Indonesia",
                "type": "search",
                "no_cache": "true",
            },
            retries=1,
        )
        if "__error__" in resp:
            out = {"phone": None, "place_id": None, "source": resp["__error__"]}
            self._save_cache(key, out)
            return out

        data = resp.get("__data__")
        places = self._extract_places(data)
        phone, pid = self._best_candidate_phone(qnorm, places, kelurahan_hint=kelurahan)

        # 3) detail (opsional)
        if not phone and deep_detail and pid:
            polite_sleep()
            det = self._request(_PLACE_BASE, {"place_id": pid, "hl": "id", "gl": "id"}, retries=1)
            if "__error__" in det or not isinstance(det.get("__data__"), dict) or not det["__data__"].get("place_results"):
                det = self._request(_PLACE_BASE, {"data_id": pid, "hl": "id", "gl": "id"}, retries=1)

            if "__error__" in det:
                out = {"phone": None, "place_id": pid, "source": det["__error__"]}
                self._save_cache(key, out)
                return out

            d = (det.get("__data__") or {}).get("place_results") or {}
            phone = (
                d.get("phone")
                or d.get("international_phone_number")
                or d.get("formatted_phone_number")
            )

        out = {"phone": phone, "place_id": pid, "source": "place" if phone and pid else "search"}
        self._save_cache(key, out)
        return out
