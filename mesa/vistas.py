"""Vistas de texto para Telegram: KPIs, Fundamental, Técnico, Valuación, Precio y Estado.

Todas son deterministas (sin IA, sin costo de API): solo dan formato a lo que Iris recolectó
y a lo que Python calculó. Los umbrales de los semáforos son didácticos, no normativos.
"""
from . import config
from .agentes import DESCARGO

N_D = "n/d"


# ----------------------------------------------------------------------
# Formato de números
# ----------------------------------------------------------------------
def num(valor, dec=2, sufijo=""):
    return N_D if valor is None else f"{valor:,.{dec}f}{sufijo}"


def pct(fraccion, dec=1):
    """Yahoo entrega márgenes y crecimientos como fracción (0.25 = 25 %)."""
    return N_D if fraccion is None else f"{fraccion * 100:,.{dec}f} %"


def dinero(valor):
    if valor is None:
        return N_D
    for limite, letra in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if abs(valor) >= limite:
            return f"{valor / limite:,.2f} {letra} USD"
    return f"{valor:,.0f} USD"


def _cabecera(d, emoji, titulo):
    aviso = f"⚠️ {d['fuente']}\n" if d.get("es_demo") else ""
    nombre = f" · {d['nombre']}" if d.get("nombre") else ""
    return f"{aviso}{emoji} {titulo} · {d['ticker']}{nombre}\n"


def _pie(d):
    return f"\nFuente: {d['fuente']}\n{DESCARGO}"


# ----------------------------------------------------------------------
# Semáforos didácticos
# ----------------------------------------------------------------------
def semaforo_rsi(rsi):
    if rsi is None:
        return "⚪ sin dato"
    return "🔴 sobrecompra (>70)" if rsi > 70 else "🟢 sobreventa (<30)" if rsi < 30 else "🟡 zona neutral"


def semaforo_peg(peg):
    if peg is None or peg <= 0:
        return "⚪ sin dato"
    return "🟢 PEG < 1" if peg < 1 else "🟡 PEG entre 1 y 2" if peg <= 2 else "🔴 PEG > 2"


def semaforo_margen(margen):
    if margen is None:
        return "⚪"
    return "🟢" if margen >= 0.20 else "🟡" if margen >= 0.08 else "🔴"


# ----------------------------------------------------------------------
# Vistas
# ----------------------------------------------------------------------
def vista_kpis(d):
    ind, fun = d["indicadores"], d["fundamentales"]
    cambio = f" ({ind['cambio_pct']:+.2f} % en el día)" if ind["cambio_pct"] is not None else ""
    return (_cabecera(d, "📊", "KPIs") +
            f"💵 Precio: {num(d['precio'])} {d.get('moneda') or 'USD'}{cambio}\n"
            f"📏 Rango 52 sem: {num(d['min_52s'])} – {num(d['max_52s'])}"
            f" (posición {num(ind['posicion_rango_52s_pct'], 1, ' %')})\n"
            f"🏦 Capitalización: {dinero(d['cap_mercado_usd'])}\n"
            f"📈 P/E: {num(d['pe_ratio'], 1)} · EPS: {num(fun['eps'])}\n"
            f"🌡️ Beta: {num(d['beta'])} → {ind['semaforo_beta']}\n"
            f"💰 Dividendo: {num(fun['rendimiento_dividendo_pct'], 2, ' %')}\n"
            f"🕒 Dato de: {d['fecha_dato']}" + _pie(d))


def vista_fundamental(d):
    f = d["fundamentales"]
    return (_cabecera(d, "🧾", "Fundamental") +
            f"Sector: {d.get('sector') or N_D}\n"
            f"💼 Ingresos (12 m): {dinero(f['ingresos_usd'])} · crecimiento {pct(f['crecimiento_ingresos'])}\n"
            f"{semaforo_margen(f['margen_bruto'])} Margen bruto: {pct(f['margen_bruto'])}\n"
            f"{semaforo_margen(f['margen_operativo'])} Margen operativo: {pct(f['margen_operativo'])}\n"
            f"{semaforo_margen(f['margen_neto'])} Margen neto: {pct(f['margen_neto'])}\n"
            f"🎯 ROE: {pct(f['roe'])}\n"
            f"⚖️ Deuda/Capital: {num(f['deuda_capital'], 0, ' %')} · Razón circulante: {num(f['razon_circulante'])}\n"
            f"💧 Flujo de caja libre: {dinero(f['flujo_caja_libre_usd'])}\n"
            "Márgenes: 🟢 ≥ 20 % · 🟡 ≥ 8 % · 🔴 menor (umbrales didácticos)." + _pie(d))


