"""
prueba_sonidos.py
=================
Comprueba, SIN necesitar altavoces ni ventana, que:
  1) los 3 .wav se sintetizan bien (formato, duración, sin saturar),
  2) la lógica de prioridad / ACK / mute / pausa del GestorSonido es correcta,
  3) con el modelo real, el sonido que corresponde a cada falla es el esperado.
Uso:  python prueba_sonidos.py
"""
import os
import tempfile
import wave

import numpy as np

import config as cfg
import sonidos as so
from modelo_fisico import ModeloSeparador


class ReproductorFalso:
    """Registra las órdenes en lugar de sonar (permite verificar la lógica)."""
    nombre = "falso"

    def __init__(self):
        self.eventos = []

    def reproducir(self, ruta):
        self.eventos.append(("play", os.path.basename(ruta)))

    def detener(self):
        self.eventos.append(("stop",))

    def mantener(self, ruta):
        pass


fallos = 0


def comprobar(nombre, condicion, detalle=""):
    global fallos
    print(f"[{'OK ' if condicion else 'FALLA'}] {nombre} {detalle}")
    fallos += 0 if condicion else 1


# ---------------------------------------------------------------- 1) archivos
carpeta = tempfile.mkdtemp(prefix="v101_test_")
rutas = so.generar_archivos(carpeta)
duraciones = {so.BAJA: 2.0, so.ALTA: 1.2, so.CRITICA: 0.8}
for prio, ruta in rutas.items():
    with wave.open(ruta) as w:
        dur = w.getnframes() / w.getframerate()
        datos = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        ok = (w.getnchannels() == 1 and w.getsampwidth() == 2
              and abs(dur - duraciones[prio]) < 0.01 and np.abs(datos).max() < 32767)
        comprobar(f"WAV {os.path.basename(ruta)}", ok, f"({dur:.2f} s, pico {np.abs(datos).max()})")


def nuevo():
    rep = ReproductorFalso()
    return so.GestorSonido(reproductor=rep, rutas=rutas, habilitado=True), rep


def al(**kw):
    base = dict.fromkeys(so.PRIORIDAD_POR_ALARMA, False)
    base.update(kw)
    return base


# ---------------------------------------------------------------- 2) lógica
g, r = nuevo()
g.actualizar(al())
comprobar("Sin alarma -> silencio", g.sonando == so.SIN_ALARMA)
g.actualizar(al(nivel_L=True))
comprobar("L -> bip lento (BAJA)", g.sonando == so.BAJA)
g.actualizar(al(nivel_L=True, presion_H=True))
comprobar("L + H -> manda la más urgente (ALTA)", g.sonando == so.ALTA)
g.actualizar(al(nivel_L=True, presion_H=True, psv=True))
comprobar("PSV -> sirena (CRITICA)", g.sonando == so.CRITICA)
g.reconocer()
comprobar("ACK calla la sirena", g.sonando == so.SIN_ALARMA)
g.actualizar(al(presion_H=True, psv=True))
comprobar("ACK sigue valiendo mientras persiste", g.sonando == so.SIN_ALARMA)
g.actualizar(al(presion_H=True))
comprobar("Al bajar a H el ACK se recorta (sigue callada)", g.sonando == so.SIN_ALARMA)
g.actualizar(al(presion_H=True, psv=True))
comprobar("Si reaparece algo MAS urgente (PSV) vuelve a sonar", g.sonando == so.CRITICA)
g.actualizar(al())
comprobar("Todo normal -> silencio y ACK borrado", g.sonando == so.SIN_ALARMA and g.reconocida == 0)

# mute general
g, r = nuevo()
g.actualizar(al(nivel_HH=True))
g.alternar_habilitado()
comprobar("Mute apaga la bocina", g.sonando == so.SIN_ALARMA)
g.alternar_habilitado()
comprobar("Quitar mute la reactiva", g.sonando == so.CRITICA)

# pausa conserva el ACK
g, r = nuevo()
g.actualizar(al(nivel_HH=True))
g.reconocer()
g.actualizar({}, activo=False)
g.actualizar(al(nivel_HH=True))
comprobar("Pausa/reanudar conserva el ACK", g.sonando == so.SIN_ALARMA)
g2, r2 = nuevo()
g2.actualizar(al(nivel_HH=True)); g2.actualizar({}, activo=False)
comprobar("Pausa calla la bocina", g2.sonando == so.SIN_ALARMA)
g2.actualizar(al(nivel_HH=True))
comprobar("Reanudar sin ACK: vuelve a sonar", g2.sonando == so.CRITICA)

# no se reordena play innecesariamente (evita cortes cada ciclo)
g, r = nuevo()
for _ in range(20):
    g.actualizar(al(presion_H=True))
comprobar("Un solo 'play' en 20 ciclos con la misma alarma",
          sum(1 for e in r.eventos if e[0] == "play") == 1)

# ---------------------------------------------------------------- 3) modelo real
def correr(modelo, g, seg):
    for _ in range(int(seg / cfg.DT)):
        e = modelo.paso()
        g.actualizar(e["ALARMAS"])
    return e

g, r = nuevo()
m = ModeloSeparador()
correr(m, g, 20)
comprobar("Nominal 20 s: silencio", g.sonando == so.SIN_ALARMA)
m.set_bloqueo_pcv(True)
correr(m, g, 20)
comprobar("PCV bloqueada: la PSV abre -> SIRENA", g.sonando == so.CRITICA)
g.reconocer()
comprobar("ACK en plena falla -> callada", g.sonando == so.SIN_ALARMA)
m.set_bloqueo_pcv(False)
correr(m, g, 120)
comprobar("Liberada y recuperada: silencio y ACK borrado",
          g.sonando == so.SIN_ALARMA and g.reconocida == 0)

print("\nRESULTADO:", "TODAS LAS PRUEBAS OK" if fallos == 0 else f"{fallos} FALLA(S)")
raise SystemExit(1 if fallos else 0)
