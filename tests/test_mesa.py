"""Pruebas en modo simulación: verifican la cadena sin llaves ni internet.  Ejecutar: pytest -q"""
import json
import os

import pytest

os.environ["MODO_SIMULACION"] = "1"

from mesa import agentes, config, pipeline as pl          # noqa: E402
from mesa import comandos                                  # noqa: E402


@pytest.fixture(autouse=True)
def simulacion(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "MODO_SIMULACION", True)
    monkeypatch.setattr(config, "CARPETA_SALIDAS", str(tmp_path))


def test_formula_posicion_rango_52_semanas():
    ind = agentes.calcular_indicadores({"precio": "250.5", "max_52s": "300", "min_52s": "200", "beta": "0.7"})
    assert ind["posicion_rango_52s_pct"] == 50.5          # (250.5-200)/(300-200)*100
    assert ind["semaforo_beta"].startswith("🟢")


@pytest.mark.parametrize("beta, color", [(0.5, "🟢"), (0.8, "🟡"), (1.2, "🟡"), (1.3, "🔴"), (None, "⚪")])
def test_semaforo_beta(beta, color):
    assert agentes.calcular_indicadores({"beta": beta})["semaforo_beta"].startswith(color)


def test_datos_faltantes_no_rompen_el_calculo():
    ind = agentes.calcular_indicadores({"precio": None, "max_52s": "100", "min_52s": "100"})
    assert ind["posicion_rango_52s_pct"] is None


def test_extraer_json_con_texto_alrededor():
    assert agentes.extraer_json('Aquí tienes: {"a": 1} listo')["a"] == 1
    with pytest.raises(ValueError):
        agentes.extraer_json("sin json")


@pytest.mark.parametrize("entrada, esperado", [(" aapl ", "AAPL"), ("brk.b", "BRK.B")])
def test_ticker_valido(entrada, esperado):
    assert pl.normalizar_ticker(entrada) == esperado


@pytest.mark.parametrize("entrada", ["", "AAPL; rm -rf", "ACCIONMUYLARGAXYZ"])
def test_ticker_invalido(entrada):
    with pytest.raises(ValueError):
        pl.normalizar_ticker(entrada)


def test_cadena_completa_output_es_input():
    avisos = []
    r = pl.pipeline("msft", avisar=avisos.append)
    assert r["entrega_2_analisis"]["ficha"] == r["entrega_1_ficha"]       # 1 → 2
    assert r["entrega_1_ficha"]["ticker"] in r["entrega_3_nota"]          # 2 → 3
    assert agentes.DESCARGO in r["entrega_3_nota"]
    assert any("Entrega 1→2" in a for a in avisos) and any("Entrega 2→3" in a for a in avisos)
    with open(r["archivo"], encoding="utf-8") as f:
        assert json.load(f)["ticker"] == "MSFT"


def test_yahoo_caido_usa_respaldo_demo(monkeypatch):
    monkeypatch.setattr(config, "MODO_SIMULACION", False)

    def falla(*args, **kwargs):
        raise ConnectionError("sin red")
    monkeypatch.setattr(agentes, "obtener_datos_yahoo", falla)
    ficha, herramientas = agentes.agente_recolector("AAPL")
    assert "DEMO" in ficha["fuente"] and herramientas == []


def test_agentes_reales_encadenan_con_claude_simulado(monkeypatch):
    """Imita las respuestas de Claude para revisar el camino 'real' sin gastar llaves."""
    monkeypatch.setattr(config, "MODO_SIMULACION", False)

    monkeypatch.setattr(agentes, "obtener_datos_yahoo", lambda t: {
        "ticker": t, "nombre": "IBM", "sector": "Tech", "precio": 250.5, "cambio_pct": -0.8,
        "pe_ratio": 40.1, "beta": 0.7, "max_52s": 300, "min_52s": 200})

    def claude_falso(system, mensaje, max_tokens=900):
        if "Analista" in system:
            datos = json.loads(mensaje)
            assert datos["indicadores"]["posicion_rango_52s_pct"] == 50.5   # recibió la entrega 1
            return '{"lectura_precio":"a","lectura_riesgo":"b","lectura_valuacion":"c","pregunta_para_investigar":"d"}', []
        assert '"lectura_precio": "a"' in mensaje                           # recibió la entrega 2
        return "IBM: nota sin descargo", []

    monkeypatch.setattr(agentes, "llamar_claude", claude_falso)
    r = pl.pipeline("IBM", avisar=lambda t: None)
    assert r["herramientas_mcp"] == ["yfinance"]
    assert r["entrega_1_ficha"]["fuente"] == "Yahoo Finance vía yfinance"
    assert r["entrega_3_nota"].endswith(agentes.DESCARGO)                   # el descargo se garantiza


