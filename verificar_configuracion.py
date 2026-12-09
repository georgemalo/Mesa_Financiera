"""Revisa que todo esté listo, sin mostrar el valor de ninguna llave.

  python verificar_configuracion.py           → revisa llaves y el token de Telegram
  python verificar_configuracion.py --yahoo   → además prueba la conexión a Yahoo Finance (1 consulta)
"""
import sys

from mesa import config


def main():
    print("🔎 Estado de la configuración")
    for nombre, estado in config.resumen().items():
        print(f"  {nombre:<22} {estado}")

    errores = 0
    if config.TELEGRAM_BOT_TOKEN:
        try:
            from mesa.telegram_io import verificar_bot
            print(f"  Telegram                ✅ bot @{verificar_bot()} responde")
        except Exception as error:
            errores += 1
            print(f"  Telegram                ❌ {error}")

    if "--yahoo" in sys.argv or "--mcp" in sys.argv:
        from mesa.agentes import obtener_datos_yahoo
        try:
            ficha = obtener_datos_yahoo("IBM")
            print(f"  Yahoo Finance           ✅ respondió (IBM = {ficha['precio']})")
        except Exception as error:
            errores += 1
            print(f"  Yahoo Finance           ❌ {type(error).__name__}: {error}")

    if config.MODO_SIMULACION:
        print("\nℹ️  Estás en MODO SIMULACIÓN: todo funciona, pero con datos ficticios.")
    sys.exit(1 if errores else 0)


if __name__ == "__main__":
    main()
