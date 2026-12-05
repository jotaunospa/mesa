"""Mesa 2: prueba histórica de tres estrategias de plazo largo (papel; medición, no recomendación).

Fijado ANTES de correr por primera vez (commit de este archivo, 04-12-2026, antes de ver un solo resultado).
Si después se cambia una regla, un parámetro o el criterio, el informe tiene que decirlo y la prueba
fuera de muestra (2021–2026) deja de servir para esa versión.

Por qué: el ciclo de la Mesa (ventana 09:35–10:15 en small caps) terminó el 04-12 con el criterio de
detención cumplido. El costo por operación y el ruido de minutos se comían todo. Aquí se cambia el plazo
(semanas a meses), el universo (S&P 500) y la vara: NO basta con ganar plata; hay que ganarle a comprar
el SPY y no hacer nada, después de costos.

UNIVERSO: miembros del S&P 500 en cada fecha, del archivo de componentes históricos del repositorio
público fja05680/sp500 (fecha → lista de tickers). Cambio de fuente el 04-12, ANTES de ver resultados:
Wikipedia ya no trae la tabla de cambios en esa página. Si ese archivo no responde, se usa la lista
actual de Wikipedia y el informe lo marca (sesgo de supervivencia mucho mayor). Imperfecto: hay huecos y
Yahoo no tiene precio de muchas empresas que salieron (quiebras, compras). Lo que no tiene precio queda
fuera, y eso deja un sesgo de supervivencia que favorece a las estrategias. Se informa la cobertura por mes.

PRECIOS: Yahoo, diario, ajustado por dividendos y splits (auto_adjust). Cierre del último día hábil de
cada mes. Caja: BIL (letras del Tesoro) desde 2007-06; antes, 0%.

COSTOS (supuestos declarados): Racional no cobra por operación (racional.cl/precios, 29-11). Se cobra
0,05% por lado como spread de una acción grande. No se cuenta el tipo de cambio (0,99% al depositar,
igual para todas las estrategias y para el SPY) ni impuestos.

ESTRATEGIAS (rebalanceo al cierre del último día hábil de cada mes; se mantiene el mes siguiente):
1. Momentum 12-1: entre los miembros del momento con precio 12 y 1 meses atrás, las 10 con mayor retorno
   de t-12 a t-1 (se salta el último mes). Pesos iguales.
2. Tendencia: SPY si su cierre mensual está sobre el promedio de sus últimos 10 cierres mensuales
   (incluido el actual); si no, caja (BIL).
3. Insiders: compras en bolsa (Formulario 4, código P, adquisición) de directores o ejecutivos (no solo
   dueños de 10%), de empresas miembro del S&P 500 en la fecha de presentación, sumando al menos
   US$ 50.000 por empresa en los últimos 3 meses (por fecha de PRESENTACIÓN a la SEC, que es cuando se
   hace pública). Se toman hasta 10, por monto total; 10% cada una. Lo que no se usa queda en SPY.
   Datos: "Insider Transactions Data Sets" de la SEC (trimestrales, desde 2006).

PERÍODOS: en muestra 2005-01 a 2020-12 (insiders desde 2006-04); fuera de muestra 2021-01 al último
mes completo. Noviembre de 2026 se muestra aparte (es el mes de los datos de la Mesa): un mes no dice nada.

CRITERIO (fijado antes de mirar):
- Momentum e Insiders PASAN la etapa histórica si, en 2005–2020, su retorno anual compuesto neto supera
  al del SPY Y su peor caída (máximo drawdown) no es más de 1,25 veces la del SPY. SE CONFIRMAN si en
  2021–2026 se cumplen las mismas dos condiciones, sin tocar nada.
- Tendencia busca otra cosa (proteger): PASA si su peor caída es como máximo 0,75 veces la del SPY y su
  retorno anual compuesto no queda más de 2 puntos bajo el del SPY. Se confirma igual en 2021–2026.
- Solo las que pasen y se confirmen van a papel hacia adelante (3 a 6 meses). Ninguna va a dinero real
  por este informe.
- Encaje con Racional Free (10 compras y ventas al mes): se informa el promedio de operaciones al mes.

Uso: python analisis/estrategias.py salida.json   (en GitHub Actions; Yahoo y la SEC no responden aquí)
"""
from __future__ import annotations

import io
import json
import math
import os
import sys
import time
import zipfile
from datetime import date, datetime

import pandas as pd
import requests
import yfinance as yf

