"""Tesis de José (05-12-2026): núcleo 90% índice + satélite 10% en la cadena de los chips. Papel.

Pedido: 100.000 CLP al mes; 90% a un índice clásico (SPY, equivalente a VOO) y 10% a empresas de la cadena de
valor de los chips (fabricación, memoria, equipos, obleas, minería), mirando hacia atrás 3, 6, 12, 24, 36, 60,
84 y 120 meses.

ADVERTENCIA DE DISEÑO (se informa en el resultado): elegir "las que le ganaron al índice" mirando hoy hacia
atrás es sesgo de retrospectiva: por construcción, esa cesta gana en el pasado. Por eso se calculan cestas
lado a lado:
  A. Cadena comprable en Racional Stocks (EE.UU.), elegida por su ROL, no por su retorno.
  B. Cadena completa (incluye empresas de Corea, Japón, Alemania y Taiwán que probablemente NO están en Racional).
  C. Retrospectiva: de A∪B, solo las que le ganaron al SPY en los últimos 10 años (lo que pidió José; sesgada).
  D. Cuántica pura (IONQ, RGTI, QBTS), porque José la mencionó.
  0. Referencia: 100% SPY.

Mecánica: aporte al cierre de cada mes, de los W meses anteriores al último mes completo; se valoriza al cierre
del último mes. CLP→USD con CLP=X de Yahoo, menos 0,99% de cambio (Racional Free) en cada aporte. El 10% del
satélite se reparte en partes iguales entre las empresas que ya cotizaban ese mes. Sin rebalanceo, sin
impuestos, sin spread (la comisión por operación de Racional es 0). Precios ajustados por dividendos y splits.
Acciones fuera de EE.UU. pasan a USD con su tipo de cambio de Yahoo del mismo mes.

Uso (GitHub Actions; Yahoo no responde desde la sesión de Claude): python analisis/tesis_chips.py salida.json
"""
from __future__ import annotations

import json
import sys
import time
from datetime import date, datetime

import pandas as pd
import yfinance as yf

APORTE = 100_000
NUCLEO = 0.90
FX_COSTO = 0.0099
VENTANAS = [3, 6, 12, 24, 36, 60, 84, 120]

ROL = {
    "TSM": "TSMC · fabrica los chips (ADR en EE.UU.)",
    "ASML": "ASML · máquinas de litografía (ADR en EE.UU.)",
    "MU": "Micron · memoria (par de Hynix y Samsung en EE.UU.)",
    "AMAT": "Applied Materials · equipos de fabricación",
    "ENTG": "Entegris · materiales y químicos para chips",
    "FCX": "Freeport-McMoRan · cobre",
    "MP": "MP Materials · tierras raras (cotiza desde 2020)",
    "005930.KS": "Samsung Electronics · memoria y fabricación (Corea)",
    "000660.KS": "SK Hynix · memoria HBM (Corea)",
    "4063.T": "Shin-Etsu · obleas de silicio (Japón)",
    "3436.T": "SUMCO · obleas de silicio (Japón)",
    "WAF.DE": "Siltronic · obleas de silicio (Alemania)",
    "6488.TWO": "GlobalWafers · obleas de silicio (Taiwán)",
    "IONQ": "IonQ · computación cuántica (cotiza desde 2021)",
    "RGTI": "Rigetti · computación cuántica (desde 2022)",
    "QBTS": "D-Wave · computación cuántica (desde 2022)",
}
A = ["TSM", "ASML", "MU", "AMAT", "ENTG", "FCX", "MP"]
B = A + ["005930.KS", "000660.KS", "4063.T", "3436.T", "WAF.DE", "6488.TWO"]
D = ["IONQ", "RGTI", "QBTS"]
FX_LOCAL = {".KS": "KRW=X", ".T": "JPY=X", ".DE": "EUR=X", ".TWO": "TWD=X"}


def bajar(tks):
    for intento in range(3):
        try:
            d = yf.download(tks, start="2014-06-01", auto_adjust=True, progress=False, threads=True)["Close"]
            return d.resample("ME").last()
        except Exception as e:
            print("yahoo reintento", e, file=sys.stderr)
            time.sleep(5 * (intento + 1))
    raise SystemExit("Yahoo no respondió")


