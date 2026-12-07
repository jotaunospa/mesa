"""¿Cuánto fuera del índice? Barrido del peso del satélite de chips (José, 07-12-2026). Papel.

Mismo esquema que tesis_chips.py (100.000 CLP al mes, 0,99% de cambio, sin rebalanceo, en pesos), pero
variando el peso del satélite: 0, 10, 15, 20, 25, 30, 40, 50, 75 y 100%. Para cada peso y ventana se informa
el valor final y el riesgo del camino:
- peor caída de la cuenta desde su máximo (en pesos, incluye los aportes; es lo que José habría visto);
- peor caída del "valor de cada peso invertido" (retorno ponderado en el tiempo, sin el efecto de los aportes);
- peor año (12 meses) de ese mismo retorno; volatilidad anual.

ADVERTENCIA: buscar "el peso de mayor rendimiento" mirando hacia atrás siempre da "lo más posible en lo que
más subió". Es sesgo de retrospectiva al cuadrado (se eligió el tema y el peso sabiendo el final).
Por eso se agrega un CONTROL: la misma cadena de los chips, elegida igual por su rol, pero empezando en enero de
2000 (cuando también era el tema obvio): Intel, Cisco, Texas Instruments, Applied Materials, KLA, Micron,
Qualcomm, ASML y TSMC, 10 años (2000-01 a 2009-12) y 13 años (a 2012-12). En USD (100 USD al mes), sin cambio.

Uso (GitHub Actions): python analisis/tesis_pesos.py salida.json
"""
from __future__ import annotations

import json
import math
import sys
from datetime import date, datetime

import pandas as pd
import yfinance as yf

sys.path.insert(0, __import__("os").path.dirname(__file__))
import tesis_chips as T

PESOS = [0, 10, 15, 20, 25, 30, 40, 50, 75, 100]
CONTROL_2000 = ["INTC", "CSCO", "TXN", "AMAT", "KLAC", "MU", "QCOM", "ASML", "TSM"]


def camino(U, conv, idx_aportes, idx_fin, sat, w, aporte, fx_costo):
    """Simula aportes y devuelve (aportado, valor final, serie de valor, serie de retorno ponderado en el tiempo)."""
    acc, aportado, valores, twr = {}, 0.0, [], []
    idx = U.index
    i0 = idx.get_loc(idx_aportes[0]); i1 = idx.get_loc(idx_fin)
    prev_val = None
    for i in range(i0, i1 + 1):
        t = idx[i]
        val_antes = sum(q * U.at[t, x] for x, q in acc.items() if not pd.isna(U.at[t, x]))
        if prev_val:
            twr.append(val_antes / prev_val - 1)
        if t in idx_aportes:
            usd = aporte / conv(t) * (1 - fx_costo)
            aportado += aporte
            disp = [x for x in sat if not pd.isna(U.at[t, x])] if w > 0 else []
            ws = (w / 100) if disp else 0.0
            if ws < 1:
                acc["SPY"] = acc.get("SPY", 0) + usd * (1 - ws) / U.at[t, "SPY"]
            for x in disp:
                acc[x] = acc.get(x, 0) + usd * ws / len(disp) / U.at[t, x]
        val = sum(q * U.at[t, x] for x, q in acc.items() if not pd.isna(U.at[t, x]))
        valores.append(val)
        prev_val = val
    return aportado, valores, twr


def riesgo(valores_local, twr):
    s = pd.Series(valores_local)
    dd_cuenta = float((s / s.cummax() - 1).min()) if len(s) else 0.0
    r = pd.Series(twr)
    eq = (1 + r).cumprod()
    dd_twr = float((eq / eq.cummax() - 1).min()) if len(eq) else 0.0
    peor12 = float(((1 + r).rolling(12).apply(lambda x: x.prod()) - 1).min()) if len(r) >= 12 else None
    vol = float(r.std() * math.sqrt(12)) if len(r) > 2 else None
    cagr = float(eq.iloc[-1] ** (12 / len(r)) - 1) if len(r) >= 12 else None
    return {"caida_cuenta_pct": round(dd_cuenta * 100, 1), "caida_twr_pct": round(dd_twr * 100, 1),
            "peor_12m_pct": None if peor12 is None or pd.isna(peor12) else round(peor12 * 100, 1),
            "vol_pct": None if vol is None else round(vol * 100, 1),
            "retorno_anual_twr_pct": None if cagr is None else round(cagr * 100, 2)}


