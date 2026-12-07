"""Rendimiento actual de los "bundles" de apuesta a futuro de José (07-12-2026). Papel; describe, no predice.

Para cada ticker: retorno de precio (ajustado por dividendos) a 1, 3, 6, 12 y 36 meses y en lo que va del año,
peor caída desde máximo en 12 meses, volatilidad anual (12 meses, diaria), y lo mismo para el SPY como vara.
Fecha de corte: último cierre disponible en Yahoo.

Uso (GitHub Actions): python analisis/bundles.py salida.json
"""
import json
import math
import sys
from datetime import datetime

import pandas as pd
import yfinance as yf

TICKERS = ["SPY",
           "SPCX", "RKLB", "ASTS", "PL", "LUNR", "SPCE", "UFO", "ARKX",
           "NVDA", "AMD", "AVGO", "TSM", "INTC", "SMH",
           "IONQ", "RGTI", "QBTS", "IBM", "QTUM",
           "LMT", "NOC", "RTX", "LHX", "ITA",
           "GOOGL", "AMZN"]


def main(salida):
    d = yf.download(TICKERS, period="4y", auto_adjust=True, progress=False, threads=True)["Close"]
    fin = d.index[-1]
    out = {"corte": fin.strftime("%Y-%m-%d"), "generado": datetime.utcnow().isoformat(timespec="minutes") + "Z", "t": {}}
    for t in TICKERS:
        s = d[t].dropna() if t in d else pd.Series(dtype=float)
        if s.empty:
            out["t"][t] = {"error": "Yahoo no trajo precios"}
            continue
        def ret(meses):
            ini = fin - pd.DateOffset(months=meses)
            a = s[s.index <= ini]
            return None if a.empty else round((s.iloc[-1] / a.iloc[-1] - 1) * 100, 1)
        ytd0 = s[s.index < pd.Timestamp(fin.year, 1, 1)]
        u12 = s[s.index > fin - pd.DateOffset(months=12)]
        r = u12.pct_change().dropna()
        out["t"][t] = {
            "precio": round(float(s.iloc[-1]), 2), "desde": s.index[0].strftime("%Y-%m-%d"),
            "r1m": ret(1), "r3m": ret(3), "r6m": ret(6), "r12m": ret(12), "r36m": ret(36),
            "ytd": None if ytd0.empty else round((s.iloc[-1] / ytd0.iloc[-1] - 1) * 100, 1),
            "caida12m": round(float((u12 / u12.cummax() - 1).min()) * 100, 1) if len(u12) else None,
            "desde_max": round(float(s.iloc[-1] / s.max() - 1) * 100, 1),
            "vol12m": round(float(r.std() * math.sqrt(252)) * 100, 1) if len(r) > 20 else None,
        }
    json.dump(out, open(salida, "w"), ensure_ascii=False, indent=1)
    print("listo", salida, out["corte"])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "bundles.json")
