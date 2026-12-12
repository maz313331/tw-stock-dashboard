"""TWSE / TPEx 官方免費 OpenAPI 基本面全市場快取工具（估值、月營收、季報）。"""

from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path
from typing import Any, Optional

import requests

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = PROJECT_ROOT / "data" / "cache"

_SESSION_TWSE_VAL: Optional[dict[str, dict[str, Optional[float]]]] = None
_SESSION_PUBLIC_REV: Optional[dict[str, dict[str, Optional[float]]]] = None
_SESSION_PUBLIC_FIN: Optional[dict[str, dict[str, Optional[float]]]] = None


def _clean_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        num = float(val)
        return None if (math.isnan(num) or math.isinf(num)) else num
    s = str(val).replace(",", "").replace("%", "").replace("+", "").strip()
    if not s or s in {"-", "--", "---", "N/A", "NaN", "nan", "None", "不適用"}:
        return None
    try:
        num = float(s)
        return None if (math.isnan(num) or math.isinf(num)) else num
    except ValueError:
        return None


def _pick_first(row: dict[str, Any], keys: list[str]) -> Any:
    for k in keys:
        if k in row and row[k] not in (None, ""):
            return row[k]
    return None


def _fetch_json_rows(url: str, timeout: int = 20) -> list[dict[str, Any]]:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        if not resp.ok:
            return []
        payload = resp.json()
        if isinstance(payload, list):
            return [r for r in payload if isinstance(r, dict)]
        if isinstance(payload, dict):
            for key in ("data", "rows", "aaData"):
                if isinstance(payload.get(key), list):
                    return [r for r in payload[key] if isinstance(r, dict)]
    except Exception:
        pass
    return []


def _load_cache(name: str, max_age_hours: float) -> Optional[dict[str, Any]]:
    path = CACHE_DIR / f"{name}.json"
    if not path.exists():
        return None
    try:
        mtime = dt.datetime.fromtimestamp(path.stat().st_mtime)
        if (dt.datetime.now() - mtime).total_seconds() > max_age_hours * 3600:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and data else None
    except Exception:
        return None


def _save_cache(name: str, data: dict[str, Any]) -> None:
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path = CACHE_DIR / f"{name}.json"
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except Exception:
        pass


def reset_tw_public_fund_cache() -> None:
    """清除本次執行緒內的記憶體快取。"""
    global _SESSION_TWSE_VAL, _SESSION_PUBLIC_REV, _SESSION_PUBLIC_FIN
    _SESSION_TWSE_VAL = None
    _SESSION_PUBLIC_REV = None
    _SESSION_PUBLIC_FIN = None


def get_twse_valuation_map(force_refresh: bool = False) -> dict[str, dict[str, Optional[float]]]:
    """透過 TWSE OpenAPI BWIBBU_ALL 一次取得全市場上市股 PE / PB / 殖利率。"""
    global _SESSION_TWSE_VAL
    if _SESSION_TWSE_VAL is not None and not force_refresh:
        return _SESSION_TWSE_VAL

    if not force_refresh:
        cached = _load_cache("twse_valuation", max_age_hours=12)
        if cached:
            _SESSION_TWSE_VAL = cached
            return cached

    rows = _fetch_json_rows("https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL", timeout=20)
    result: dict[str, dict[str, Optional[float]]] = {}
    for r in rows:
        sym = str(_pick_first(r, ["Code", "代號", "股票代號"]) or "").strip()
        if not sym or not sym[0].isdigit():
            continue
        pe = _clean_float(_pick_first(r, ["PEratio", "PER", "本益比"]))
        pb = _clean_float(_pick_first(r, ["PBratio", "PBR", "股價淨值比"]))
        dy = _clean_float(_pick_first(r, ["DividendYield", "殖利率(%)", "殖利率"]))
        if any(v is not None for v in (pe, pb, dy)):
            result[sym] = {"pe": pe, "pb": pb, "dividend_yield": dy}

    if result:
        _save_cache("twse_valuation", result)
    _SESSION_TWSE_VAL = result
    return result