def main(salida):
    fx = ["CLP=X"] + sorted(set(T.FX_LOCAL.values()))
    P = T.bajar(["SPY"] + T.B + fx)
    hoy = pd.Timestamp(date.today())
    if P.index[-1].to_period("M") == hoy.to_period("M"):
        P = P.iloc[:-1]
    U = pd.DataFrame(index=P.index)
    for t in ["SPY"] + T.B:
        suf = next((s for s in T.FX_LOCAL if t.endswith(s)), None)
        U[t] = P[t] / P[T.FX_LOCAL[suf]] if suf else P[t]
    clp = P["CLP=X"].ffill()
    ult = U.index[-1]

    res = {}
    for cesta, sat in (("A", T.A), ("B", T.B)):
        res[cesta] = {}
        for W in T.VENTANAS:
            idx = U.index
            s = len(idx) - 1 - W
            aportes = list(idx[s:len(idx) - 1])
            res[cesta][str(W)] = {}
            for w in PESOS:
                # valores en USD; se pasan a CLP mes a mes para la caída de la cuenta "en pesos"
                aportado, val_usd, twr = camino(U, lambda t: clp.loc[t], aportes, ult, sat, w, T.APORTE, T.FX_COSTO)
                val_clp = [v * clp.loc[idx[s + i]] for i, v in enumerate(val_usd)]
                valor = val_clp[-1]
                res[cesta][str(W)][str(w)] = {"aportado": round(aportado), "valor": round(valor),
                                              "ganancia_pct": round((valor / aportado - 1) * 100, 1),
                                              **riesgo(val_clp, twr)}
            base = res[cesta][str(W)]["0"]["valor"]
            for w in PESOS:
                res[cesta][str(W)][str(w)]["vs_spy"] = res[cesta][str(W)][str(w)]["valor"] - base

    # control 2000: en USD, 100 USD al mes, sin cambio
    d = yf.download(["SPY"] + CONTROL_2000, start="1999-11-01", end="2013-01-31", auto_adjust=True, progress=False)["Close"]
    Uc = d.resample("ME").last()
    control = {}
    for nombre, fin in (("2000-2009", "2009-12"), ("2000-2012", "2012-12")):
        idx = Uc.index
        i0 = list(idx.strftime("%Y-%m")).index("1999-12"); i1 = list(idx.strftime("%Y-%m")).index(fin)
        aportes = list(idx[i0:i1])
        control[nombre] = {}
        for w in PESOS:
            aportado, val, twr = camino(Uc, lambda t: 1.0, aportes, idx[i1], CONTROL_2000, w, 100, 0.0)
            control[nombre][str(w)] = {"aportado": round(aportado), "valor": round(val[-1], 1),
                                       "ganancia_pct": round((val[-1] / aportado - 1) * 100, 1), **riesgo(val, twr)}
        b = control[nombre]["0"]["valor"]
        for w in PESOS:
            control[nombre][str(w)]["vs_spy"] = round(control[nombre][str(w)]["valor"] - b, 1)

    out = {"generado": datetime.utcnow().isoformat(timespec="minutes") + "Z", "ultimo_mes": ult.strftime("%Y-%m"),
           "pesos": PESOS, "ventanas": T.VENTANAS, "aporte_clp": T.APORTE, "cestas": {"A": T.A, "B": T.B},
           "control_cesta": CONTROL_2000, "resultados": res, "control_2000": control,
           "dolar_clp_ultimo": round(float(clp.iloc[-1]), 1)}
    json.dump(out, open(salida, "w"), ensure_ascii=False, indent=1)
    print("listo", salida)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tesis_pesos.json")
