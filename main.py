"""
main.py
=======
Punto de entrada del simulador. Para ejecutarlo:

    source venv/bin/activate
    python3 main.py

Este archivo solo "cablea" las dos piezas del sistema:
    ModeloSeparador (física y control)  ->  InterfazHMI (dibujo y operador)
No contiene lógica propia a propósito: así, cualquiera puede leerlo en 10
segundos y entender cómo arranca el programa.
"""

# Importamos las dos clases principales desde sus módulos.
from modelo_fisico import ModeloSeparador
from interfaz import InterfazHMI


def main():
    """Crea el modelo, se lo entrega a la interfaz y arranca el bucle de eventos."""
    modelo = ModeloSeparador()       # proceso en régimen estable (50 % / 80 PSI)
    app = InterfazHMI(modelo)        # construye la ventana y lanza el ciclo de 200 ms
    app.mainloop()                   # bucle de Tkinter: atiende clics y ejecuta after()


# Este bloque asegura que main() solo corra al ejecutar ESTE archivo
# directamente (python3 main.py), y no si alguien hace "import main".
if __name__ == "__main__":
    main()
