"""Reporte PDF de la Mesa Financiera (opción 📄 PDF del menú).

Reúne las cuatro vistas calculadas por Python y la nota que redactó Vera.
El PDF usa la fuente estándar Helvetica, que no tiene emojis: se quitan al escribirlos.
"""
import os
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from . import config
from .agentes import DESCARGO
from .vistas import vista_fundamental, vista_kpis, vista_tecnico, vista_valuacion


def _limpiar(texto):
    """Deja solo caracteres que Helvetica sabe dibujar (cp1252) y escapa el XML de reportlab."""
    for original, reemplazo in (("≥", ">="), ("→", "->"), ("🟢", "[verde]"), ("🟡", "[amarillo]"),
                                ("🔴", "[rojo]"), ("⚪", "[s/d]")):      # los semáforos conservan su significado
        texto = texto.replace(original, reemplazo)
    sin_emojis = texto.encode("cp1252", errors="ignore").decode("cp1252")
    return escape(sin_emojis).replace("\n", "<br/>")


def generar_pdf(datos, nota, carpeta=None):
    """Crea salidas/TICKER_fecha.pdf y devuelve la ruta."""
    carpeta = carpeta or config.CARPETA_SALIDAS
    os.makedirs(carpeta, exist_ok=True)
    ahora = datetime.now(timezone.utc)
    ruta = os.path.join(carpeta, f"{datos['ticker']}_{ahora.strftime('%Y%m%dT%H%M%S')}.pdf")

    estilos = getSampleStyleSheet()
    cuerpo = estilos["BodyText"]
    cuerpo.leading = 14
    historia = [Paragraph(_limpiar(f"Mesa Financiera - Reporte de {datos['ticker']}"), estilos["Title"]),
                Paragraph(_limpiar(f"Generado {ahora.strftime('%Y-%m-%d %H:%M UTC')} - "
                                   "Batuta dirige: Iris (datos), Euler (analisis), Vera (nota)"), cuerpo),
                Spacer(1, 0.4 * cm)]

    secciones = [("KPIs", vista_kpis), ("Fundamental", vista_fundamental),
                 ("Tecnico", vista_tecnico), ("Valuacion", vista_valuacion)]
    for titulo, vista in secciones:
        historia.append(Paragraph(titulo, estilos["Heading2"]))
        # se quita el pie repetido (fuente + descargo): va una sola vez al final
        cuerpo_vista = vista(datos).split("\nFuente:")[0]
        historia.append(Paragraph(_limpiar(cuerpo_vista), cuerpo))
    historia.append(Paragraph("Nota de Vera", estilos["Heading2"]))
    historia.append(Paragraph(_limpiar(nota), cuerpo))
    historia.append(Spacer(1, 0.4 * cm))
    historia.append(Paragraph(_limpiar(f"Fuente: {datos['fuente']}"), cuerpo))
    historia.append(Paragraph(_limpiar(DESCARGO), cuerpo))

    SimpleDocTemplate(ruta, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                      topMargin=2 * cm, bottomMargin=2 * cm,
                      title=f"Mesa Financiera {datos['ticker']}").build(historia)
    return ruta
