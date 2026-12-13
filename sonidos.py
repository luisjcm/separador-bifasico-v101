"""
sonidos.py
==========
Alarmas SONORAS de la HMI del Separador Bifásico V-101.

Idea (igual que en una sala de control real)
--------------------------------------------
La luz del anunciador solo sirve si alguien mira la pantalla. La BOCINA avisa
aunque el operador esté mirando otra cosa. Siguiendo la práctica de la norma
ISA-18.2 (gestión de alarmas), el sonido depende de la PRIORIDAD:

    Prioridad   Alarmas                              Sonido
    ---------   -----------------------------------  ----------------------------
    CRÍTICA (3) LL/HH de nivel, HH de presión, PSV   sirena de dos tonos (rápida)
    ALTA    (2) H de nivel, H de presión             doble bip agudo
    BAJA    (1) L de nivel, L de presión             un bip grave y lento

Si hay varias alarmas a la vez, suena SOLO la de mayor prioridad.

Silenciar (ACK, "acknowledge")
------------------------------
El operador puede "reconocer" la alarma: la bocina se calla aunque la condición
siga activa (la luz sigue encendida). Vuelve a sonar solo si aparece una alarma
de MAYOR prioridad. Cuando todo se normaliza, el reconocimiento se borra.

Reglas del proyecto que este módulo respeta
-------------------------------------------
* SIN hilos (threading): nunca se espera a que termine un sonido. En Windows se
  usa winsound en modo asíncrono; en Linux/macOS se lanza un programa externo
  con subprocess.Popen (no bloqueante) y se vigila con poll() en cada ciclo.
* SIN dependencias nuevas: los sonidos se SINTETIZAN con NumPy y se guardan como
  archivos .wav con el módulo estándar 'wave'. No hay que descargar nada.
* Si no hay forma de reproducir audio (servidor sin tarjeta de sonido, falta
  'aplay', etc.) el simulador sigue funcionando en silencio, sin errores.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import wave

import numpy as np

import config as cfg

# Niveles de prioridad (números más altos = más urgente).
SIN_ALARMA, BAJA, ALTA, CRITICA = 0, 1, 2, 3

# Qué alarma pertenece a qué prioridad. Las claves son las del diccionario
# estado["ALARMAS"] que produce modelo_fisico.py.
PRIORIDAD_POR_ALARMA = {
    "nivel_LL": CRITICA, "nivel_HH": CRITICA, "presion_HH": CRITICA, "psv": CRITICA,
    "nivel_H": ALTA, "presion_H": ALTA,
    "nivel_L": BAJA, "presion_L": BAJA,
}

NOMBRE_ARCHIVO = {BAJA: "alarma_baja.wav", ALTA: "alarma_alta.wav",
                  CRITICA: "alarma_critica.wav"}


# =============================================================================
# 1. SÍNTESIS DE SONIDOS (NumPy -> .wav)
# =============================================================================
def _tono(frecuencia, duracion, fs, volumen):
    """
    Onda senoidal pura con 'fade' de 10 ms al inicio y al final.
    Sin el fade, el salto brusco de amplitud produce un "clic" molesto.
    """
    t = np.arange(int(duracion * fs)) / fs
    onda = np.sin(2.0 * np.pi * frecuencia * t)
    n_fade = min(int(0.010 * fs), len(onda) // 2)
    envolvente = np.ones_like(onda)
    envolvente[:n_fade] = np.linspace(0.0, 1.0, n_fade)
    envolvente[-n_fade:] = np.linspace(1.0, 0.0, n_fade)
    return volumen * onda * envolvente


def _silencio(duracion, fs):
    return np.zeros(int(duracion * fs))


def sintetizar(prioridad, fs=None, volumen=None):
    """
    Devuelve el patrón (arreglo float en [-1, 1]) de UN ciclo de la alarma.
    El reproductor lo repite en bucle mientras la alarma esté activa.
    """
    fs = fs or cfg.SONIDO_FS
    v = cfg.SONIDO_VOLUMEN if volumen is None else volumen
    if prioridad == CRITICA:
        # Sirena: 4 alternancias rápidas de 960 Hz / 720 Hz (0.15 s c/u) = 0.6 s,
        # más 0.2 s de pausa. Suena "urgente".
        partes = []
        for _ in range(2):
            partes += [_tono(960, 0.15, fs, v), _tono(720, 0.15, fs, v)]
        partes.append(_silencio(0.2, fs))
        return np.concatenate(partes)
    if prioridad == ALTA:
        # Doble bip agudo (1000 Hz, 0.12 s) y pausa larga: ciclo de 1.2 s.
        return np.concatenate([_tono(1000, 0.12, fs, v), _silencio(0.08, fs),
                               _tono(1000, 0.12, fs, v), _silencio(0.88, fs)])
    # BAJA: un solo bip grave (600 Hz, 0.25 s) y pausa larga: ciclo de 2.0 s.
    return np.concatenate([_tono(600, 0.25, fs, v), _silencio(1.75, fs)])


def guardar_wav(ruta, muestras, fs=None):
    """Guarda el arreglo como WAV mono de 16 bits (formato que entiende todo)."""
    fs = fs or cfg.SONIDO_FS
    pcm = np.int16(np.clip(muestras, -1.0, 1.0) * 32767)   # float -> entero 16 bits
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1)       # mono
        w.setsampwidth(2)       # 2 bytes = 16 bits
        w.setframerate(fs)
        w.writeframes(pcm.tobytes())


def generar_archivos(carpeta=None):
    """Crea los 3 .wav (si no existen ya) y devuelve {prioridad: ruta}."""
    carpeta = carpeta or os.path.join(tempfile.gettempdir(), "v101_sonidos")
    os.makedirs(carpeta, exist_ok=True)
    rutas = {}
    for prioridad, nombre in NOMBRE_ARCHIVO.items():
        ruta = os.path.join(carpeta, nombre)
        guardar_wav(ruta, sintetizar(prioridad))     # se regenera: barato (<10 ms)
        rutas[prioridad] = ruta
    return rutas


# =============================================================================
# 2. REPRODUCTORES ("backends"): uno por sistema operativo
# =============================================================================
class ReproductorNulo:
    """Reproductor vacío: no suena nada. Se usa si el equipo no tiene audio."""
    nombre = "sin audio"

    def reproducir(self, ruta):
        pass

    def detener(self):
        pass

    def mantener(self, ruta):
        pass


class ReproductorWindows:
    """
    winsound viene incluido con Python en Windows. SND_LOOP + SND_ASYNC repite
    el archivo solo, sin bloquear el programa (no hacen falta hilos).
    """
    nombre = "winsound (Windows)"

    def __init__(self):
        import winsound
        self._ws = winsound

    def reproducir(self, ruta):
        ws = self._ws
        ws.PlaySound(ruta, ws.SND_FILENAME | ws.SND_ASYNC | ws.SND_LOOP)

    def detener(self):
        self._ws.PlaySound(None, self._ws.SND_PURGE)

    def mantener(self, ruta):
        pass      # el bucle lo hace Windows solo


class ReproductorExterno:
    """
    Linux/macOS: lanza un reproductor de línea de comandos (aplay, paplay,
    pw-play, afplay, ffplay) con Popen. Como Popen NO espera, no bloquea la HMI.
    Al terminar el archivo, 'mantener()' (llamado en cada ciclo) lo relanza.
    """

    def __init__(self, comando):
        self.comando = comando                 # lista, p. ej. ["aplay", "-q"]
        self.nombre = comando[0]
        self._proceso = None

    def reproducir(self, ruta):
        self.detener()
        try:
            self._proceso = subprocess.Popen(
                self.comando + [ruta],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            self._proceso = None

    def detener(self):
        if self._proceso is not None and self._proceso.poll() is None:
            self._proceso.terminate()
        self._proceso = None

    def mantener(self, ruta):
        # poll() devuelve None mientras el proceso sigue vivo.
        if self._proceso is not None and self._proceso.poll() is not None:
            self.reproducir(ruta)


def elegir_reproductor():
    """Escoge el mejor reproductor disponible; si no hay ninguno, el nulo."""
    if sys.platform.startswith("win"):
        try:
            return ReproductorWindows()
        except ImportError:
            return ReproductorNulo()
    candidatos = [["afplay"], ["paplay"], ["pw-play"], ["aplay", "-q"],
                  ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"]]
    for comando in candidatos:
        if shutil.which(comando[0]):
            return ReproductorExterno(comando)
    return ReproductorNulo()


# =============================================================================
# 3. GESTOR DE ALARMAS SONORAS (la lógica de prioridad y reconocimiento)
# =============================================================================
class GestorSonido:
    """
    Decide QUÉ sonido debe sonar en cada ciclo y se lo ordena al reproductor.
    No sabe nada de física ni de ventanas: solo recibe el diccionario de alarmas.
    """

    def __init__(self, reproductor=None, rutas=None, habilitado=None):
        self.reproductor = reproductor or elegir_reproductor()
        self.rutas = rutas if rutas is not None else generar_archivos()
        self.habilitado = cfg.SONIDO_HABILITADO if habilitado is None else habilitado
        self.prioridad = SIN_ALARMA     # prioridad máxima ACTIVA ahora
        self.reconocida = SIN_ALARMA    # prioridad hasta la cual el operador hizo ACK
        self._sonando = SIN_ALARMA      # qué patrón está sonando realmente

    # ---- cálculo de prioridad ------------------------------------------------
    @staticmethod
    def prioridad_maxima(alarmas):
        """Mayor prioridad entre las alarmas activas (0 si no hay ninguna)."""
        return max((p for k, p in PRIORIDAD_POR_ALARMA.items() if alarmas.get(k)),
                   default=SIN_ALARMA)

    # ---- acciones del operador -------------------------------------------------
    def reconocer(self):
        """Botón ACK: calla la bocina hasta que aparezca algo MÁS urgente."""
        self.reconocida = self.prioridad
        self._aplicar()

    def alternar_habilitado(self):
        """Botón de silencio general (mute). Devuelve el nuevo estado."""
        self.habilitado = not self.habilitado
        self._aplicar()
        return self.habilitado

    # ---- llamado en cada ciclo de la HMI ---------------------------------------
    def actualizar(self, alarmas, activo=True):
        """
        'alarmas': estado["ALARMAS"].  'activo': False cuando la simulación está
        en pausa (la bocina se calla; al reanudar vuelve a sonar si sigue la alarma).
        """
        if not activo:
            # Pausa: se calla pero se CONSERVA el ACK del operador.
            self.prioridad = SIN_ALARMA
            self._aplicar()
            return
        self.prioridad = self.prioridad_maxima(alarmas)
        if self.prioridad == SIN_ALARMA:
            self.reconocida = SIN_ALARMA        # todo normalizado: se borra el ACK
        else:
            # Si la alarma bajó de urgencia, el ACK previo no debe "esconder"
            # una futura subida: se recorta al nivel actual.
            self.reconocida = min(self.reconocida, self.prioridad)
        self._aplicar()

    def _aplicar(self):
        """Compara lo que DEBE sonar con lo que SUENA y corrige la diferencia."""
        deseado = SIN_ALARMA
        if self.habilitado and self.prioridad > self.reconocida:
            deseado = self.prioridad
        if deseado != self._sonando:
            self.reproductor.detener()
            if deseado != SIN_ALARMA:
                self.reproductor.reproducir(self.rutas[deseado])
            self._sonando = deseado
        elif deseado != SIN_ALARMA:
            self.reproductor.mantener(self.rutas[deseado])   # relanza si terminó

    @property
    def sonando(self):
        """Prioridad que suena en este momento (0 = silencio)."""
        return self._sonando

    def detener(self):
        """Apaga todo (se llama al cerrar la ventana)."""
        self.reproductor.detener()
        self._sonando = SIN_ALARMA
