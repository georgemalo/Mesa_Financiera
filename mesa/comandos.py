"""Interpreta lo que el alumno escribe o toca en Telegram (lo comparten el bot continuo y GitHub Actions).

Comandos:  /menu /kpis /fundamental /tecnico /valuacion /analiza /pdf /precio /estado
Atajo:     escribir el número y el ticker, por ejemplo "3 MSFT".
Botones:   /menu TICKER muestra un teclado; cada botón llega como `callback_query`.
"""
import re

from .agentes import DESCARGO
from .datos import obtener_datos
from .pipeline import normalizar_ticker, pipeline
from .reporte import generar_pdf
from .telegram_io import chat_autorizado, enviar, enviar_documento, responder_callback
from .vistas import VISTAS, vista_estado

AYUDA = ("🏦 Mesa Financiera · Batuta dirige: Iris (datos) → Euler (análisis) → Vera (nota)\n\n"
         "Menú de opciones (agrega el ticker):\n"
         "/menu AAPL → botones\n"
         "1️⃣ /kpis AAPL\n"
         "2️⃣ /fundamental AAPL\n"
         "3️⃣ /tecnico AAPL\n"
         "4️⃣ /valuacion AAPL\n"
         "🧠 /analiza AAPL → análisis completo\n"
         "📄 /pdf AAPL → reporte PDF\n"
         "💵 /precio AAPL → cotización rápida\n"
         "⚙️ /estado\n\n"
         "Atajo: escribe el número y el ticker, por ejemplo: 3 MSFT")

# Botones del menú: (texto del botón, acción). Se muestran de dos en dos.
BOTONES = [("1️⃣ KPIs", "kpis"), ("2️⃣ Fundamental", "fundamental"),
           ("3️⃣ Técnico", "tecnico"), ("4️⃣ Valuación", "valuacion"),
           ("🧠 Completo", "analiza"), ("📄 PDF", "pdf")]

NUMEROS = {"1": "kpis", "2": "fundamental", "3": "tecnico", "4": "valuacion", "5": "analiza", "6": "pdf"}
ACCIONES_CON_TICKER = {"menu", "kpis", "fundamental", "tecnico", "valuacion", "precio", "analiza", "pdf"}
SINONIMOS = {"start": "ayuda", "help": "ayuda", "ayuda": "ayuda", "valuación": "valuacion", "técnico": "tecnico",
             "analisis": "analiza", "análisis": "analiza", "completo": "analiza", "cotizacion": "precio",
             "cotización": "precio"}


def es_analisis(texto):
    return (texto or "").strip().lower().startswith("/analiza")


def teclado(ticker):
    """Filas de dos botones; cada uno lleva 'accion:TICKER' (Telegram limita callback_data a 64 bytes)."""
    botones = [{"text": texto, "callback_data": f"{accion}:{ticker}"} for texto, accion in BOTONES]
    return [botones[i:i + 2] for i in range(0, len(botones), 2)]


def interpretar(texto):
    """Devuelve (accion, ticker_sin_validar). Todo lo que no se entiende cae en 'ayuda'."""
    texto = (texto or "").strip()
    partes = texto.split()
    if not partes:
        return "ayuda", ""
    if partes[0].startswith("/"):
        accion = partes[0][1:].split("@")[0].lower()           # '/kpis@mi_bot' → 'kpis'
        accion = SINONIMOS.get(accion, accion)
        if accion in ACCIONES_CON_TICKER or accion in ("estado", "ayuda"):
            return accion, partes[1] if len(partes) > 1 else ""
        return "ayuda", ""
    coincidencia = re.fullmatch(r"([1-6])\s+(\S+)", texto)
    if coincidencia:
        return NUMEROS[coincidencia.group(1)], coincidencia.group(2)
    return "ayuda", ""


def _resultado_basico(ticker, accion):
    return {"ticker": ticker, "accion": accion, "archivo": None}


def _pdf(chat_id, ticker):
    resultado = pipeline(ticker, avisar=lambda t: None)       # Vera redacta la nota que va en el PDF
    ruta = generar_pdf(obtener_datos(ticker), resultado["entrega_3_nota"])
    enviar_documento(chat_id, ruta, f"📄 Reporte de {ticker} · Mesa Financiera")
    resultado["archivo_pdf"] = ruta
    return resultado


def ejecutar(chat_id, accion, ticker_crudo):
    """Ejecuta una acción para un chat ya autorizado. Devuelve un diccionario con el resultado o None."""
    if accion == "ayuda":
        enviar(chat_id, AYUDA)
        return None
    if accion == "estado":
        enviar(chat_id, vista_estado())
        return None

    try:
        ticker = normalizar_ticker(ticker_crudo)
    except ValueError:
        ejemplo = f"/{accion} MSFT" if accion in ACCIONES_CON_TICKER else "/menu MSFT"
        enviar(chat_id, f"Escribe un ticker válido. Ejemplo: {ejemplo}")
        return None

    if accion == "menu":
        enviar(chat_id, f"📋 Menú para {ticker}. Elige una opción:", botones=teclado(ticker))
        return _resultado_basico(ticker, accion)

    try:
        if accion == "analiza":
            resultado = pipeline(ticker, avisar=lambda t: enviar(chat_id, t))
            enviar(chat_id, resultado["entrega_3_nota"])
            return resultado
        if accion == "pdf":
            enviar(chat_id, f"📄 Armando el reporte PDF de {ticker}…")
            return _pdf(chat_id, ticker)
        if accion in VISTAS:
            enviar(chat_id, f"🛰️ Iris · consultando {ticker}…")
            enviar(chat_id, VISTAS[accion](obtener_datos(ticker)))
            return _resultado_basico(ticker, accion)
    except Exception as error:
        enviar(chat_id, f"⚠️ No pude completar la consulta ({type(error).__name__}). "
                        "Revisa llaves y saldo, o intenta en unos minutos.")
        raise
    enviar(chat_id, AYUDA)
    return None


def atender(mensaje):
    """Procesa un mensaje de texto de Telegram."""
    chat_id = mensaje["chat"]["id"]
    if not chat_autorizado(chat_id):
        enviar(chat_id, "Este bot es privado.")
        return None
    accion, ticker = interpretar(mensaje.get("text"))
    return ejecutar(chat_id, accion, ticker)


def atender_callback(consulta):
    """Procesa el toque de un botón del menú (callback_query)."""
    chat_id = consulta["message"]["chat"]["id"]
    responder_callback(consulta["id"])
    if not chat_autorizado(chat_id):
        enviar(chat_id, "Este bot es privado.")
        return None
    accion, _, ticker = (consulta.get("data") or "").partition(":")
    if accion not in ACCIONES_CON_TICKER:
        return None
    return ejecutar(chat_id, accion, ticker)