def fetch_twse_stock_valuation(symbol: str, force_refresh: bool = False) -> Optional[dict[str, Optional[float]]]:
    """查詢單檔上市股 PE / PB / 殖利率（查本地全市場快取）。"""
    sym = str(symbol).strip()
    if not sym or sym.startswith("00"):
        return None
    return get_twse_valuation_map(force_refresh=force_refresh).get(sym)


def get_public_revenue_map(force_refresh: bool = False) -> dict[str, dict[str, Optional[float]]]:
    """透過 TWSE / TPEx OpenAPI 一次取得全市場上市櫃最新月營收 MoM 與 YoY。"""
    global _SESSION_PUBLIC_REV
    if _SESSION_PUBLIC_REV is not None and not force_refresh:
        return _SESSION_PUBLIC_REV

    if not force_refresh:
        cached = _load_cache("public_revenue", max_age_hours=24)
        if cached:
            _SESSION_PUBLIC_REV = cached
            return cached

    urls = [
        "https://openapi.twse.com.tw/v1/opendata/t187ap05_L",
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O",
    ]
    result: dict[str, dict[str, Optional[float]]] = {}
    for url in urls:
        for r in _fetch_json_rows(url, timeout=25):
            sym = str(_pick_first(r, ["公司代號", "SecuritiesCompanyCode", "Code"]) or "").strip()
            if not sym or not sym[0].isdigit():
                continue

            mom = _clean_float(_pick_first(r, ["營業收入-上月比較增減(%)"]))
            yoy = _clean_float(_pick_first(r, ["營業收入-去年同月增減(%)"]))

            curr_rev = _clean_float(_pick_first(r, ["營業收入-當月營收"]))
            prev_rev = _clean_float(_pick_first(r, ["營業收入-上月營收"]))
            ly_rev = _clean_float(_pick_first(r, ["營業收入-去年當月營收"]))

            if mom is None and curr_rev is not None and prev_rev not in (None, 0):
                mom = round(((curr_rev - prev_rev) / abs(prev_rev)) * 100.0, 2)
            if yoy is None and curr_rev is not None and ly_rev not in (None, 0):
                yoy = round(((curr_rev - ly_rev) / abs(ly_rev)) * 100.0, 2)

            if mom is not None or yoy is not None:
                result[sym] = {
                    "rev_mom_pct": round(mom, 2) if mom is not None else None,
                    "rev_yoy_pct": round(yoy, 2) if yoy is not None else None,
                }

    if result:
        _save_cache("public_revenue", result)
    _SESSION_PUBLIC_REV = result
    return result


def fetch_public_monthly_revenue(symbol: str, force_refresh: bool = False) -> Optional[dict[str, Optional[float]]]:
    """查詢單檔上市櫃最新月營收 MoM / YoY（查本地全市場快取）。"""
    sym = str(symbol).strip()
    if not sym or sym.startswith("00"):
        return None
    return get_public_revenue_map(force_refresh=force_refresh).get(sym)


def _extract_season_num(row: dict[str, Any]) -> int:
    raw = _pick_first(row, ["季別", "Season"])
    val = _clean_float(raw)
    if val is not None and 1 <= int(val) <= 4:
        return int(val)
    return 1


