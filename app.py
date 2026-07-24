from __future__ import annotations

from typing import Any, Optional
from functools import lru_cache
import math
import os
import time
import requests
import pandas as pd
import yfinance as yf
from flask import Flask, render_template, request, jsonify


app = Flask(__name__)
app.config["JSON_SORT_KEYS"] = False

APP_VERSION = "1.0"
LAST_REVIEWED = "July 15, 2026"
REPORT_CACHE_TTL_SECONDS = 300
REPORT_CACHE: dict[str, tuple[float, dict]] = {}
SUGGESTION_CACHE: dict[str, tuple[float, list[dict]]] = {}


TOP_OPPORTUNITIES = [
    {
        "rank": 1,
        "ticker": "MOD",
        "name": "Modine Manufacturing",
        "category": "Data center cooling",
        "quality": 82,
        "opportunity": 86,
        "stance": "High-priority research candidate",
        "why": "Modine is a less obvious way to play AI infrastructure through cooling systems instead of chips. Data center demand is the main thesis driver.",
        "watch": "Valuation is no longer cheap, so execution and continued data center order growth matter.",
    },
    {
        "rank": 2,
        "ticker": "IESC",
        "name": "IES Holdings",
        "category": "Electrical infrastructure",
        "quality": 81,
        "opportunity": 85,
        "stance": "High-priority research candidate",
        "why": "IES is exposed to electrical contracting and custom infrastructure tied to data centers, where demand has been strong.",
        "watch": "Cyclical construction demand and execution risk if data center buildouts slow.",
    },
    {
        "rank": 3,
        "ticker": "ACLS",
        "name": "Axcelis Technologies",
        "category": "Semiconductor equipment",
        "quality": 78,
        "opportunity": 84,
        "stance": "Turnaround / cycle recovery candidate",
        "why": "Axcelis gives exposure to ion implantation equipment, power semiconductors, and silicon carbide without buying the obvious mega-cap AI names.",
        "watch": "Semiconductor equipment is cyclical; weak customer spending can pressure results.",
    },
    {
        "rank": 4,
        "ticker": "POWL",
        "name": "Powell Industries",
        "category": "Power grid equipment",
        "quality": 80,
        "opportunity": 82,
        "stance": "Infrastructure compounder candidate",
        "why": "Powell benefits from demand for electrical equipment across utilities, industrial markets, and data center-related power needs.",
        "watch": "The stock has already moved a lot, so backlog quality and margins matter.",
    },
    {
        "rank": 5,
        "ticker": "ONTO",
        "name": "Onto Innovation",
        "category": "Semiconductor inspection",
        "quality": 79,
        "opportunity": 81,
        "stance": "Advanced packaging candidate",
        "why": "Onto is tied to process control, inspection, metrology, and advanced semiconductor manufacturing, which are important behind-the-scenes parts of AI hardware.",
        "watch": "High expectations and semiconductor cycle risk.",
    },
    {
        "rank": 6,
        "ticker": "NVMI",
        "name": "Nova Ltd.",
        "category": "Semiconductor metrology",
        "quality": 83,
        "opportunity": 80,
        "stance": "Quality growth candidate",
        "why": "Nova provides advanced metrology and process control tools used in semiconductor manufacturing, with strong profitability and exposure to advanced memory and logic.",
        "watch": "Valuation and customer concentration in chip equipment cycles.",
    },
    {
        "rank": 7,
        "ticker": "AMKR",
        "name": "Amkor Technology",
        "category": "Advanced chip packaging",
        "quality": 74,
        "opportunity": 83,
        "stance": "Packaging supply-chain candidate",
        "why": "Amkor is a more direct way to research advanced packaging, which matters as AI chips become more complex and U.S. semiconductor supply chains expand.",
        "watch": "Margins are thinner than many software or equipment names, and packaging is capital intensive.",
    },
    {
        "rank": 8,
        "ticker": "TMDX",
        "name": "TransMedics Group",
        "category": "Medical technology",
        "quality": 72,
        "opportunity": 82,
        "stance": "Specialized healthcare growth candidate",
        "why": "TransMedics has a differentiated organ transplant platform and logistics network, giving it a specific growth story outside the crowded AI trade.",
        "watch": "Execution risk, reimbursement dynamics, and whether growth can stay profitable.",
    },
    {
        "rank": 9,
        "ticker": "MYRG",
        "name": "MYR Group",
        "category": "Electrical construction",
        "quality": 76,
        "opportunity": 80,
        "stance": "Grid and data center infrastructure candidate",
        "why": "MYR Group works on transmission, distribution, and commercial electrical projects, giving exposure to grid upgrades and data center electrical demand.",
        "watch": "Project timing, labor costs, and construction-cycle volatility.",
    },
    {
        "rank": 10,
        "ticker": "FLR",
        "name": "Fluor",
        "category": "Engineering and construction",
        "quality": 70,
        "opportunity": 81,
        "stance": "Value / backlog candidate",
        "why": "Fluor is not a flashy AI stock, but it can benefit from large industrial, energy, infrastructure, and semiconductor construction projects.",
        "watch": "Large-project execution risk and backlog conversion into profit.",
    },
]