def main(salida):
    fx = ["CLP=X"] + sorted(set(FX_LOCAL.values()))
    P = bajar(["SPY"] + B + D + fx)
    hoy = pd.Timestamp(date.today())
    if P.index[-1].to_period("M") == hoy.to_period("M"):
        P = P.iloc[:-1]
    # precios en USD
    U = pd.DataFrame(index=P.index)
    for t in ["SPY"] + B + D:
        suf = next((s for s in FX_LOCAL if t.endswith(s)), None)
        U[t] = P[t] / P[FX_LOCAL[suf]] if suf else P[t]
    clp = P["CLP=X"].ffill()
    ult = U.index[-1]

    # C: retrospectiva (sesgada a propósito): de B, las que le ganaron al SPY en los últimos 120 meses o desde que cotizan
    ini = U.index[-121]
    def total(t, desde):
        s = U[t].loc[desde:].dropna()
        return s.iloc[-1] / s.iloc[0] - 1 if len(s) > 1 else None
    spy10 = total("SPY", ini)
    retro = {}
    for t in B:
        s = U[t].loc[ini:].dropna()
        if len(s) < 13:
            continue
        r = total(t, s.index[0]); rs = U["SPY"].iloc[-1] / U["SPY"].loc[s.index[0]] - 1
        retro[t] = {"desde": s.index[0].strftime("%Y-%m"), "total": round(r * 100, 1), "spy_mismo_periodo": round(rs * 100, 1), "le_gano": bool(r > rs)}
    C = [t for t, v in retro.items() if v["le_gano"]]

    cestas = {"0": ("100% SPY (referencia)", []), "A": ("Cadena comprable en Racional (EE.UU.)", A),
              "B": ("Cadena completa (incluye no comprables)", B), "C": ("Retrospectiva: las que ya le ganaron (sesgada)", C),
              "D": ("Cuántica pura", D)}

    def simular(W, sat):
        idx = U.index
        s = len(idx) - 1 - W
        if s < 0:
            return None
        acc = {}  # ticker -> acciones
        aportado = 0.0
        for i in range(s, len(idx) - 1):
            t = idx[i]
            usd = APORTE / clp.loc[t] * (1 - FX_COSTO)
            aportado += APORTE
            disp = [x for x in sat if not pd.isna(U.at[t, x])]
            pn = usd * (NUCLEO if disp else 1.0)
            acc["SPY"] = acc.get("SPY", 0) + pn / U.at[t, "SPY"]
            for x in disp:
                acc[x] = acc.get(x, 0) + usd * (1 - NUCLEO) / len(disp) / U.at[t, x]
        val_usd = sum(q * (U.at[ult, x] if not pd.isna(U.at[ult, x]) else 0) for x, q in acc.items())
        sat_usd = sum(q * U.at[ult, x] for x, q in acc.items() if x != "SPY" and not pd.isna(U.at[ult, x]))
        valor = val_usd * clp.loc[ult]
        return {"aportes": W, "aportado": round(aportado), "valor": round(valor), "ganancia": round(valor - aportado),
                "ganancia_pct": round((valor / aportado - 1) * 100, 2), "satelite_valor": round(sat_usd * clp.loc[ult])}

    res = {}
    for W in VENTANAS:
        fila = {}
        for k, (nom, sat) in cestas.items():
            fila[k] = simular(W, sat)
        base = fila["0"]["valor"] if fila["0"] else None
        for k in fila:
            if fila[k] and base:
                fila[k]["vs_spy"] = fila[k]["valor"] - base
        res[str(W)] = fila

    # retorno por empresa en cada ventana (USD, precio de inicio a fin)
    por_empresa = {}
    for t in B + D:
        por_empresa[t] = {}
        for W in VENTANAS:
            i0 = len(U.index) - 1 - W
            a, b = U[t].iloc[i0], U[t].iloc[-1]
            por_empresa[t][str(W)] = None if pd.isna(a) or pd.isna(b) else round((b / a - 1) * 100, 1)
    spy_ret = {str(W): round((U["SPY"].iloc[-1] / U["SPY"].iloc[len(U.index) - 1 - W] - 1) * 100, 1) for W in VENTANAS}
    clp_ret = {str(W): round((clp.iloc[-1] / clp.iloc[len(U.index) - 1 - W] - 1) * 100, 1) for W in VENTANAS}

    out = {"generado": datetime.utcnow().isoformat(timespec="minutes") + "Z", "ultimo_mes": ult.strftime("%Y-%m"),
           "aporte_clp": APORTE, "nucleo": NUCLEO, "fx_costo_pct": FX_COSTO * 100, "ventanas": VENTANAS,
           "cestas": {k: {"nombre": v[0], "tickers": v[1]} for k, v in cestas.items()}, "rol": ROL,
           "retrospectiva": retro, "spy_10a_pct": round(spy10 * 100, 1), "resultados": res,
           "por_empresa": por_empresa, "spy_retorno": spy_ret, "dolar_clp_cambio": clp_ret,
           "dolar_clp_ultimo": round(float(clp.iloc[-1]), 1)}
    json.dump(out, open(salida, "w"), ensure_ascii=False, indent=1)
    print("listo", salida)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tesis_chips.json")
