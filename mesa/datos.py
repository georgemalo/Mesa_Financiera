"""Iris ampliada: reúne en una sola ficha los datos para las vistas del menú
(KPIs, Fundamental, Técnico, Valuación).

Regla de oro: los números los calcula Python (aquí y en vistas.py); la IA nunca hace aritmética.
Un dato que Yahoo no entrega queda en None y se muestra como "n/d"; nunca se inventa.
"""
import math
import time

from . import config
from .agentes import DATOS_DEMO, a_numero, calcular_indicadores, ficha_desde_info, ficha_demo

TTL_CACHE = 300                    # segundos: evita consultar Yahoo varias veces seguidas por el mismo ticker
_cache = {}


# ----------------------------------------------------------------------
# Indicadores técnicos (cálculo determinista sobre la lista de cierres diarios)
# ----------------------------------------------------------------------
def _sma(cierres, n):
    return round(sum(cierres[-n:]) / n, 2) if len(cierres) >= n else None


def _ema(valores, n):
    k = 2 / (n + 1)
    resultado = [valores[0]]
    for v in valores[1:]:
        resultado.append(v * k + resultado[-1] * (1 - k))
    return resultado


def _rsi(cierres, n=14):
    """RSI de Wilder."""
    if len(cierres) < n + 1:
        return None
    cambios = [b - a for a, b in zip(cierres, cierres[1:])]
    ganancia = sum(max(c, 0) for c in cambios[:n]) / n
    perdida = sum(max(-c, 0) for c in cambios[:n]) / n
    for c in cambios[n:]:
        ganancia = (ganancia * (n - 1) + max(c, 0)) / n
        perdida = (perdida * (n - 1) + max(-c, 0)) / n
    if perdida == 0:
        return 100.0
    return round(100 - 100 / (1 + ganancia / perdida), 1)


def calcular_tecnicos(cierres):
    """Medias móviles, RSI(14) y MACD(12,26,9) a partir de los cierres diarios."""
    cierres = [c for c in (a_numero(x) for x in cierres) if c is not None]
    vacio = {"sma20": None, "sma50": None, "sma200": None, "rsi14": None,
             "macd": None, "macd_senal": None, "macd_hist": None, "tendencia": None, "sesiones": len(cierres)}
    if len(cierres) < 20:
        return vacio

    precio = cierres[-1]
    sma20, sma50, sma200 = _sma(cierres, 20), _sma(cierres, 50), _sma(cierres, 200)

    macd = senal = hist = None
    if len(cierres) >= 35:
        linea = [a - b for a, b in zip(_ema(cierres, 12), _ema(cierres, 26))]
        serie_senal = _ema(linea, 9)
        macd, senal = round(linea[-1], 3), round(serie_senal[-1], 3)
        hist = round(linea[-1] - serie_senal[-1], 3)

    if sma50 and sma200:
        tendencia = ("alcista" if precio > sma50 > sma200 else
                     "bajista" if precio < sma50 < sma200 else "mixta")
    elif sma50:
        tendencia = "alcista" if precio > sma50 else "bajista"
    else:
        tendencia = "alcista" if precio > sma20 else "bajista"

    return {**vacio, "sma20": sma20, "sma50": sma50, "sma200": sma200, "rsi14": _rsi(cierres),
            "macd": macd, "macd_senal": senal, "macd_hist": hist, "tendencia": tendencia}