def get_public_financials_map(force_refresh: bool = False) -> dict[str, dict[str, Optional[float]]]:
    """
    透過 TWSE / TPEx MOPS OpenAPI（含一般業、金控、銀行、證券、保險）
    一次取得全市場最新季報損益與資產負債表，換算為單季平均並對齊元單位。
    """
    global _SESSION_PUBLIC_FIN
    if _SESSION_PUBLIC_FIN is not None and not force_refresh:
        return _SESSION_PUBLIC_FIN

    if not force_refresh:
        cached = _load_cache("public_financials", max_age_hours=72)
        if cached:
            _SESSION_PUBLIC_FIN = cached
            return cached

    is_urls = [
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_ci",
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_fh",
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_basi",
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_bd",
        "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_ins",
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap06_O_ci",
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap06_O_basi",
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap06_O_bd",
    ]
    bs_urls = [
        "https://openapi.twse.com.tw/v1/opendata/t187ap07_L_ci",
        "https://openapi.twse.com.tw/v1/opendata/t187ap07_L_fh",
        "https://openapi.twse.com.tw/v1/opendata/t187ap07_L_basi",
        "https://openapi.twse.com.tw/v1/opendata/t187ap07_L_bd",
        "https://openapi.twse.com.tw/v1/opendata/t187ap07_L_ins",
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap07_O_ci",
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap07_O_basi",
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap07_O_bd",
    ]

    is_by_sym: dict[str, dict[str, Optional[float]]] = {}
    for url in is_urls:
        for r in _fetch_json_rows(url, timeout=25):
            sym = str(_pick_first(r, ["公司代號", "SecuritiesCompanyCode", "Code"]) or "").strip()
            if not sym or not sym[0].isdigit():
                continue

            season = _extract_season_num(r)
            op_k = _clean_float(_pick_first(r, [
                "營業利益（損失）",
                "營業利益",
                "繼續營業單位稅前淨利（淨損）",
                "繼續營業單位稅前損益",
                "稅前淨利（淨損）",
            ]))
            net_k = _clean_float(_pick_first(r, [
                "本期淨利（淨損）",
                "本期稅後淨利（淨損）",
                "繼續營業單位本期淨利（淨損）",
                "繼續營業單位本期稅後淨利（淨損）",
            ]))
            eps_ytd = _clean_float(_pick_first(r, ["基本每股盈餘（元）"]))

            # MOPS t187ap06 為累計季報（單位：千元），依季別換算單季平均並轉為元
            is_by_sym[sym] = {
                "op_income": round((op_k * 1000.0) / season, 2) if op_k is not None else None,
                "net_income": round((net_k * 1000.0) / season, 2) if net_k is not None else None,
                "eps": round(eps_ytd / season, 2) if eps_ytd is not None else None,
            }

    bs_by_sym: dict[str, dict[str, Optional[float]]] = {}
    for url in bs_urls:
        for r in _fetch_json_rows(url, timeout=25):
            sym = str(_pick_first(r, ["公司代號", "SecuritiesCompanyCode", "Code"]) or "").strip()
            if not sym or not sym[0].isdigit():
                continue

            assets_k = _clean_float(_pick_first(r, ["資產總計", "資產總額"]))
            equity_k = _clean_float(_pick_first(r, [
                "權益總計",
                "權益總額",
                "歸屬於母公司業主之權益合計",
                "歸屬於母公司業主權益合計",
                "歸屬於母公司業主之權益",
            ]))
            bs_by_sym[sym] = {
                "total_assets": assets_k * 1000.0 if assets_k is not None else None,
                "total_equity": equity_k * 1000.0 if equity_k is not None else None,
            }

    result: dict[str, dict[str, Optional[float]]] = {}
    for sym, is_vals in is_by_sym.items():
        bs_vals = bs_by_sym.get(sym, {})
        net_inc = is_vals.get("net_income")
        assets = bs_vals.get("total_assets")
        equity = bs_vals.get("total_equity")

        roa = round((net_inc / assets) * 100.0, 2) if (net_inc is not None and assets not in (None, 0)) else None
        roe = round((net_inc / equity) * 100.0, 2) if (net_inc is not None and equity not in (None, 0)) else None

        result[sym] = {
            "op_income": is_vals.get("op_income"),
            "net_income": net_inc,
            "eps": is_vals.get("eps"),
            "roa_pct": roa,
            "roe_pct": roe,
        }

    if result:
        _save_cache("public_financials", result)
    _SESSION_PUBLIC_FIN = result
    return result


def fetch_public_quarterly_financials(symbol: str, force_refresh: bool = False) -> Optional[dict[str, Optional[float]]]:
    """查詢單檔上市櫃最新單季換算財報指標（查本地全市場快取）。"""
    sym = str(symbol).strip()
    if not sym or sym.startswith("00"):
        return None
    return get_public_financials_map(force_refresh=force_refresh).get(sym)