INICIO_PRECIOS = "2003-12-01"
IS_FIN = "2020-12"
TOP = 10
COSTO_LADO = 0.0005
INSIDER_MIN_USD = 50_000
INSIDER_MESES = 3
UA_WEB = {"User-Agent": "Mozilla/5.0 (Mesa de Papel; investigacion personal)"}
UA_SEC = {"User-Agent": f"Mesa/0.1 ({os.environ.get('SEC_CONTACTO') or 'contacto no configurado'})"}


def yahoo(t: str) -> str:
    return t.strip().upper().replace(".", "-")


# ---------- universo ----------
def miembros_sp500():
    """Devuelve (fechas, listas, fuente): componentes por fecha, ordenados por fecha ascendente."""
    api = "https://api.github.com/repos/fja05680/sp500/contents"
    try:
        arch = {a["name"]: a["download_url"] for a in requests.get(api, headers=UA_WEB, timeout=30).json()
                if isinstance(a, dict) and a.get("download_url")}
        print("universo: archivos del repo:", sorted(arch), file=sys.stderr)
        # 1) componentes por fecha, versión actualizada; 2) inicio y fin por ticker; 3) versión base (llega a 2019)
        for nombre in sorted((n for n in arch if n.startswith("S&P 500 Historical Components") and "Updated" in n), reverse=True):
            df = pd.read_csv(io.StringIO(requests.get(arch[nombre], headers=UA_WEB, timeout=60).text))
            df.columns = [c.strip().lower() for c in df.columns]
            df["date"] = pd.to_datetime(df["date"])
            df = df.sort_values("date")
            fechas = [d.date() for d in df["date"]]
            listas = [{yahoo(x) for x in str(t).split(",") if x.strip()} for t in df["tickers"]]
            print("universo:", nombre, len(df), "fechas", fechas[0], "→", fechas[-1], "| últimos", len(listas[-1]), file=sys.stderr)
            if fechas[-1] >= date(2025, 1, 1):
                return fechas, listas, f"fja05680/sp500 ({nombre}, hasta {fechas[-1]})"
        if "sp500_ticker_start_end.csv" in arch:
            df = pd.read_csv(io.StringIO(requests.get(arch["sp500_ticker_start_end.csv"], headers=UA_WEB, timeout=60).text))
            df.columns = [c.strip().lower() for c in df.columns]
            df["start_date"] = pd.to_datetime(df["start_date"])
            df["end_date"] = pd.to_datetime(df["end_date"])
            fechas = [d.date() for d in pd.date_range("1996-01-31", date.today(), freq="ME")]
            listas = [{yahoo(r.ticker) for r in df.itertuples() if r.start_date.date() <= f and (pd.isna(r.end_date) or r.end_date.date() > f)}
                      for f in fechas]
            print("universo: sp500_ticker_start_end.csv", len(df), "tickers | últimos", len(listas[-1]), file=sys.stderr)
            return fechas, listas, "fja05680/sp500 (sp500_ticker_start_end.csv)"
    except Exception as e:
        print("universo: fja05680 falló", type(e).__name__, e, file=sys.stderr)
    html = requests.get("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", headers=UA_WEB, timeout=30).text
    t0 = pd.read_html(io.StringIO(html))[0]
    actual = {yahoo(x) for x in t0["Symbol"].dropna()}
    return [date(1990, 1, 1)], [actual], "Wikipedia, solo la lista ACTUAL (sesgo de supervivencia alto)"


def miembros_en(fecha: date, fechas: list, listas: list) -> set:
    import bisect
    i = bisect.bisect_right(fechas, fecha) - 1
    return listas[max(i, 0)]


# ---------- precios ----------
def precios(tickers: list[str]) -> pd.DataFrame:
    partes = []
    for i in range(0, len(tickers), 80):
        lote = tickers[i:i + 80]
        for intento in range(3):
            try:
                d = yf.download(lote, start=INICIO_PRECIOS, auto_adjust=True, progress=False, threads=True)["Close"]
                if isinstance(d, pd.Series):
                    d = d.to_frame(lote[0])
                partes.append(d)
                break
            except Exception as e:
                print("yahoo reintento", i, e, file=sys.stderr)
                time.sleep(5 * (intento + 1))
    df = pd.concat(partes, axis=1)
    df = df.loc[:, ~df.columns.duplicated()]
    mens = df.resample("ME").last()
    # el último mes cuenta solo si ya terminó
    hoy = pd.Timestamp(date.today())
    if mens.index[-1].to_period("M") == hoy.to_period("M"):
        mens = mens.iloc[:-1]
    return mens