def test_bot_ignora_chats_ajenos_y_responde_ayuda(monkeypatch):
    enviados = []
    monkeypatch.setattr(comandos, "enviar", lambda chat, texto: enviados.append((chat, texto)))
    monkeypatch.setattr(config, "TELEGRAM_CHAT_ID", "111")
    assert comandos.atender({"chat": {"id": 999}, "text": "/analiza AAPL"}) is None
    assert enviados[-1][1] == "Este bot es privado."
    comandos.atender({"chat": {"id": 111}, "text": "hola"})
    assert "Mesa Financiera" in enviados[-1][1]
    r = comandos.atender({"chat": {"id": 111}, "text": "/analiza aapl"})
    assert r["ticker"] == "AAPL" and agentes.DESCARGO in enviados[-1][1]


def test_revision_de_github_actions_atiende_y_confirma(monkeypatch):
    """Simula la corrida de GitHub Actions: 4 mensajes pendientes, límite de 3 por revisión."""
    import revisar_telegram as rt
    pendientes = [{"update_id": i, "message": {"chat": {"id": 111}, "text": t}}
                  for i, t in enumerate(["/analiza AAPL", "hola", "/analiza MSFT", "/analiza NVDA"], start=10)]
    confirmados, enviados = [], []
    monkeypatch.setattr(config, "TELEGRAM_CHAT_ID", "111")
    monkeypatch.setattr(config, "MAX_ANALISIS_POR_RUN", 3)
    monkeypatch.setattr(config, "TELEGRAM_BOT_TOKEN", "token-de-prueba")
    monkeypatch.setattr(rt, "verificar_bot", lambda: "bot_prueba")
    monkeypatch.setattr(rt, "preparar_polling", lambda: None)
    monkeypatch.setattr(rt, "obtener_mensajes", lambda: pendientes)
    monkeypatch.setattr(rt, "confirmar_leidos", confirmados.append)
    monkeypatch.setattr(comandos, "enviar", lambda chat, texto: enviados.append(texto))
    rt.main()
    assert confirmados == [10, 11, 12]                      # NVDA queda para la siguiente revisión
    assert sum(agentes.DESCARGO in t for t in enviados) == 2  # AAPL y MSFT recibieron su nota


def test_revision_sin_token_termina_sin_error(monkeypatch, capsys):
    """Una copia de la plantilla sin Secrets no debe marcar error en Actions cada 10 minutos."""
    import revisar_telegram as rt
    monkeypatch.setattr(config, "TELEGRAM_BOT_TOKEN", "")
    rt.main()
    assert "nada que revisar" in capsys.readouterr().out


def test_los_agentes_se_presentan_con_su_nombre():
    """Los nombres del mockup (Batuta, Iris, Euler, Vera) aparecen en Telegram."""
    avisos = []
    r = pl.pipeline("AAPL", avisar=avisos.append)
    texto = "\n".join(avisos)
    for nombre in ("Batuta", "Iris", "Euler", "Vera"):
        assert nombre in texto
    assert r["entrega_3_nota"].startswith(agentes.FIRMA_VERA)


# ----------------------------------------------------------------------
# Menú de Telegram: botones, comandos, vistas y PDF
# ----------------------------------------------------------------------
from mesa import datos as dt, reporte, vistas           # noqa: E402


@pytest.fixture
def telegram_falso(monkeypatch):
    """Captura todo lo que el bot enviaría, sin tocar internet."""
    salida = {"textos": [], "botones": [], "documentos": [], "callbacks": []}
    monkeypatch.setattr(config, "TELEGRAM_CHAT_ID", "111")
    monkeypatch.setattr(comandos, "enviar",
                        lambda chat, texto, botones=None: (salida["textos"].append(texto),
                                                           salida["botones"].append(botones)))
    monkeypatch.setattr(comandos, "enviar_documento", lambda chat, ruta, leyenda="": salida["documentos"].append(ruta))
    monkeypatch.setattr(comandos, "responder_callback", salida["callbacks"].append)
    return salida


def test_rsi_y_medias_con_valores_conocidos():
    subida = [float(i) for i in range(1, 61)]                 # solo sube: RSI = 100, precio sobre sus medias
    t = dt.calcular_tecnicos(subida)
    assert t["rsi14"] == 100.0 and t["sma20"] == 50.5 and t["sma50"] == 35.5 and t["sma200"] is None
    assert t["tendencia"] == "alcista" and t["macd_hist"] is not None
    assert dt.calcular_tecnicos([float(i) for i in range(60, 0, -1)])["rsi14"] == 0.0


def test_pocos_datos_no_rompen_lo_tecnico():
    assert dt.calcular_tecnicos([1, 2, 3])["sma20"] is None
    assert "no hay historial" in vistas.vista_tecnico({**dt.obtener_datos("AAPL"), "tecnico": dt.calcular_tecnicos([])}).lower()


def test_potencial_y_dividendo_los_calcula_python():
    extras = dt.extras_desde_info({"targetMeanPrice": 110, "dividendRate": 2.0, "numberOfAnalystOpinions": 20}, 100.0)
    assert extras["valuacion"]["potencial_pct"] == 10.0
    assert extras["fundamentales"]["rendimiento_dividendo_pct"] == 2.0
    assert dt.extras_desde_info({}, 100.0)["valuacion"]["peg"] is None     # lo ausente queda en None


