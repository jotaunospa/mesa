"""Costos que usan todas las mediciones (en puntos porcentuales del precio).

- Spread: el de Nasdaq de la fila (bid/ask al aparecer). Ida y vuelta paga el spread completo:
  medio spread al entrar y medio al salir.
- Deslizamiento escalonado de la Mesa, por lado: 1,5% bajo 2 USD, 1% de 2 a 5 USD, 0,5% sobre 5 USD
  (mismos valores que la Mesa y analisis/backtest.py).
- Comisión de Racional: 0 por operación (racional.cl/precios, revisado el 29-11-2026: "En ningún plan
  cobramos comisión por transacción"). Hasta el 28-11 se usaba un SUPUESTO de 0,25% por lado.
  No se cuenta aquí: el tipo de cambio (0,99% Free / 0,49% Pro) se cobra al depositar o retirar, no por
  operación; y Racional cobra flujo de órdenes, así que la ejecución real puede ser algo peor que el precio
  de la vela (costo escondido, no medido; en parte ya lo cubre el deslizamiento supuesto).
- Límite del plan Free: 10 compras y ventas al mes; operar a diario exige Pro (CLP 8.990/mes o 5.990 anual).
"""

COMISION_PCT = 0.0           # por lado; Racional no cobra comisión por operación (precios revisados el 29-11)
COMISION_ES_SUPUESTO = False


def desliz(p: float) -> float:
    return 1.5 if p < 2 else 1.0 if p < 5 else 0.5


def ida_y_vuelta(p_in: float, p_out: float, spread_pct: float | None) -> float | None:
    """Costo total de comprar a p_in y vender a p_out, en pp. None si falta el spread (no se rellena)."""
    if spread_pct is None:
        return None
    return spread_pct + desliz(p_in) + desliz(p_out) + 2 * COMISION_PCT


def nota() -> str:
    return ("Costos netos: spread de Nasdaq de la fila (ida y vuelta) + deslizamiento escalonado de la Mesa por lado "
            "(1,5% bajo 2 USD, 1% de 2 a 5, 0,5% sobre 5). Comisión por operación de Racional: 0 (racional.cl/precios, "
            "29-11; hasta el 28-11 se suponía 0,25% por lado). No incluye el tipo de cambio al depositar/retirar ni el "
            "posible costo escondido del flujo de órdenes. Sin spread en la fila, el neto queda \"sin dato\".")