# ---------- insiders ----------
sin_sec: list[str] = []


def insiders(trimestres: list[str]) -> pd.DataFrame:
    filas = []
    for q in trimestres:
        url = f"https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/{q}_form345.zip"
        r, err = None, None
        for intento in range(4):
            try:
                r = requests.get(url, headers=UA_SEC, timeout=300)
                if r.status_code == 200:
                    break
                err = f"HTTP {r.status_code}"
            except Exception as e:
                err = f"{type(e).__name__}: {e}"[:160]
            time.sleep(5 * (intento + 1))
        if not r or r.status_code != 200:
            print("sec sin", q, err, file=sys.stderr)
            sin_sec.append(f"{q}: {err}")
            continue
        z = zipfile.ZipFile(io.BytesIO(r.content))
        leer = lambda n, cols: pd.read_csv(z.open(n), sep="\t", usecols=cols, dtype=str, low_memory=False)
        sub = leer("SUBMISSION.tsv", ["ACCESSION_NUMBER", "FILING_DATE", "ISSUERTRADINGSYMBOL", "DOCUMENT_TYPE"])
        own = leer("REPORTINGOWNER.tsv", ["ACCESSION_NUMBER", "RPTOWNER_RELATIONSHIP"])
        tr = leer("NONDERIV_TRANS.tsv", ["ACCESSION_NUMBER", "TRANS_CODE", "TRANS_SHARES", "TRANS_PRICEPERSHARE",
                                          "TRANS_ACQUIRED_DISP_CD"])
        tr = tr[(tr.TRANS_CODE == "P") & (tr.TRANS_ACQUIRED_DISP_CD == "A")]
        own = own[own.RPTOWNER_RELATIONSHIP.fillna("").str.contains("Director|Officer", case=False)]
        sub = sub[sub.DOCUMENT_TYPE.isin(["4", "4/A"])]
        m = tr.merge(sub, on="ACCESSION_NUMBER").merge(own[["ACCESSION_NUMBER"]].drop_duplicates(), on="ACCESSION_NUMBER")
        m["usd"] = pd.to_numeric(m.TRANS_SHARES, errors="coerce") * pd.to_numeric(m.TRANS_PRICEPERSHARE, errors="coerce")
        m["fecha"] = pd.to_datetime(m.FILING_DATE, format="%d-%b-%Y", errors="coerce")
        m["tk"] = m.ISSUERTRADINGSYMBOL.fillna("").map(yahoo)
        filas.append(m[["fecha", "tk", "usd"]].dropna())
        print("sec", q, len(m), file=sys.stderr)
    return pd.concat(filas, ignore_index=True) if filas else pd.DataFrame(columns=["fecha", "tk", "usd"])


# ---------- métricas ----------
def metricas(r: pd.Series, spy: pd.Series | None = None) -> dict:
    r = r.dropna()
    if len(r) < 2:
        return {}
    eq = (1 + r).cumprod()
    años = len(r) / 12
    cagr = eq.iloc[-1] ** (1 / años) - 1
    dd = (eq / eq.cummax() - 1).min()
    vol = r.std() * math.sqrt(12)
    out = {"meses": len(r), "cagr": round(cagr * 100, 2), "total": round((eq.iloc[-1] - 1) * 100, 1),
           "vol": round(vol * 100, 2), "max_dd": round(dd * 100, 2), "peor_mes": round(r.min() * 100, 2),
           "mejor_mes": round(r.max() * 100, 2), "sharpe": round(r.mean() / r.std() * math.sqrt(12), 2) if r.std() else None}
    if spy is not None:
        s = spy.reindex(r.index)
        out["meses_gana_spy"] = f"{int((r > s).sum())} de {len(r)}"
        # ventanas de 36 meses
        er, es = (1 + r).rolling(36).apply(lambda x: x.prod()), (1 + s).rolling(36).apply(lambda x: x.prod())
        v = (er > es).dropna()
        out["ventanas36_gana"] = f"{int(v.sum())} de {len(v)}" if len(v) else None
    return out