def vista_tecnico(d):
    t, precio = d["tecnico"], d["precio"]
    if t["sma20"] is None:
        return (_cabecera(d, "📉", "Técnico") +
                "No hay historial suficiente (se necesitan al menos 20 sesiones) para calcular indicadores." + _pie(d))

    def vs(media):
        if media is None or precio is None:
            return "n/d"
        return f"{media:,.2f} ({'precio arriba ⬆️' if precio > media else 'precio abajo ⬇️'})"

    if t["macd_hist"] is None:
        macd = "n/d (poco historial)"
    else:
        macd = (f"{t['macd']:+.3f} vs señal {t['macd_senal']:+.3f} → "
                f"{'impulso alcista 🟢' if t['macd_hist'] > 0 else 'impulso bajista 🔴'}")
    return (_cabecera(d, "📉", "Técnico") +
            f"💵 Precio: {num(precio)}\n"
            f"SMA 20: {vs(t['sma20'])}\nSMA 50: {vs(t['sma50'])}\nSMA 200: {vs(t['sma200'])}\n"
            f"🌡️ RSI(14): {num(t['rsi14'], 1)} → {semaforo_rsi(t['rsi14'])}\n"
            f"〰️ MACD: {macd}\n"
            f"🧭 Tendencia: {t['tendencia']} (según medias móviles; {t['sesiones']} sesiones)" + _pie(d))


def vista_valuacion(d):
    v = d["valuacion"]
    objetivo = ""
    if v["precio_objetivo"] is not None:
        objetivo = (f"🎯 Precio objetivo de analistas: {num(v['precio_objetivo'])} "
                    f"({num(v['potencial_pct'], 1, ' %')} vs precio actual"
                    f"{', ' + str(v['analistas']) + ' analistas' if v['analistas'] else ''})\n")
    return (_cabecera(d, "⚖️", "Valuación") +
            f"P/E: {num(v['pe'], 1)} · P/E futuro: {num(v['pe_futuro'], 1)}\n"
            f"PEG: {num(v['peg'])} → {semaforo_peg(v['peg'])}\n"
            f"P/B: {num(v['precio_valor_libros'])} · P/S: {num(v['precio_ventas'])} · EV/EBITDA: {num(v['ev_ebitda'], 1)}\n"
            f"{objetivo}"
            "Un múltiplo solo se interpreta comparándolo con empresas del mismo sector." + _pie(d))


def vista_precio(d):
    ind = d["indicadores"]
    cambio = f" ({ind['cambio_pct']:+.2f} %)" if ind["cambio_pct"] is not None else ""
    aviso = f"⚠️ {d['fuente']}\n" if d.get("es_demo") else ""
    return (f"{aviso}💵 {d['ticker']}: {num(d['precio'])} {d.get('moneda') or 'USD'}{cambio}\n"
            f"🕒 {d['fecha_dato']}\n{DESCARGO}")


def vista_estado():
    resumen = config.resumen()
    lineas = "\n".join(f"• {clave}: {valor}" for clave, valor in resumen.items())
    return (f"⚙️ Estado de la Mesa Financiera\n{lineas}\n"
            f"• Datos de mercado: {'DEMO (simulación)' if config.MODO_SIMULACION else 'Yahoo Finance vía yfinance'}\n"
            f"• Modelo de IA: {config.MODELO}")


VISTAS = {
    "kpis": vista_kpis,
    "fundamental": vista_fundamental,
    "tecnico": vista_tecnico,
    "valuacion": vista_valuacion,
    "precio": vista_precio,
}