def clean_number(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except Exception:
        return None


def pct(value: Optional[float]) -> Optional[float]:
    return None if value is None else value * 100


def growth_rate(latest: Optional[float], previous: Optional[float]) -> Optional[float]:
    if latest is None or previous in (None, 0):
        return None
    return (latest - previous) / abs(previous)


def clamp_score(value: float, max_points: int) -> int:
    return int(max(0, min(max_points, round(value))))


def get_top_opportunity_by_symbol(symbol: str) -> dict | None:
    symbol = (symbol or "").upper().strip()
    for item in TOP_OPPORTUNITIES:
        if item["ticker"].upper() == symbol:
            return item
    return None


def normalize_company_name(value: str) -> str:
    cleaned = value.lower().strip()
    cleaned = cleaned.replace("&", "and")
    cleaned = cleaned.replace(".", "")
    cleaned = cleaned.replace(",", "")
    cleaned = cleaned.replace("'", "")
    cleaned = cleaned.replace("’", "")
    cleaned = cleaned.replace("-", " ")
    cleaned = " ".join(cleaned.split())

    endings = [
        " corporation", " corp", " incorporated", " inc",
        " company", " co", " ltd", " limited", " plc",
        " group", " holdings", " holding", " technologies", " technology",
    ]

    changed = True
    while changed:
        changed = False
        for ending in endings:
            if cleaned.endswith(ending):
                cleaned = cleaned[: -len(ending)].strip()
                changed = True
    return cleaned


def top_opportunity_aliases() -> dict:
    aliases = {}
    custom_aliases = {
        "MOD": ["Modine", "Modine Manufacturing", "Modine Manufacturing Company", "Modine Manufacturing Co"],
        "IESC": ["IES", "IES Holdings", "IES Holdings Inc"],
        "ACLS": ["Axcelis", "Axcelis Technologies", "Axcelis Technologies Inc"],
        "POWL": ["Powell", "Powell Industries", "Powell Industries Inc"],
        "ONTO": ["Onto", "Onto Innovation", "Onto Innovation Inc"],
        "NVMI": ["Nova", "Nova Ltd", "Nova Ltd."],
        "AMKR": ["Amkor", "Amkor Technology", "Amkor Technology Inc"],
        "TMDX": ["TransMedics", "TransMedics Group", "TransMedics Group Inc"],
        "MYRG": ["MYR", "MYR Group", "MYR Group Inc"],
        "FLR": ["Fluor", "Fluor Corporation", "Fluor Corp"],
    }

    for item in TOP_OPPORTUNITIES:
        ticker = item["ticker"].upper()
        possible_names = {item["name"]}
        possible_names.update(custom_aliases.get(ticker, []))

        for possible in possible_names:
            aliases[normalize_company_name(possible)] = ticker

    return aliases


def resolve_known_company(query: str) -> str | None:
    q = query.strip()
    if not q:
        return None

    q_upper = q.upper()
    for item in TOP_OPPORTUNITIES:
        if q_upper == item["ticker"].upper():
            return item["ticker"].upper()

    return top_opportunity_aliases().get(normalize_company_name(q))


def get_info(ticker: yf.Ticker) -> dict:
    try:
        info = ticker.get_info()
        return info if isinstance(info, dict) else {}
    except Exception:
        try:
            return ticker.info if isinstance(ticker.info, dict) else {}
        except Exception:
            return {}


def get_df_row(df: pd.DataFrame, possible_names: list[str]) -> list[float]:
    if df is None or df.empty:
        return []

    normalized = {str(idx).strip().lower(): idx for idx in df.index}

    for name in possible_names:
        key = name.strip().lower()
        if key in normalized:
            series = df.loc[normalized[key]].dropna()
            return [clean_number(x) for x in series.tolist() if clean_number(x) is not None]

    for row_name in df.index:
        row_lower = str(row_name).strip().lower()
        for name in possible_names:
            if name.strip().lower() in row_lower:
                series = df.loc[row_name].dropna()
                return [clean_number(x) for x in series.tolist() if clean_number(x) is not None]

    return []


def grade_growth(g: Optional[float], max_points: int) -> int:
    if g is None:
        return max_points // 2
    if g >= 0.30:
        return max_points
    if g >= 0.20:
        return clamp_score(max_points * 0.85, max_points)
    if g >= 0.10:
        return clamp_score(max_points * 0.70, max_points)
    if g >= 0.03:
        return clamp_score(max_points * 0.50, max_points)
    if g >= 0:
        return clamp_score(max_points * 0.35, max_points)
    if g >= -0.10:
        return clamp_score(max_points * 0.20, max_points)
    return 0


def grade_margin(margin: Optional[float], max_points: int) -> int:
    if margin is None:
        return max_points // 2
    if margin >= 0.25:
        return max_points
    if margin >= 0.15:
        return clamp_score(max_points * 0.80, max_points)
    if margin >= 0.08:
        return clamp_score(max_points * 0.60, max_points)
    if margin > 0:
        return clamp_score(max_points * 0.40, max_points)
    if margin > -0.05:
        return clamp_score(max_points * 0.20, max_points)
    return 0


def grade_debt(debt_to_equity: Optional[float], max_points: int, sector: str = "") -> int:
    if debt_to_equity is None:
        return max_points // 2

    dte = debt_to_equity / 100 if debt_to_equity > 10 else debt_to_equity

    if "financial" in sector.lower():
        if dte <= 2.5:
            return max_points
        if dte <= 4:
            return clamp_score(max_points * 0.70, max_points)
        if dte <= 6:
            return clamp_score(max_points * 0.45, max_points)
        return clamp_score(max_points * 0.20, max_points)

    if dte <= 0.50:
        return max_points
    if dte <= 1.00:
        return clamp_score(max_points * 0.75, max_points)
    if dte <= 2.00:
        return clamp_score(max_points * 0.50, max_points)
    if dte <= 4.00:
        return clamp_score(max_points * 0.25, max_points)
    return 0


def grade_roe(roe: Optional[float], max_points: int) -> int:
    if roe is None:
        return max_points // 2
    if roe >= 0.25:
        return max_points
    if roe >= 0.15:
        return clamp_score(max_points * 0.75, max_points)
    if roe >= 0.08:
        return clamp_score(max_points * 0.50, max_points)
    if roe > 0:
        return clamp_score(max_points * 0.25, max_points)
    return 0


def grade_pe(pe: Optional[float], forward_pe: Optional[float], max_points: int) -> int:
    value = forward_pe if forward_pe is not None else pe
    if value is None or value <= 0:
        return max_points // 2
    if value <= 12:
        return max_points
    if value <= 20:
        return clamp_score(max_points * 0.80, max_points)
    if value <= 30:
        return clamp_score(max_points * 0.55, max_points)
    if value <= 50:
        return clamp_score(max_points * 0.30, max_points)
    return clamp_score(max_points * 0.10, max_points)


def sector_tailwind_score(sector: str, industry: str, max_points: int) -> int:
    text = f"{sector} {industry}".lower()
    high = ["semiconductor", "software", "technology", "biotechnology", "medical", "aerospace", "defense", "data", "cloud", "cybersecurity"]
    medium = ["industrial", "healthcare", "communication", "financial", "energy", "automotive"]
    if any(w in text for w in high):
        return max_points
    if any(w in text for w in medium):
        return clamp_score(max_points * 0.70, max_points)
    return clamp_score(max_points * 0.50, max_points)


def momentum_score(history: pd.DataFrame, max_points: int) -> int:
    if history is None or history.empty or "Close" not in history:
        return max_points // 2

    closes = history["Close"].dropna()
    if len(closes) < 30:
        return max_points // 2

    latest = clean_number(closes.iloc[-1])
    one_month = clean_number(closes.iloc[-21]) if len(closes) >= 21 else None
    six_month = clean_number(closes.iloc[-126]) if len(closes) >= 126 else None

    score = 0
    score += grade_growth(growth_rate(latest, one_month), max_points // 2)
    score += grade_growth(growth_rate(latest, six_month), max_points - (max_points // 2))
    return clamp_score(score, max_points)


def volatility_penalty(history: pd.DataFrame) -> float:
    if history is None or history.empty or "Close" not in history:
        return 0.0
    returns = history["Close"].dropna().pct_change().dropna()
    if len(returns) < 30:
        return 0.0
    annual_vol = returns.std() * math.sqrt(252)
    if annual_vol > 0.65:
        return 0.35
    if annual_vol > 0.45:
        return 0.20
    if annual_vol > 0.30:
        return 0.10
    return 0.0


def score_to_label(score: int) -> str:
    if score >= 90:
        return "High-conviction"
    if score >= 80:
        return "Strong"
    if score >= 70:
        return "Worth researching"
    if score >= 60:
        return "Caution / turnaround"
    return "Weak case"


def investment_decision(business_quality: int, opportunity: int) -> dict:
    combined = business_quality + opportunity

    if business_quality < 60:
        return {
            "combined": combined,
            "answer": "No",
            "class": "no",
            "reason": "Business Quality is below the minimum threshold of 60. Even if upside exists, Thesis would not invest without stronger company fundamentals."
        }

    if combined >= 150:
        return {
            "combined": combined,
            "answer": "Yes",
            "class": "yes",
            "reason": "The combined rating meets the Thesis investment threshold of 150+, and Business Quality is above the required minimum."
        }

    return {
        "combined": combined,
        "answer": "Not Yet",
        "class": "maybe",
        "reason": "The company passes the minimum Business Quality requirement, but the combined rating is below 150. Thesis would keep researching or wait for a better setup."
    }


def split_score(total: int, weights: list[tuple[str, int]]) -> list[tuple[str, int, int]]:
    target = max(0, min(100, int(total)))
    rows = []
    for name, max_points in weights:
        raw = target * (max_points / 100)
        base_points = int(raw)
        rows.append([name, base_points, max_points, raw - base_points])

    remaining = target - sum(row[1] for row in rows)
    sorted_rows = sorted(rows, key=lambda row: row[3], reverse=True)
    for row in sorted_rows:
        if remaining <= 0:
            break
        if row[1] < row[2]:
            row[1] += 1
            remaining -= 1

    return [(row[0], row[1], row[2]) for row in rows]



def get_cached_suggestions(query: str) -> list[dict]:
    key = query.strip().lower()
    now = time.time()
    cached = SUGGESTION_CACHE.get(key)
    if cached and now - cached[0] < REPORT_CACHE_TTL_SECONDS:
        return cached[1]

    suggestions = lookup_company_suggestions(query)
    SUGGESTION_CACHE[key] = (now, suggestions)
    return suggestions


def lookup_company_suggestions(query: str) -> list[dict]:
    q = query.strip()
    if len(q) < 2:
        return []

    results = []
    seen = set()

    def add_result(name, symbol=None):
        if not name:
            return
        clean_name = str(name).strip()
        key = clean_name.lower()
        if key in seen:
            return
        seen.add(key)
        results.append({"name": clean_name, "symbol": symbol or ""})

    for item in TOP_OPPORTUNITIES:
        name = item["name"]
        ticker = item["ticker"]
        normalized_name = normalize_company_name(name)
        normalized_q = normalize_company_name(q)
        if normalized_name.startswith(normalized_q) or normalized_q in normalized_name:
            add_result(name, ticker)

    url = "https://query2.finance.yahoo.com/v1/finance/search"
    params = {"q": q, "quotesCount": 10, "newsCount": 0}
    headers = {"User-Agent": "Mozilla/5.0"}

    try:
        resp = requests.get(url, params=params, headers=headers, timeout=6)
        resp.raise_for_status()
        data = resp.json()
        quotes = data.get("quotes", [])

        for item in quotes:
            if item.get("quoteType") not in {"EQUITY", "ETF"}:
                continue
            name = item.get("longname") or item.get("shortname")
            if name and name.lower().startswith(q.lower()):
                add_result(name, item.get("symbol"))

        for item in quotes:
            if len(results) >= 8:
                break
            if item.get("quoteType") not in {"EQUITY", "ETF"}:
                continue
            name = item.get("longname") or item.get("shortname")
            if name and q.lower() in name.lower():
                add_result(name, item.get("symbol"))
    except Exception:
        pass

    return results[:8]


def lookup_symbol(query: str) -> tuple[str, Optional[str]]:
    q = query.strip()
    if not q:
        raise ValueError("Enter a company name or ticker.")

    known_symbol = resolve_known_company(q)
    if known_symbol:
        matching_name = next(
            (item["name"] for item in TOP_OPPORTUNITIES if item["ticker"].upper() == known_symbol),
            None,
        )
        return known_symbol, matching_name

    # Treat short ALL-CAPS inputs as tickers. Mixed-case words such as "Apple"
    # are resolved as company names instead of becoming the invalid ticker APPLE.
    is_probable_ticker = (
        " " not in q
        and len(q) <= 6
        and q.upper() == q
        and q.replace(".", "").replace("-", "").isalnum()
    )
    if is_probable_ticker:
        return q.upper(), None

    url = "https://query2.finance.yahoo.com/v1/finance/search"
    params = {"q": q, "quotesCount": 8, "newsCount": 0}
    headers = {"User-Agent": "Mozilla/5.0"}

    try:
        resp = requests.get(url, params=params, headers=headers, timeout=8)
        resp.raise_for_status()
        data = resp.json()
        for item in data.get("quotes", []):
            if item.get("symbol") and item.get("quoteType") in {"EQUITY", "ETF"}:
                return item["symbol"].upper(), item.get("shortname") or item.get("longname")
    except Exception:
        pass

    return q.upper(), None


def apply_top_opportunity_display(report: dict) -> dict:
    item = get_top_opportunity_by_symbol(report.get("symbol"))
    if not item:
        report["rating_source"] = "Automated prototype rating"
        return report

    report["business_quality"] = item["quality"]
    report["opportunity"] = item["opportunity"]
    report["business_label"] = score_to_label(item["quality"])
    report["opportunity_label"] = score_to_label(item["opportunity"])
    report["decision"] = investment_decision(item["quality"], item["opportunity"])
    report["rating_source"] = "Thesis-selected Top Opportunities rating"
    report["top_opportunity_rank"] = item["rank"]
    report["top_opportunity_category"] = item["category"]
    report["top_opportunity_stance"] = item["stance"]

    report["business_breakdown"] = split_score(
        item["quality"],
        [
            ("Financial Strength", 30),
            ("Growth Potential", 20),
            ("Competitive Position", 15),
            ("Catalysts & Opportunities", 15),
            ("Valuation", 10),
            ("Risk Management", 10),
        ],
    )

    report["opportunity_breakdown"] = split_score(
        item["opportunity"],
        [
            ("Upside Potential", 25),
            ("Catalyst Strength", 20),
            ("Expectations Gap", 15),
            ("Execution Probability", 15),
            ("Risk/Reward Balance", 15),
            ("Timing & Momentum", 10),
        ],
    )

    report["thesis"] = (
        f"{report['name']} is ranked #{item['rank']} on the Thesis Top Opportunities list. "
        f"The company is categorized as {item['category']} and is currently viewed as a {item['stance'].lower()}."
    )

    report["why_like"] = [
        item["why"],
        "This selected rating is used on both the Top Opportunities page and the company report so the product stays consistent.",
    ]

    report["risks"] = [
        item["watch"],
        "The thesis should still be checked against filings, earnings commentary, valuation, and recent company news.",
    ]

    report["full_report"]["overview"] = (
        f"{report['name']} is a Thesis Top Opportunities company in the {item['category']} category. "
        f"The selected scores on this report match the Top Opportunities page."
    )

    report["full_report"]["bull_case"] = [
        item["why"],
        "The investment case depends on the company continuing to convert its opportunity into financial results.",
        "The setup is more interesting because it is not one of the most obvious mega-cap market names.",
    ]

    report["full_report"]["bear_case"] = [
        item["watch"],
        "A high opportunity score does not remove execution risk, valuation risk, or industry-cycle risk.",
        "If the core catalyst weakens, the company should be re-scored and possibly removed from the list.",
    ]

    report["full_report"]["watching"] = [
        item["watch"],
        "Whether revenue growth supports the thesis",
        "Whether margins and cash flow stay healthy",
        "Whether valuation still leaves room for upside",
        "Whether the company still deserves its Top Opportunities ranking",
    ]

    return report



def get_cached_report(query: str) -> dict:
    key = query.strip().upper()
    now = time.time()
    cached = REPORT_CACHE.get(key)
    if cached and now - cached[0] < REPORT_CACHE_TTL_SECONDS:
        return cached[1]

    report = build_report(query)
    REPORT_CACHE[key] = (now, report)
    return report


def build_report(query: str) -> dict:
    symbol, lookup_name = lookup_symbol(query)
    ticker = yf.Ticker(symbol)
    info = get_info(ticker)

    try:
        history = ticker.history(period="1y", auto_adjust=True)
    except Exception:
        history = pd.DataFrame()

    if (history is None or history.empty) and not info:
        raise ValueError(f"No usable market data found for '{query}'.")

    try:
        financials = ticker.financials
    except Exception:
        financials = pd.DataFrame()

    try:
        cashflow = ticker.cashflow
    except Exception:
        cashflow = pd.DataFrame()

    name = info.get("longName") or info.get("shortName") or lookup_name or symbol
    sector = info.get("sector") or "Unknown sector"
    industry = info.get("industry") or "Unknown industry"

    price = clean_number(info.get("regularMarketPrice"))
    if price is None and history is not None and not history.empty:
        price = clean_number(history["Close"].dropna().iloc[-1])

    previous_close = clean_number(info.get("previousClose"))
    day_change_pct = pct(growth_rate(price, previous_close)) if price is not None and previous_close else None

    market_cap = clean_number(info.get("marketCap"))
    trailing_pe = clean_number(info.get("trailingPE"))
    forward_pe = clean_number(info.get("forwardPE"))
    peg = clean_number(info.get("pegRatio"))
    beta = clean_number(info.get("beta"))
    target_mean = clean_number(info.get("targetMeanPrice"))

    profit_margin = clean_number(info.get("profitMargins"))
    roe = clean_number(info.get("returnOnEquity"))
    debt_to_equity = clean_number(info.get("debtToEquity"))
    revenue_growth = clean_number(info.get("revenueGrowth"))
    earnings_growth = clean_number(info.get("earningsGrowth"))

    revenue_values = get_df_row(financials, ["Total Revenue", "Operating Revenue"])
    net_income_values = get_df_row(financials, ["Net Income", "Net Income Common Stockholders"])
    fcf_values = get_df_row(cashflow, ["Free Cash Flow"])
    operating_cf_values = get_df_row(cashflow, ["Operating Cash Flow", "Total Cash From Operating Activities"])
    capex_values = get_df_row(cashflow, ["Capital Expenditure", "Capital Expenditures"])

    if revenue_growth is None and len(revenue_values) >= 2:
        revenue_growth = growth_rate(revenue_values[0], revenue_values[1])

    if earnings_growth is None and len(net_income_values) >= 2:
        earnings_growth = growth_rate(net_income_values[0], net_income_values[1])

    latest_fcf = fcf_values[0] if fcf_values else None
    previous_fcf = fcf_values[1] if len(fcf_values) >= 2 else None

    if latest_fcf is None and operating_cf_values:
        latest_ocf = operating_cf_values[0]
        latest_capex = capex_values[0] if capex_values else None
        if latest_ocf is not None and latest_capex is not None:
            latest_fcf = latest_ocf + latest_capex

    fcf_growth = growth_rate(latest_fcf, previous_fcf)

    revenue_score = grade_growth(revenue_growth, 6)
    earnings_score = grade_growth(earnings_growth, 6)
    margin_score = grade_margin(profit_margin, 5)

    if latest_fcf is None:
        fcf_score = 2
    elif latest_fcf > 0 and (fcf_growth is None or fcf_growth >= 0):
        fcf_score = 5
    elif latest_fcf > 0:
        fcf_score = 4
    elif latest_fcf > -250_000_000:
        fcf_score = 2
    else:
        fcf_score = 0

    debt_score = grade_debt(debt_to_equity, 4, sector)
    roe_score = grade_roe(roe, 4)

    financial_strength = revenue_score + earnings_score + margin_score + fcf_score + debt_score + roe_score

    industry_growth = sector_tailwind_score(sector, industry, 5)
    company_growth_runway = grade_growth(revenue_growth, 5)
    product_expansion = sector_tailwind_score(sector, industry, 4)
    market_demand = grade_growth(revenue_growth, 3)
    scalability = grade_margin(profit_margin, 3)
    growth_potential = industry_growth + company_growth_runway + product_expansion + market_demand + scalability

    moat = clamp_score((margin_score / 5) * 3 + (roe_score / 4) * 2, 5)
    market_share = 2 if market_cap is None else (3 if market_cap >= 200_000_000_000 else 2 if market_cap >= 10_000_000_000 else 1)
    brand = 2 if market_cap and market_cap >= 100_000_000_000 else 1
    tech_edge = sector_tailwind_score(sector, industry, 3)
    management = clamp_score((revenue_score / 6) + (earnings_score / 6), 2)
    competitive_position = moat + market_share + brand + tech_edge + management

    major_catalyst = grade_growth(revenue_growth, 4)
    policy_support = sector_tailwind_score(sector, industry, 3)
    tech_tailwind = sector_tailwind_score(sector, industry, 3)
    manufacturing = 2 if any(w in f"{sector} {industry}".lower() for w in ["semiconductor", "industrial", "manufacturing", "automotive", "aerospace"]) else 1
    partnerships = 1
    timing = momentum_score(history, 1)
    catalysts = major_catalyst + policy_support + tech_tailwind + manufacturing + partnerships + timing

    pe_score = grade_pe(trailing_pe, forward_pe, 3)
    if peg is None:
        growth_adjusted = 2
    elif peg <= 1:
        growth_adjusted = 3
    elif peg <= 2:
        growth_adjusted = 2
    elif peg <= 3:
        growth_adjusted = 1
    else:
        growth_adjusted = 0

    sector_comp = grade_pe(trailing_pe, forward_pe, 2)
    target_upside = growth_rate(target_mean, price) if target_mean is not None and price is not None else None
    margin_safety = grade_growth(target_upside, 2)
    valuation = pe_score + growth_adjusted + sector_comp + margin_safety

    business_risk = 3 if profit_margin and profit_margin > 0 and (beta is None or beta < 1.5) else 2
    valuation_risk = grade_pe(trailing_pe, forward_pe, 2)
    competition_risk = clamp_score((competitive_position / 15) * 2, 2)
    financial_risk = grade_debt(debt_to_equity, 2, sector)
    execution_risk = 1 if earnings_score >= 3 and revenue_score >= 3 else 0
    risk_management = business_risk + valuation_risk + competition_risk + financial_risk + execution_risk

    business_quality = clamp_score(financial_strength + growth_potential + competitive_position + catalysts + valuation + risk_management, 100)

    if target_upside is None:
        upside_potential = 13
    elif target_upside >= 0.60:
        upside_potential = 25
    elif target_upside >= 0.35:
        upside_potential = 21
    elif target_upside >= 0.20:
        upside_potential = 17
    elif target_upside >= 0.10:
        upside_potential = 13
    elif target_upside >= 0:
        upside_potential = 9
    else:
        upside_potential = 4

    catalyst_strength = clamp_score((catalysts / 15) * 20, 20)

    expectations_gap = 8
    if target_upside is not None and target_upside > 0.20:
        expectations_gap += 4
    if trailing_pe is not None and trailing_pe < 20:
        expectations_gap += 2
    if revenue_growth is not None and revenue_growth > 0.10:
        expectations_gap += 1
    expectations_gap = clamp_score(expectations_gap, 15)

    execution_probability = clamp_score((business_quality / 100) * 15, 15)

    risk_reward = 10
    if target_upside is not None and target_upside > 0.20:
        risk_reward += 3
    if debt_score <= 1:
        risk_reward -= 2
    risk_reward -= round(volatility_penalty(history) * 10)
    risk_reward = clamp_score(risk_reward, 15)

    timing_momentum = momentum_score(history, 10)

    opportunity = clamp_score(upside_potential + catalyst_strength + expectations_gap + execution_probability + risk_reward + timing_momentum, 100)
    decision = investment_decision(business_quality, opportunity)

    why_like = []
    if revenue_growth is not None and revenue_growth > 0.10:
        why_like.append("Revenue growth is currently strong.")
    if profit_margin is not None and profit_margin > 0.15:
        why_like.append("Profit margins appear healthy.")
    if latest_fcf is not None and latest_fcf > 0:
        why_like.append("The company is generating positive free cash flow.")
    if sector_tailwind_score(sector, industry, 5) >= 4:
        why_like.append("The company operates in an industry with meaningful long-term tailwinds.")
    if target_upside is not None and target_upside > 0.15:
        why_like.append("Analyst target data suggests possible upside from the current price.")
    if not why_like:
        why_like.append("The company has enough available data to generate a preliminary Thesis report, but the automated positives are limited.")

    risks = []
    if trailing_pe is not None and trailing_pe > 40:
        risks.append("Valuation is elevated, which leaves less room for disappointment.")
    if profit_margin is not None and profit_margin < 0:
        risks.append("The company is currently unprofitable.")
    if debt_score <= 1:
        risks.append("Debt levels may be a financial risk.")
    if beta is not None and beta > 1.7:
        risks.append("The stock appears more volatile than the broader market.")
    if revenue_growth is not None and revenue_growth < 0:
        risks.append("Revenue is declining.")
    if not risks:
        risks.append("The largest risks require deeper qualitative review beyond the automated prototype.")

    full_report = {
        "overview": f"{name} operates in {sector}, specifically {industry}. This prototype evaluates the company using available market data, financial metrics, valuation data, and price momentum.",
        "bull_case": [
            "The company may benefit if revenue growth, margins, and industry demand remain favorable.",
            "A strong Opportunity Rating suggests there may be enough upside or catalyst strength to justify further research.",
            "Positive cash flow, reasonable valuation, or sector tailwinds can strengthen the investment case."
        ],
        "bear_case": [
            "Automated scoring can miss qualitative risks such as management quality, product weakness, regulation, or customer concentration.",
            "If growth slows or margins weaken, the investment thesis could deteriorate quickly.",
            "The current score should be verified against company filings and recent earnings commentary."
        ],
        "watching": [
            "Revenue growth trend",
            "Margin direction",
            "Free cash flow durability",
            "Debt and balance sheet risk",
            "Whether catalysts are actually translating into financial results"
        ],
    }

    report = {
        "symbol": symbol,
        "name": name,
        "sector": sector,
        "industry": industry,
        "price": price,
        "day_change_pct": day_change_pct,
        "market_cap": market_cap,
        "trailing_pe": trailing_pe,
        "forward_pe": forward_pe,
        "peg": peg,
        "beta": beta,
        "target_mean": target_mean,
        "target_upside_pct": pct(target_upside) if target_upside is not None else None,
        "revenue_growth_pct": pct(revenue_growth) if revenue_growth is not None else None,
        "earnings_growth_pct": pct(earnings_growth) if earnings_growth is not None else None,
        "profit_margin_pct": pct(profit_margin) if profit_margin is not None else None,
        "roe_pct": pct(roe) if roe is not None else None,
        "business_quality": business_quality,
        "opportunity": opportunity,
        "business_label": score_to_label(business_quality),
        "opportunity_label": score_to_label(opportunity),
        "decision": decision,
        "rating_source": "Automated prototype rating",
        "business_breakdown": [
            ("Financial Strength", financial_strength, 30),
            ("Growth Potential", growth_potential, 20),
            ("Competitive Position", competitive_position, 15),
            ("Catalysts & Opportunities", catalysts, 15),
            ("Valuation", valuation, 10),
            ("Risk Management", risk_management, 10),
        ],
        "opportunity_breakdown": [
            ("Upside Potential", upside_potential, 25),
            ("Catalyst Strength", catalyst_strength, 20),
            ("Expectations Gap", expectations_gap, 15),
            ("Execution Probability", execution_probability, 15),
            ("Risk/Reward Balance", risk_reward, 15),
            ("Timing & Momentum", timing_momentum, 10),
        ],
        "thesis": f"{name} receives a preliminary Thesis report based on available market and financial data. The Business Quality Rating reflects company fundamentals, while the Opportunity Rating reflects upside, valuation, catalysts, timing, and risk/reward.",
        "why_like": why_like,
        "risks": risks,
        "change_opinion": [
            "Revenue growth weakens materially.",
            "Margins decline for multiple reporting periods.",
            "Debt or cash flow trends deteriorate.",
            "The company loses competitive position in its core market."
        ],
        "full_report": full_report,
        "app_version": APP_VERSION,
        "last_reviewed": LAST_REVIEWED,
        "data_warning": "Ratings are research estimates generated from public market data and editorial inputs. Verify figures against company filings before making an investment decision.",
    }

    return apply_top_opportunity_display(report)


@app.template_filter("fmt_money")
def fmt_money(value):
    value = clean_number(value)
    if value is None:
        return "N/A"
    abs_v = abs(value)
    if abs_v >= 1_000_000_000_000:
        return f"${value/1_000_000_000_000:.2f}T"
    if abs_v >= 1_000_000_000:
        return f"${value/1_000_000_000:.2f}B"
    if abs_v >= 1_000_000:
        return f"${value/1_000_000:.2f}M"
    return f"${value:,.2f}"


@app.template_filter("fmt_num")
def fmt_num(value):
    value = clean_number(value)
    return "N/A" if value is None else f"{value:,.2f}"


@app.template_filter("fmt_pct")
def fmt_pct(value):
    value = clean_number(value)
    return "N/A" if value is None else f"{value:+.2f}%"


@app.route("/top-opportunities")
def top_opportunities():
    return render_template("top_opportunities.html", opportunities=TOP_OPPORTUNITIES, last_reviewed=LAST_REVIEWED)


@app.route("/api/suggest")
def suggest():
    query = request.args.get("q", "")
    if len(query.strip()) < 2:
        return jsonify([])
    return jsonify(get_cached_suggestions(query))


@app.route("/health")
def health():
    return jsonify({"status": "ok", "version": APP_VERSION})


@app.route("/methodology")
def methodology():
    return render_template("methodology.html", last_reviewed=LAST_REVIEWED)


@app.route("/disclosures")
def disclosures():
    return render_template("disclosures.html", last_reviewed=LAST_REVIEWED)


@app.route("/")
def home():
    return render_template("index.html", report=None, error=None, query="")


@app.route("/search")
def search():
    query = request.args.get("q", "").strip()
    if not query:
        return render_template("index.html", report=None, error="Enter a company name or ticker.", query=query)

    try:
        report = get_cached_report(query)
        return render_template("index.html", report=report, error=None, query=query)
    except Exception as exc:
        return render_template("index.html", report=None, error=f"Research failed: {exc}", query=query)


@app.route("/how-to-invest")
def how_to_invest():
    return render_template("how_to_invest.html")


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG") == "1",
    )