@pytest.mark.parametrize("nombre", ["kpis", "fundamental", "tecnico", "valuacion", "precio"])
def test_cada_vista_trae_ticker_aviso_demo_y_descargo(nombre):
    texto = vistas.VISTAS[nombre](dt.obtener_datos("NVDA"))
    assert "NVDA" in texto and "DATOS DEMO" in texto and agentes.DESCARGO in texto
    assert len(texto) < 4000                                  # cabe en un mensaje de Telegram


def test_interpretar_comandos_atajos_y_basura():
    assert comandos.interpretar("/kpis AAPL") == ("kpis", "AAPL")
    assert comandos.interpretar("/Valuación msft") == ("valuacion", "msft")
    assert comandos.interpretar("/tecnico@mi_bot NVDA") == ("tecnico", "NVDA")
    assert comandos.interpretar("3 MSFT") == ("tecnico", "MSFT")
    assert comandos.interpretar("6 aapl") == ("pdf", "aapl")
    assert comandos.interpretar("/estado") == ("estado", "")
    assert comandos.interpretar("hola") == ("ayuda", "")
    assert comandos.interpretar("9 MSFT") == ("ayuda", "")
    assert comandos.interpretar("/comandoraro AAPL") == ("ayuda", "")


def test_ayuda_lista_todas_las_opciones():
    for comando in ("/menu", "/kpis", "/fundamental", "/tecnico", "/valuacion", "/analiza", "/pdf", "/precio", "/estado"):
        assert comando in comandos.AYUDA


def test_menu_muestra_seis_botones_en_dos_columnas(telegram_falso):
    comandos.atender({"chat": {"id": 111}, "text": "/menu nvda"})
    assert "Menú para NVDA" in telegram_falso["textos"][-1]
    filas = telegram_falso["botones"][-1]
    assert [len(f) for f in filas] == [2, 2, 2]
    etiquetas = [b["text"] for f in filas for b in f]
    assert [e.split(" ", 1)[1] for e in etiquetas] == ["KPIs", "Fundamental", "Técnico", "Valuación", "Completo", "PDF"]
    assert all(len(b["callback_data"].encode()) <= 64 for f in filas for b in f)


def test_menu_sin_ticker_pide_el_ticker(telegram_falso):
    comandos.atender({"chat": {"id": 111}, "text": "/menu"})
    assert "ticker válido" in telegram_falso["textos"][-1]


def test_tocar_un_boton_ejecuta_la_vista(telegram_falso):
    r = comandos.atender_callback({"id": "cb1", "message": {"chat": {"id": 111}}, "data": "tecnico:MSFT"})
    assert r["ticker"] == "MSFT" and "Técnico · MSFT" in telegram_falso["textos"][-1]
    assert telegram_falso["callbacks"] == ["cb1"]             # se quita el relojito del botón


def test_boton_de_chat_ajeno_se_rechaza(telegram_falso):
    assert comandos.atender_callback({"id": "x", "message": {"chat": {"id": 999}}, "data": "kpis:AAPL"}) is None
    assert telegram_falso["textos"][-1] == "Este bot es privado."
    assert comandos.atender_callback({"id": "y", "message": {"chat": {"id": 111}}, "data": "borrar:AAPL"}) is None


def test_atajo_numerico_y_estado(telegram_falso):
    comandos.atender({"chat": {"id": 111}, "text": "2 msft"})
    assert "Fundamental · MSFT" in telegram_falso["textos"][-1]
    comandos.atender({"chat": {"id": 111}, "text": "/estado"})
    texto = telegram_falso["textos"][-1]
    assert "Estado" in texto and "TELEGRAM_BOT_TOKEN" in texto
    assert "token-de-prueba" not in texto                     # nunca se revela ningún valor secreto


def test_pdf_se_genera_y_se_envia(telegram_falso):
    r = comandos.atender({"chat": {"id": 111}, "text": "/pdf aapl"})
    ruta = telegram_falso["documentos"][-1]
    assert ruta == r["archivo_pdf"] and ruta.endswith(".pdf")
    with open(ruta, "rb") as f:
        assert f.read(5) == b"%PDF-"


def test_reporte_pdf_ignora_emojis_sin_fallar(tmp_path):
    ruta = reporte.generar_pdf(dt.obtener_datos("AAPL"), "✍️ Vera · nota con emoji 📊 & <símbolos>", carpeta=str(tmp_path))
    assert os.path.getsize(ruta) > 1000


def test_revision_de_actions_atiende_botones(monkeypatch, telegram_falso):
    import revisar_telegram as rt
    pendientes = [{"update_id": 5, "callback_query": {"id": "c", "message": {"chat": {"id": 111}}, "data": "kpis:AAPL"}}]
    confirmados = []
    monkeypatch.setattr(config, "TELEGRAM_BOT_TOKEN", "token-de-prueba")
    monkeypatch.setattr(rt, "verificar_bot", lambda: "bot_prueba")
    monkeypatch.setattr(rt, "preparar_polling", lambda: None)
    monkeypatch.setattr(rt, "obtener_mensajes", lambda: pendientes)
    monkeypatch.setattr(rt, "confirmar_leidos", confirmados.append)
    rt.main()
    assert confirmados == [5] and "KPIs · AAPL" in telegram_falso["textos"][-1]