# ----------------------------------------------------------------------
# Extras fundamentales y de valuación (todo viene de `info` de yfinance)
# ----------------------------------------------------------------------
def extras_desde_info(info, precio):
    num = lambda clave: a_numero(info.get(clave))
    dividendo = num("dividendRate")
    objetivo = num("targetMeanPrice")
    return {
        "fundamentales": {
            "ingresos_usd": num("totalRevenue"),
            "crecimiento_ingresos": num("revenueGrowth"),          # fracción: 0.12 = 12 %
            "margen_bruto": num("grossMargins"),
            "margen_operativo": num("operatingMargins"),
            "margen_neto": num("profitMargins"),
            "roe": num("returnOnEquity"),
            "deuda_capital": num("debtToEquity"),                  # Yahoo lo da en %: 150 = 1.5 veces
            "razon_circulante": num("currentRatio"),
            "eps": num("trailingEps"),
            "flujo_caja_libre_usd": num("freeCashflow"),
            # calculado aquí (no se usa dividendYield de Yahoo porque cambió de unidad entre versiones)
            "rendimiento_dividendo_pct": round(dividendo / precio * 100, 2) if dividendo and precio else None,
        },
        "valuacion": {
            "pe": num("trailingPE"),
            "pe_futuro": num("forwardPE"),
            "peg": num("trailingPegRatio") if num("trailingPegRatio") is not None else num("pegRatio"),
            "precio_valor_libros": num("priceToBook"),
            "precio_ventas": num("priceToSalesTrailing12Months"),
            "ev_ebitda": num("enterpriseToEbitda"),
            "precio_objetivo": objetivo,
            "potencial_pct": round((objetivo - precio) / precio * 100, 1) if objetivo and precio else None,
            "analistas": int(num("numberOfAnalystOpinions")) if num("numberOfAnalystOpinions") else None,
        },
    }


EXTRAS_DEMO = {
    "fundamentales": {"ingresos_usd": 4.0e11, "crecimiento_ingresos": 0.08, "margen_bruto": 0.45,
                      "margen_operativo": 0.30, "margen_neto": 0.25, "roe": 0.60, "deuda_capital": 150.0,
                      "razon_circulante": 1.1, "eps": 5.4, "flujo_caja_libre_usd": 9.0e10,
                      "rendimiento_dividendo_pct": 0.5},
    "valuacion": {"pe": 28.0, "pe_futuro": 25.0, "peg": 2.1, "precio_valor_libros": 40.0,
                  "precio_ventas": 7.5, "ev_ebitda": 21.0, "precio_objetivo": 165.0,
                  "potencial_pct": 10.0, "analistas": 30},
}


def cierres_demo(n=250, ultimo=None):
    """Serie ficticia y determinista (sube con ondas) que termina en `ultimo`."""
    ultimo = ultimo or DATOS_DEMO["precio"]
    base = [0.75 + 0.25 * i / (n - 1) + 0.04 * math.sin(i / 7) for i in range(n)]
    return [round(b * ultimo / base[-1], 2) for b in base]


# ----------------------------------------------------------------------
# Entrada pública
# ----------------------------------------------------------------------
def _armar(ficha, extras, cierres):
    return {**ficha, **extras, "tecnico": calcular_tecnicos(cierres) if cierres else calcular_tecnicos([]),
            "indicadores": calcular_indicadores(ficha), "es_demo": "DEMO" in ficha["fuente"]}


def _datos_demo(ticker, motivo):
    ficha = ficha_demo(ticker, motivo)
    return _armar(ficha, EXTRAS_DEMO, cierres_demo())


def obtener_datos(ticker):
    """Iris entrega todo lo que necesitan las vistas. Si Yahoo falla, entrega datos DEMO avisándolo."""
    clave = (ticker, config.MODO_SIMULACION)
    guardado = _cache.get(clave)
    if guardado and time.time() - guardado[0] < TTL_CACHE:
        return guardado[1]

    if config.MODO_SIMULACION:
        datos = _datos_demo(ticker, "modo simulación")
    else:
        try:
            import yfinance as yf
            activo = yf.Ticker(ticker)
            info = activo.info or {}
            ficha = ficha_desde_info(ticker, info)
            ficha["fuente"] = "Yahoo Finance vía yfinance"
            try:
                cierres = activo.history(period="1y")["Close"].dropna().tolist()
            except Exception:                      # sin historial solo se pierde la vista técnica
                cierres = []
            datos = _armar(ficha, extras_desde_info(info, a_numero(ficha["precio"])), cierres)
        except Exception as error:
            datos = _datos_demo(ticker, f"Yahoo Finance no disponible: {type(error).__name__}")
    _cache[clave] = (time.time(), datos)
    return datos
