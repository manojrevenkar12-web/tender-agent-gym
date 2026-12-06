"""Ports the gym's shippers and carriers use: UN/LOCODE, the names people actually write, and the trade region."""
from __future__ import annotations

PORTS = {
    # code: (name, region, aliases)
    "CNSHA": ("Shanghai", "asia", ["Shanghai, CN", "Shang hai", "SHA", "Shanghai port", "上海"]),
    "CNNGB": ("Ningbo", "asia", ["Ningbo-Zhoushan", "Ningbo CN", "NGB", "Ningpo"]),
    "CNYTN": ("Yantian", "asia", ["Shenzhen Yantian", "Yantian, Shenzhen", "YTN", "Shenzhen"]),
    "CNTAO": ("Qingdao", "asia", ["Tsingtao", "Qingdao CN", "TAO"]),
    "SGSIN": ("Singapore", "asia", ["Singapore port", "SIN", "SG Singapore"]),
    "KRPUS": ("Busan", "asia", ["Pusan", "Busan KR", "PUS"]),
    "VNSGN": ("Ho Chi Minh City", "asia", ["Saigon", "HCMC", "Cat Lai", "Ho Chi Minh"]),
    "INNSA": ("Nhava Sheva", "asia", ["JNPT", "Jawaharlal Nehru", "Mumbai (Nhava Sheva)", "Nhava Sheva IN"]),
    "NLRTM": ("Rotterdam", "europe", ["Rotterdam NL", "RTM", "Rotterdam port", "Port of Rotterdam"]),
    "DEHAM": ("Hamburg", "europe", ["Hamburg DE", "HAM", "Hamburg (DE)", "Hafen Hamburg"]),
    "BEANR": ("Antwerp", "europe", ["Antwerpen", "Anvers", "ANR", "Antwerp-Bruges"]),
    "GBFXT": ("Felixstowe", "europe", ["Felixstowe UK", "FXT", "Felixstowe GB"]),
    "FRLEH": ("Le Havre", "europe", ["Havre", "LEH", "Le Havre FR"]),
    "ESVLC": ("Valencia", "europe", ["Valencia ES", "VLC", "València"]),
    "ITGOA": ("Genoa", "europe", ["Genova", "GOA", "Genoa IT"]),
    "PLGDN": ("Gdansk", "europe", ["Gdańsk", "GDN", "Danzig"]),
    "USLAX": ("Los Angeles", "america", ["LA", "Los Angeles CA", "LAX", "San Pedro"]),
    "USLGB": ("Long Beach", "america", ["Long Beach CA", "LGB"]),
    "USNYC": ("New York", "america", ["New York/New Jersey", "NY/NJ", "Newark", "NYC"]),
    "USSAV": ("Savannah", "america", ["Savannah GA", "SAV"]),
    "USHOU": ("Houston", "america", ["Houston TX", "HOU"]),
    "BRSSZ": ("Santos", "america", ["Santos BR", "SSZ"]),
    "AEJEA": ("Jebel Ali", "mideast", ["Dubai", "Jebel Ali UAE", "JEA", "Dubai (Jebel Ali)"]),
    "ZADUR": ("Durban", "africa", ["Durban ZA", "DUR"]),
    "AUSYD": ("Sydney", "oceania", ["Sydney AU", "Port Botany", "SYD"]),
}

# Base cost of a 40' dry container between regions (EUR); the gym's market moves around these.
TRADE_BASE = {
    ("asia", "europe"): 2100, ("asia", "america"): 2400, ("asia", "mideast"): 900, ("asia", "africa"): 1700,
    ("asia", "oceania"): 1300, ("asia", "asia"): 600, ("europe", "america"): 1900, ("europe", "mideast"): 1300,
    ("europe", "africa"): 1600, ("europe", "oceania"): 2600, ("europe", "europe"): 700,
    ("america", "mideast"): 2300, ("america", "africa"): 2400, ("america", "oceania"): 2700,
    ("america", "america"): 1000, ("mideast", "africa"): 1100, ("mideast", "oceania"): 1500,
    ("mideast", "mideast"): 500, ("africa", "oceania"): 1700, ("africa", "africa"): 800, ("oceania", "oceania"): 700,
}


def region(code: str) -> str:
    return PORTS[code][1]


def trade(a: str, b: str) -> tuple[str, str]:
    ra, rb = region(a), region(b)
    return (ra, rb) if (ra, rb) in TRADE_BASE else (rb, ra)