def evaluar(m_is, spy_is, m_os, spy_os, tipo):
    def cumple(m, s):
        if not m or not s:
            return None
        if tipo == "proteger":
            return m["max_dd"] >= 0.75 * s["max_dd"] and m["cagr"] >= s["cagr"] - 2
        return m["cagr"] > s["cagr"] and m["max_dd"] >= 1.25 * s["max_dd"]
    b = lambda x: None if x is None else bool(x)
    pasa, conf = b(cumple(m_is, spy_is)), b(cumple(m_os, spy_os))
    estado = "no pasa" if pasa is False else ("pasa y se confirma" if conf else "pasa pero no se confirma") if pasa else "sin dato"
    return {"pasa_historica": pasa, "se_confirma": conf, "estado": estado}


def main(salida: str):
    t0 = time.time()
    fechas_u, listas_u, fuente_u = miembros_sp500()
    desde_u = date(2003, 12, 1)
    todos = set(miembros_en(desde_u, fechas_u, listas_u)).union(*[l for f, l in zip(fechas_u, listas_u) if f >= desde_u])
    tickers = sorted(todos | {"SPY", "BIL"})
    P = precios(tickers)
    meses = P.index
    R = P.pct_change(fill_method=None)
    spy_r = R["SPY"]
    bil_r = R["BIL"].fillna(0) if "BIL" in R else pd.Series(0, index=meses)

    # universo por mes y cobertura
    miembros, cobertura = {}, {}
    for t in meses:
        s = miembros_en(t.date(), fechas_u, listas_u)
        con = {x for x in s if x in P.columns and not pd.isna(P.at[t, x])}
        miembros[t] = con
        cobertura[t.strftime("%Y-%m")] = round(len(con) / max(len(s), 1) * 100, 1)

    res = {}

    # 1. Momentum 12-1
    ret, ops, carteras, prev = {}, {}, {}, set()
    for i in range(12, len(meses)):
        t, t1, t12 = meses[i], meses[i - 1], meses[i - 12]
        cand = [x for x in miembros[t] if not pd.isna(P.at[t1, x]) and not pd.isna(P.at[t12, x]) and P.at[t12, x] > 0]
        score = sorted(((P.at[t1, x] / P.at[t12, x] - 1, x) for x in cand), reverse=True)[:TOP]
        sel = {x for _, x in score}
        carteras[t.strftime("%Y-%m")] = [x for _, x in score]
        if i + 1 >= len(meses):
            break  # cartera del último mes cerrado: se muestra, todavía no tiene retorno
        tn = meses[i + 1]
        rr = [(P.at[tn, x] / P.at[t, x] - 1) if not pd.isna(P.at[tn, x]) else 0.0 for x in sel]
        cambio = len(sel - prev) + len(prev - sel)
        costo = (cambio / (2 * TOP)) * 2 * COSTO_LADO if prev else COSTO_LADO
        ret[tn] = (sum(rr) / len(rr) if rr else 0.0) - costo
        ops[tn] = cambio if prev else len(sel)
        prev = sel
    res["momentum"] = (pd.Series(ret), pd.Series(ops), carteras)

    # 2. Tendencia
    ret, ops, carteras, dentro = {}, {}, {}, None
    for i in range(9, len(meses)):
        t = meses[i]
        sma = P["SPY"].iloc[i - 9:i + 1].mean()
        en = bool(P.at[t, "SPY"] > sma)
        carteras[t.strftime("%Y-%m")] = [f"SPY (cierre {P.at[t, 'SPY']:.2f} sobre promedio 10 m {sma:.2f})"] if en else [f"BIL, caja (SPY {P.at[t, 'SPY']:.2f} bajo promedio 10 m {sma:.2f})"]
        if i + 1 >= len(meses):
            break
        tn = meses[i + 1]
        cambio = dentro is not None and en != dentro
        ret[tn] = (spy_r.at[tn] if en else bil_r.at[tn]) - (2 * COSTO_LADO if cambio else 0)
        ops[tn] = 2 if cambio else 0
        dentro = en
    res["tendencia"] = (pd.Series(ret), pd.Series(ops), carteras)

    # 3. Insiders
    hoy = date.today()
    trimestres = [f"{y}q{q}" for y in range(2006, hoy.year + 1) for q in range(1, 5) if (y, q) <= (hoy.year, (hoy.month - 1) // 3 + 1)]
    ins = insiders(trimestres)
    ret, ops, carteras, prev = {}, {}, {}, set()
    cobertura_ins = {}
    for i in range(len(meses)):
        t = meses[i]
        if t < pd.Timestamp("2006-04-30"):
            continue
        desde = t - pd.DateOffset(months=INSIDER_MESES)
        v = ins[(ins.fecha > desde) & (ins.fecha <= t)]
        v = v[v.tk.isin(miembros[t])]
        tot = v.groupby("tk").usd.sum()
        tot = tot[tot >= INSIDER_MIN_USD].sort_values(ascending=False).head(TOP)
        sel = set(tot.index)
        carteras[t.strftime("%Y-%m")] = [f"{x} (US$ {tot[x] / 1e6:.2f} M)" for x in tot.index]
        cobertura_ins[t.strftime("%Y-%m")] = len(sel)
        if i + 1 >= len(meses):
            break
        tn = meses[i + 1]
        rr = [(P.at[tn, x] / P.at[t, x] - 1) if not pd.isna(P.at[tn, x]) else 0.0 for x in sel]
        peso = len(sel) / TOP
        cambio = len(sel - prev) + len(prev - sel)
        costo = (cambio / (2 * TOP)) * 2 * COSTO_LADO
        ret[tn] = (sum(rr) / TOP if rr else 0.0) + (1 - peso) * spy_r.at[tn] - costo
        ops[tn] = cambio
        prev = sel
    res["insiders"] = (pd.Series(ret), pd.Series(ops), carteras)

    # métricas por período
    def corte(s, a, b):
        s = s.dropna()
        return s[(s.index.strftime("%Y-%m") >= a) & (s.index.strftime("%Y-%m") <= b)]

    ult = meses[-1].strftime("%Y-%m")
    out = {"generado": datetime.utcnow().isoformat(timespec="minutes") + "Z", "ultimo_mes": ult,
           "duracion_s": None, "parametros": {"top": TOP, "costo_lado_pct": COSTO_LADO * 100,
                                               "insider_min_usd": INSIDER_MIN_USD, "insider_meses": INSIDER_MESES},
           "fuente_universo": fuente_u, "cobertura_universo_pct": cobertura, "insiders_por_mes": cobertura_ins,
           "n_registros_insider": int(len(ins)), "trimestres_sec_faltantes": sin_sec,
           "insider_ultima_fecha": None if ins.empty else str(ins.fecha.max().date()), "estrategias": {}}
    for nombre, (r, ops, carteras) in res.items():
        a_is = "2006-05" if nombre == "insiders" else "2005-01"
        tipo = "proteger" if nombre == "tendencia" else "ganar"
        r_is, s_is = corte(r, a_is, IS_FIN), corte(spy_r, a_is, IS_FIN)
        r_os, s_os = corte(r, "2021-01", ult), corte(spy_r, "2021-01", ult)
        m_is, ms_is = metricas(r_is, s_is), metricas(s_is)
        m_os, ms_os = metricas(r_os, s_os), metricas(s_os)
        nov = r.get(pd.Timestamp("2026-11-30"))
        out["estrategias"][nombre] = {
            "tipo": tipo,
            "en_muestra": {"desde": a_is, "hasta": IS_FIN, "estrategia": m_is, "spy": ms_is},
            "fuera_muestra": {"desde": "2021-01", "hasta": ult, "estrategia": m_os, "spy": ms_os},
            "veredicto": evaluar(m_is, ms_is, m_os, ms_os, tipo),
            "ops_mes_promedio": round(float(ops.mean()), 2) if len(ops) else None,
            "ops_mes_max": int(ops.max()) if len(ops) else None,
            "meses_sobre_10_ops": int((ops > 10).sum()) if len(ops) else None,
            "noviembre_2026": None if nov is None or pd.isna(nov) else round(float(nov) * 100, 2),
            "curva": {k.strftime("%Y-%m"): round(float(v), 5) for k, v in r.dropna().items()},
            "cartera_actual": carteras.get(ult, []),
            "cartera_mes": ult,
        }
    out["spy_curva"] = {k.strftime("%Y-%m"): round(float(v), 5) for k, v in spy_r.dropna().items() if k.year >= 2005}
    nov_spy = spy_r.get(pd.Timestamp("2026-11-30"))
    out["spy_noviembre_2026"] = None if nov_spy is None or pd.isna(nov_spy) else round(float(nov_spy) * 100, 2)
    out["duracion_s"] = round(time.time() - t0)
    json.dump(out, open(salida, "w"), ensure_ascii=False, indent=1)
    print("listo", salida, out["duracion_s"], "s")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "estrategias.json")
