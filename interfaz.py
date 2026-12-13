"""
interfaz.py
===========
Interfaz HMI/SCADA del Separador Bifásico V-101 (ventana 1280 x 720).

Organización en 4 cuadrantes:
  1. BARRA SUPERIOR  : título, botones Pausa/Reset y anunciador de alarmas.
  2. PANEL IZQUIERDO : sinóptico animado 2D del recipiente (CTkCanvas).
  3. PANEL DERECHO   : consola de operación estilo Lab-Volt (sliders y switches).
  4. PANEL INFERIOR  : curvas de tendencia en vivo (Matplotlib, últimos 60 s).

Clases de este archivo (de la más pequeña a la más grande):
  * FilaSlider     -> widget reutilizable: etiqueta + slider + valor numérico.
  * Sinoptico      -> dibuja y anima el recipiente sobre un canvas.
  * PanelTendencias-> gráfica Matplotlib incrustada, con buffers de NumPy.
  * InterfazHMI    -> ventana principal; construye todo y ejecuta el ciclo.

REGLA DE ORO DE ESTE ARCHIVO
----------------------------
La interfaz NUNCA calcula física. Solo (a) escribe las órdenes del operador en
el modelo y (b) lee el diccionario que devuelve modelo.paso() para dibujar.

CONCURRENCIA
------------
Nada de threading. El ciclo de simulación es app.after(...): Tkinter vuelve a
llamar a nuestra función cada ~200 ms dentro de su único hilo, así que no hay
condiciones de carrera entre el cálculo y el dibujo.
"""

# --- IMPORTACIONES -----------------------------------------------------------
# math      : seno y coseno para dibujar las tapas semicirculares del recipiente.
# time      : perf_counter() mide cuánto tarda cada ciclo, para compensar el
#             retraso y que el tiempo simulado coincida con el tiempo real.
# traceback : imprime el error en consola SIN detener la simulación si algo falla.
import math
import time
import traceback

# numpy : buffers de historial para las curvas (arreglos rápidos).
import numpy as np

# customtkinter : widgets modernos (botones, sliders, switches) en modo oscuro.
import customtkinter as ctk

# Matplotlib: se usa Figure directamente (NO pyplot) porque pyplot administra
# ventanas propias y puede chocar con el bucle de Tkinter. FigureCanvasTkAgg
# es el "puente" que dibuja la figura dentro de un widget de Tkinter.
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

import config as cfg

# Alarmas sonoras (prioridad ISA-18.2, ACK y mute). Ver sonidos.py.
from sonidos import GestorSonido

# Atajo para no escribir cfg.COLORES[...] en cada línea.
C = cfg.COLORES

# Cada cuántos ciclos se redibuja la gráfica de Matplotlib. Redibujarla es lo
# más costoso de la interfaz; a 1 de cada 2 ciclos (2.5 Hz) se ve fluida y
# libera CPU. Ponlo en 1 si tu equipo es potente y quieres máxima suavidad.
CICLOS_POR_REFRESCO_GRAFICA = 2

# Alarmas "críticas": parpadean en rojo. Las demás (L, H) quedan fijas en amarillo.
ALARMAS_ROJAS = {"nivel_LL", "nivel_HH", "presion_HH", "psv"}


# =============================================================================
# WIDGET REUTILIZABLE: FILA CON SLIDER
# =============================================================================
class FilaSlider(ctk.CTkFrame):
    """
    Una fila de la consola:  [ Etiqueta ] [=====slider=====] [ valor unidad ]

    Evita repetir 6 veces el mismo bloque de código (FT, TT, SP nivel, apertura
    LCV, SP presión, apertura PCV). Hereda de CTkFrame, así que se coloca con
    grid()/pack() como cualquier widget.
    """

    def __init__(self, master, etiqueta, minimo, maximo, inicial, unidad,
                 comando, pasos=None, decimales=1):
        # fg_color="transparent": la fila toma el color del contenedor.
        super().__init__(master, fg_color="transparent")
        self.unidad = unidad            # texto tras el número ("BPD", "%", "PSI")
        self.decimales = decimales      # cuántos decimales mostrar
        self.comando = comando          # función a llamar al mover el slider
        self.habilitado = True

        # La columna 1 (el slider) absorbe el ancho sobrante de la fila.
        self.columnconfigure(1, weight=1)

        self.lbl_nombre = ctk.CTkLabel(self, text=etiqueta, width=168, height=20,
                                       anchor="w", text_color=C["texto"],
                                       font=ctk.CTkFont(size=12))
        self.lbl_nombre.grid(row=0, column=0, padx=(12, 6), pady=3)

        # number_of_steps discretiza el slider (p. ej. de 10 en 10 BPD).
        # Colores: riel gris azulado, tramo recorrido azul (el mismo azul de las
        # curvas PV) y perilla clara. Al deshabilitar se atenúan (ver habilitar()).
        self.slider = ctk.CTkSlider(self, from_=minimo, to=maximo,
                                    number_of_steps=pasos, height=16,
                                    fg_color=C["borde"], progress_color=C["pv"],
                                    button_color="#e6e9ee", button_hover_color="#ffffff",
                                    command=self._al_mover)
        self.slider.grid(row=0, column=1, sticky="ew", padx=6, pady=3)

        self.lbl_valor = ctk.CTkLabel(self, text="", width=92, height=20, anchor="e",
                                      text_color=C["texto"],
                                      font=ctk.CTkFont(family="DejaVu Sans Mono", size=12,
                                                       weight="bold"))
        self.lbl_valor.grid(row=0, column=2, padx=(6, 12), pady=3)

        self.set(inicial)

    def _al_mover(self, valor):
        """Callback interno del slider: refresca el número y avisa al modelo."""
        self._mostrar(valor)
        self.comando(float(valor))

    def _mostrar(self, valor):
        """Escribe el valor formateado, p. ej. '50.0 %'."""
        self.lbl_valor.configure(text=f"{float(valor):.{self.decimales}f} {self.unidad}")

    def set(self, valor):
        """
        Mueve el slider por código (desde el modelo). OJO: CTkSlider.set()
        NO dispara el comando, así que no hay bucle de realimentación.
        """
        self.slider.set(valor)
        self._mostrar(valor)

    def habilitar(self, activo):
        """Activa o desactiva el slider (y atenúa los textos si está inactivo)."""
        self.habilitado = activo
        self.slider.configure(state="normal" if activo else "disabled",
                              progress_color=C["pv"] if activo else "#4a5565",
                              button_color="#e6e9ee" if activo else "#6b7685")
        color = C["texto"] if activo else C["texto_tenue"]
        self.lbl_nombre.configure(text_color=color)
        self.lbl_valor.configure(text_color=color)


# =============================================================================
# SINÓPTICO ANIMADO (cuadrante izquierdo)
# =============================================================================
class Sinoptico:
    """
    Dibuja el separador horizontal V-101 y lo anima.

    Estrategia de rendimiento: todo se CREA UNA SOLA VEZ en __init__ y en cada
    ciclo solo se MODIFICAN propiedades (coords, color, texto) de los ítems ya
    existentes. Borrar y redibujar el canvas completo cada 200 ms sería lento
    y parpadearía.
    """

    # --- Geometría del recipiente (píxeles dentro del canvas) ----------------
    XL, XR = 170, 500            # extremos izquierdo y derecho
    YC = 190                     # eje horizontal central
    R = 58                       # radio de las tapas = mitad de la altura

    def __init__(self, master, ancho=680, alto=385):
        self.ancho, self.alto = ancho, alto
        # CTkCanvas = Canvas de Tkinter adaptado a customtkinter.
        self.canvas = ctk.CTkCanvas(master, width=ancho, height=alto,
                                    bg=C["panel"], highlightthickness=0)
        self.ids = {}            # diccionario nombre -> id de ítems que se actualizan
        self._contorno = self._calcular_contorno()
        self._dibujar_estatico()

    # ---------------------------------------------------------------- geometría
    def _calcular_contorno(self, pasos=32):
        """
        Lista de vértices (x, y) del contorno de la 'cápsula' (cuerpo recto +
        dos tapas semicirculares), recorrida en sentido horario.
        Se calcula una vez y se reutiliza para el gas, el contorno y el líquido.
        """
        pts = []
        # Tapa derecha: ángulo de -90° (arriba) a +90° (abajo), pasando por 0°.
        for i in range(pasos + 1):
            ang = math.radians(-90 + 180 * i / pasos)
            pts.append((self.XR - self.R + self.R * math.cos(ang),
                        self.YC + self.R * math.sin(ang)))
        # Tapa izquierda: de +90° (abajo) a +270° (arriba), pasando por 180°.
        for i in range(pasos + 1):
            ang = math.radians(90 + 180 * i / pasos)
            pts.append((self.XL + self.R + self.R * math.cos(ang),
                        self.YC + self.R * math.sin(ang)))
        return pts

    @staticmethod
    def _aplanar(pares):
        """[(x1,y1),(x2,y2)...] -> [x1,y1,x2,y2...] (formato que pide Tk)."""
        return [v for par in pares for v in par]

    def _puntos_liquido(self, fraccion):
        """
        Polígono del crudo para un nivel dado (0..1 de la altura del recipiente).

        Truco: se toma el contorno completo y a cada vértice que quede POR
        ENCIMA de la superficie se le "aplasta" la altura a la superficie
        (y = max(y, y_superficie)). El resultado es exactamente la intersección
        de la cápsula con el semiplano inferior, con tapas curvas correctas.
        En pantalla, y mayor = más abajo.
        """
        y_fondo = self.YC + self.R
        y_sup = y_fondo - fraccion * 2 * self.R
        return self._aplanar([(x, max(y, y_sup)) for x, y in self._contorno])

    # ------------------------------------------------------- piezas auxiliares
    def _burbuja(self, x, y, texto):
        """Círculo de instrumento ISA (p. ej. 'LT') centrado en (x, y)."""
        self.canvas.create_oval(x - 16, y - 16, x + 16, y + 16,
                                outline=C["texto"], width=2, fill=C["panel"])
        self.canvas.create_text(x, y, text=texto, fill=C["texto"],
                                font=("DejaVu Sans", 9, "bold"))

    def _valvula(self, x, y):
        """
        Válvula de control: cuerpo en 'moño' + vástago + diafragma semicircular.
        Devuelve el id del cuerpo (el que cambia de color según su estado).
        """
        cuerpo = self.canvas.create_polygon(
            x - 15, y - 11, x + 15, y + 11, x + 15, y - 11, x - 15, y + 11,
            fill=C["valvula_cerrada"], outline=C["texto"], width=2)
        self.canvas.create_line(x, y, x, y - 22, fill=C["texto"], width=2)
        self.canvas.create_arc(x - 12, y - 34, x + 12, y - 10, start=0,
                               extent=180, style="chord", fill=C["panel"],
                               outline=C["texto"], width=2)
        return cuerpo

    def _texto(self, nombre, x, y, texto="", color=None, tam=10, negrita=True,
               ancla="center"):
        """Crea un texto actualizable y guarda su id con el nombre dado."""
        self.ids[nombre] = self.canvas.create_text(
            x, y, text=texto, fill=color or C["texto"], anchor=ancla,
            font=("DejaVu Sans", tam, "bold" if negrita else "normal"))

    # --------------------------------------------------------------- dibujo fijo
    def _dibujar_estatico(self):
        cv = self.canvas
        xl, xr, yc, r = self.XL, self.XR, self.YC, self.R

        # ---- Tuberías (se dibujan primero para quedar "detrás" del recipiente)
        # Entrada de mezcla (izquierda), con flecha de sentido de flujo.
        cv.create_line(20, yc, xl + 2, yc, fill=C["borde"], width=8, arrow="last")
        # Salida de GAS: sube desde el recipiente, gira a la derecha.
        cv.create_line(450, yc - r + 4, 450, 60, 610, 60, fill=C["gas"],
                       width=8, arrow="last")
        # Salida de CRUDO: baja desde el fondo, gira a la derecha.
        cv.create_line(400, yc + r - 4, 400, 310, 610, 310, fill=C["crudo"],
                       width=8, arrow="last")

        # ---- Recipiente: gas (fondo), crudo (nivel animado) y contorno ----
        flat = self._aplanar(self._contorno)
        cv.create_polygon(flat, fill=C["gas"], outline="")
        self.ids["liquido"] = cv.create_polygon(
            self._puntos_liquido(0.5), fill=C["crudo"], outline="")
        # Contorno SIN relleno encima de todo, para que el borde quede limpio.
        self.ids["contorno"] = cv.create_polygon(
            flat, fill="", outline=C["borde"], width=4)

        # ---- Instrumentos de campo: línea de impulso + burbuja ISA ----
        # TT-101 (arriba de la entrada) y FT-101 (abajo).
        cv.create_line(80, yc, 80, 156, fill=C["texto_tenue"], width=2)
        self._burbuja(80, 140, "TT")
        cv.create_line(80, yc, 80, 224, fill=C["texto_tenue"], width=2)
        self._burbuja(80, 240, "FT")
        # PT-101 (sobre el recipiente, a la izquierda).
        cv.create_line(225, yc - r, 225, 108, fill=C["texto_tenue"], width=2)
        self._burbuja(225, 92, "PT")
        # LT-101 (bajo el recipiente).
        cv.create_line(260, yc + r, 260, 284, fill=C["texto_tenue"], width=2)
        self._burbuja(260, 300, "LT")

        # ---- PSV-101: triángulo sobre el recipiente + flecha de venteo ----
        cv.create_line(355, yc - r, 355, 112, fill=C["texto_tenue"], width=3)
        self.ids["psv"] = cv.create_polygon(355, 100, 343, 122, 367, 122,
                                            fill=C["valvula_cerrada"],
                                            outline=C["texto"], width=2)
        # Flecha de gas escapando; permanece oculta hasta que la PSV abre.
        self.ids["psv_vent"] = cv.create_line(355, 96, 355, 66, fill=C["alarma"],
                                              width=4, arrow="last", state="hidden")

        # ---- Válvulas de control ----
        self.ids["pcv"] = self._valvula(560, 60)     # PCV-101 en la línea de gas
        self.ids["lcv"] = self._valvula(540, 310)    # LCV-101 en la línea de crudo

        # ---- Rótulos fijos ----
        cv.create_text(642, 60, text="GAS", fill=C["texto_tenue"],
                       font=("DejaVu Sans", 9, "bold"))
        cv.create_text(642, 310, text="CRUDO", fill=C["texto_tenue"],
                       font=("DejaVu Sans", 9, "bold"))

        # ---- Lecturas digitales (se actualizan cada ciclo) ----
        self._texto("t_TT", 80, 106, tam=10)
        self._texto("t_FT", 80, 278, tam=10)
        self._texto("t_PT", 225, 62, tam=10)
        self._texto("t_LT", 260, 336, tam=10)
        self._texto("t_PSV", 355, 52, tam=9)
        self._texto("t_PCV", 560, 100, tam=10)
        self._texto("t_PIC", 560, 118, tam=9, negrita=False)
        self._texto("t_LCV", 540, 348, tam=10)
        self._texto("t_LIC", 540, 366, tam=9, negrita=False)
        self._texto("t_V101", (xl + xr) // 2, yc, tam=11)     # centro del recipiente
        self._texto("t_tiempo", 10, 10, tam=10, ancla="nw", color=C["texto_tenue"])

    # --------------------------------------------------------------- animación
    @staticmethod
    def _color_valvula(apertura, critica):
        """Rojo si está en alarma/bloqueo; verde si abierta; gris si cerrada."""
        if critica:
            return C["alarma"]
        return C["valvula_abierta"] if apertura > 2.0 else C["valvula_cerrada"]

    @staticmethod
    def _color_alarma(alta_alta, alta, normal=None):
        """Color de un texto según severidad: rojo / amarillo / normal."""
        if alta_alta:
            return C["alarma"]
        if alta:
            return C["advertencia"]
        return normal or C["texto"]

    def actualizar(self, e):
        """Refresca todo el sinóptico a partir del dict de estado 'e'."""
        cv, ids, al = self.canvas, self.ids, e["ALARMAS"]

        # 1) Nivel de crudo: se recalcula el polígono del líquido.
        cv.coords(ids["liquido"], *self._puntos_liquido(e["LT"] / 100.0))

        # 2) Contorno del recipiente: rojo en condiciones críticas, ámbar en
        #    avisos, color normal si todo está bien.
        critico = (al["nivel_LL"] or al["nivel_HH"] or al["presion_HH"] or al["psv"])
        aviso = (al["nivel_L"] or al["nivel_H"] or al["presion_L"] or al["presion_H"])
        cv.itemconfigure(ids["contorno"],
                         outline=C["alarma"] if critico
                         else C["advertencia"] if aviso else C["borde"])

        # 3) Lecturas digitales con color según alarma.
        cv.itemconfigure(ids["t_TT"], text=f"TT-101\n{e['TT']:.1f} °F")
        surge = e["SURGE_ACTIVO"]
        cv.itemconfigure(ids["t_FT"],
                         text=f"FT-101\n{e['FT']:.0f} BPD" + ("\n¡SURGE!" if surge else ""),
                         fill=C["alarma"] if surge else C["texto"])
        cv.itemconfigure(ids["t_PT"], text=f"PT-101  {e['PT']:.1f} PSI",
                         fill=self._color_alarma(al["presion_HH"], al["presion_H"] or al["presion_L"]))
        cv.itemconfigure(ids["t_LT"], text=f"LT-101  {e['LT']:.1f} %",
                         fill=self._color_alarma(al["nivel_LL"] or al["nivel_HH"],
                                                 al["nivel_L"] or al["nivel_H"]))
        cv.itemconfigure(ids["t_V101"], text=f"V-101\n{e['LT']:.1f} %")
        cv.itemconfigure(ids["t_tiempo"], text=f"t = {e['tiempo']:7.1f} s")

        # 4) PSV-101: roja con flecha de venteo cuando está abierta.
        cv.itemconfigure(ids["psv"],
                         fill=C["alarma"] if e["PSV_ABIERTA"] else C["valvula_cerrada"])
        cv.itemconfigure(ids["psv_vent"], state="normal" if e["PSV_ABIERTA"] else "hidden")
        cv.itemconfigure(ids["t_PSV"], text="PSV-101 ABIERTA" if e["PSV_ABIERTA"] else "PSV-101",
                         fill=C["alarma"] if e["PSV_ABIERTA"] else C["texto_tenue"])

        # 5) Válvulas: color por estado y lectura de apertura.
        pcv_roja = e["PCV_BLOQUEADA"] or al["presion_HH"]
        lcv_roja = al["nivel_LL"] or al["nivel_HH"]
        cv.itemconfigure(ids["pcv"], fill=self._color_valvula(e["PCV"], pcv_roja))
        cv.itemconfigure(ids["lcv"], fill=self._color_valvula(e["LCV"], lcv_roja))
        cv.itemconfigure(ids["t_PCV"],
                         text="PCV-101 BLOQUEADA" if e["PCV_BLOQUEADA"] else f"PCV-101  {e['PCV']:.1f} %",
                         fill=C["alarma"] if e["PCV_BLOQUEADA"] else C["texto"])
        cv.itemconfigure(ids["t_LCV"], text=f"LCV-101  {e['LCV']:.1f} %")

        # 6) Modo y setpoint de cada controlador.
        modo_p = "AUTO" if e["AUTO_PRES"] else "MANUAL"
        modo_n = "AUTO" if e["AUTO_NIVEL"] else "MANUAL"
        cv.itemconfigure(ids["t_PIC"], text=f"PIC-101 {modo_p} | SP {e['SP_PRES']:.1f} PSI")
        cv.itemconfigure(ids["t_LIC"], text=f"LIC-101 {modo_n} | SP {e['SP_NIVEL']:.1f} %")


# =============================================================================
# PANEL DE TENDENCIAS (cuadrante inferior)
# =============================================================================
class PanelTendencias:
    """
    Dos gráficas lado a lado (Nivel y Presión) con PV y SP en los últimos 60 s.

    Rendimiento (deuda técnica del handover): los ejes y las líneas se crean
    UNA vez; en cada refresco solo se cambian los datos con set_ydata() y se
    pide un redibujado con draw_idle(). Nunca se usa ax.clear().
    """

    def __init__(self, master):
        n = cfg.N_MUESTRAS
        # Eje X relativo: -59.8 s ... 0 s ("0" es siempre el instante actual).
        # Como el eje X nunca cambia, no hay que recalcular límites.
        self.t = np.linspace(-(n - 1) * cfg.DT, 0.0, n)

        # Buffers del historial. Se inician en NaN (Not a Number): Matplotlib
        # no dibuja los NaN, así la curva "entra" desde la derecha al arrancar.
        self.buf = {k: np.full(n, np.nan)
                    for k in ("nivel", "sp_nivel", "presion", "sp_presion")}

        self.fig = Figure(figsize=(12.4, 2.2), dpi=100, facecolor=C["panel"])
        self.ax_n = self.fig.add_subplot(121)
        self.ax_p = self.fig.add_subplot(122)
        # Márgenes manuales (más predecibles que tight_layout al redimensionar).
        self.fig.subplots_adjust(left=0.055, right=0.985, bottom=0.25, top=0.82, wspace=0.16)

        self.l_n, self.l_nsp = self._preparar(
            self.ax_n, "NIVEL  LT-101 / LIC-101", "Nivel [%]", (0, 100),
            "LT-101 (PV)", "SP LIC-101",
            umbrales=[(cfg.ALM_NIVEL_LL, "r"), (cfg.ALM_NIVEL_L, "a"),
                      (cfg.ALM_NIVEL_H, "a"), (cfg.ALM_NIVEL_HH, "r")])
        self.l_p, self.l_psp = self._preparar(
            self.ax_p, "PRESIÓN  PT-101 / PIC-101", "Presión [PSI]", (0, 150),
            "PT-101 (PV)", "SP PIC-101",
            umbrales=[(cfg.ALM_PRES_L, "a"), (cfg.ALM_PRES_H, "a"),
                      (cfg.ALM_PRES_HH, "r"), (cfg.P_PSV_APERTURA, "r")])

        # Puente Matplotlib -> Tkinter.
        self.canvas = FigureCanvasTkAgg(self.fig, master=master)
        self.widget = self.canvas.get_tk_widget()
        self.widget.configure(bg=C["panel"], highlightthickness=0)

    def _preparar(self, ax, titulo, ylabel, ylim, nombre_pv, nombre_sp, umbrales):
        """Estiliza un eje (modo oscuro) y crea sus dos líneas vacías (PV y SP)."""
        ax.set_facecolor(C["fondo"])
        ax.set_title(titulo, color=C["texto"], fontsize=10, fontweight="bold", loc="left")
        ax.set_ylabel(ylabel, color=C["texto_tenue"], fontsize=9)
        ax.set_xlabel("Tiempo [s]  (0 = ahora)", color=C["texto_tenue"], fontsize=8)
        ax.set_xlim(-cfg.VENTANA_TENDENCIA_S, 0)
        ax.set_ylim(*ylim)
        ax.tick_params(colors=C["texto_tenue"], labelsize=8)
        for spine in ax.spines.values():
            spine.set_color(C["borde"])
        ax.grid(True, color=C["borde"], alpha=0.35, linewidth=0.6)

        # Líneas horizontales finas con los umbrales de alarma (rojo/ámbar).
        for valor, tipo in umbrales:
            ax.axhline(valor, color=C["alarma"] if tipo == "r" else C["advertencia"],
                       linestyle=":", linewidth=0.9, alpha=0.55)

        vacio = np.full(cfg.N_MUESTRAS, np.nan)
        l_pv, = ax.plot(self.t, vacio, color=C["pv"], linewidth=1.8, label=nombre_pv)
        l_sp, = ax.plot(self.t, vacio, color=C["sp"], linewidth=1.2,
                        linestyle="--", label=nombre_sp)
        leyenda = ax.legend(loc="upper left", fontsize=8, facecolor=C["panel"],
                            edgecolor=C["borde"], labelcolor=C["texto"], ncol=2)
        leyenda.get_frame().set_alpha(0.85)
        return l_pv, l_sp

    def registrar(self, e):
        """
        Agrega una muestra al final de cada buffer y descarta la más antigua
        (ventana deslizante): desplaza todo una posición a la izquierda y
        escribe el dato nuevo en la última casilla.
        """
        for clave, valor in (("nivel", e["LT"]), ("sp_nivel", e["SP_NIVEL"]),
                             ("presion", e["PT"]), ("sp_presion", e["SP_PRES"])):
            b = self.buf[clave]
            b[:-1] = b[1:]
            b[-1] = valor

    def refrescar(self):
        """Vuelca los buffers a las líneas y programa el redibujado."""
        self.l_n.set_ydata(self.buf["nivel"])
        self.l_nsp.set_ydata(self.buf["sp_nivel"])
        self.l_p.set_ydata(self.buf["presion"])
        self.l_psp.set_ydata(self.buf["sp_presion"])
        # draw_idle: Matplotlib redibuja cuando Tkinter esté libre (no bloquea).
        self.canvas.draw_idle()

    def limpiar(self):
        """Vacía el historial (botón Reset)."""
        for b in self.buf.values():
            b[:] = np.nan
        self.refrescar()


# =============================================================================
# VENTANA PRINCIPAL
# =============================================================================
class InterfazHMI(ctk.CTk):
    """
    Ventana principal de la HMI. Hereda de ctk.CTk (la ventana raíz), por lo
    que 'self' es a la vez la ventana, el objeto que ejecuta mainloop() y el
    que programa el ciclo con self.after(...).
    """

    def __init__(self, modelo):
        super().__init__()
        self.modelo = modelo             # el motor físico (inyectado desde main.py)
        self.pausado = False
        self.ciclo = 0                   # contador de ciclos (para parpadeos/refrescos)
        self._id_after = None            # id del after pendiente (para cancelarlo al cerrar)
        self._cache_luces = {}           # último color de cada luz (evita reconfigurar en vano)
        self.sonido = GestorSonido()     # bocina: decide y ordena el sonido de alarma

        # --- Ventana ---
        ctk.set_appearance_mode("dark")
        self.title("Estación de Separación Bifásica V-101")
        self.geometry("1280x720")
        self.resizable(False, False)     # el sinóptico tiene coordenadas fijas
        self.configure(fg_color=C["fondo"])
        # Al cerrar: cancelar el ciclo pendiente para no dejar errores en consola.
        self.protocol("WM_DELETE_WINDOW", self._al_cerrar)

        # --- Rejilla principal: fila 0 barra, fila 1 (sinóptico|consola), fila 2 tendencias ---
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=0)
        self.grid_rowconfigure(2, weight=1)

        self._construir_barra_superior()
        self._construir_sinoptico()
        self._construir_consola()
        self._construir_tendencias()

        # Primer dibujado con el estado inicial y arranque del ciclo.
        self._sincronizar_controles()
        self._actualizar_vista(self.modelo.obtener_estado())
        self._ciclo()

    # ------------------------------------------------------------------ cuadrante 1
    def _construir_barra_superior(self):
        barra = ctk.CTkFrame(self, fg_color=C["panel"], corner_radius=0, height=64)
        barra.grid(row=0, column=0, columnspan=2, sticky="ew")
        barra.grid_propagate(False)               # respeta la altura de 64 px
        # Filete inferior: separa visualmente la barra del resto de la pantalla.
        ctk.CTkFrame(barra, fg_color=C["borde"], height=1, corner_radius=0
                     ).place(relx=0, rely=1.0, anchor="sw", relwidth=1.0)

        # Bloque de título: nombre del equipo + subtítulo tenue.
        titulo = ctk.CTkFrame(barra, fg_color="transparent")
        titulo.pack(side="left", padx=(18, 16))
        ctk.CTkLabel(titulo, text="SEPARADOR BIFÁSICO V-101", anchor="w",
                     font=ctk.CTkFont(size=17, weight="bold"),
                     text_color=C["texto"]).pack(anchor="w")
        ctk.CTkLabel(titulo, text="HMI / SCADA  ·  ISA-5.1", anchor="w",
                     font=ctk.CTkFont(size=11), text_color=C["texto_tenue"]
                     ).pack(anchor="w")

        # Botones de la simulación: misma altura y mismo radio para todos.
        estilo = dict(height=34, corner_radius=8, font=ctk.CTkFont(size=12, weight="bold"))
        self.btn_pausa = ctk.CTkButton(barra, text="⏸  Pausa", width=104,
                                       command=self._al_pausar, **estilo)
        self.btn_pausa.pack(side="left", padx=4, pady=15)
        ctk.CTkButton(barra, text="↺  Reset", width=88, fg_color="#5a6270",
                      hover_color="#707a8a", command=self._al_reset, **estilo
                      ).pack(side="left", padx=4, pady=15)
        # Bocina: ACK (reconocer = callar la alarma actual) y mute general.
        ctk.CTkButton(barra, text="ACK", width=56, fg_color="#a8332b",
                      hover_color="#c4423a", command=self._al_reconocer, **estilo
                      ).pack(side="left", padx=(14, 4), pady=15)
        self.btn_sonido = ctk.CTkButton(barra, text="Sonido ON", width=92,
                                        fg_color="#5a6270", hover_color="#707a8a",
                                        command=self._al_alternar_sonido, **estilo)
        self.btn_sonido.pack(side="left", padx=4, pady=15)
        self._actualizar_boton_sonido()

        # Anunciador de alarmas: tres "cápsulas" (de derecha a izquierda).
        self.luces = {}
        self._crear_grupo_luces(barra, "SEGURIDAD", [("psv", "PSV")], ancho=54)
        self._crear_grupo_luces(barra, "PRESIÓN", [("presion_HH", "HH"),
                                                   ("presion_H", "H"),
                                                   ("presion_L", "L")])
        self._crear_grupo_luces(barra, "NIVEL", [("nivel_HH", "HH"),
                                                 ("nivel_H", "H"),
                                                 ("nivel_L", "L"),
                                                 ("nivel_LL", "LL")])

    def _crear_luz(self, padre, clave, texto, ancho=40):
        """Crea un indicador (etiqueta redondeada) y lo registra en self.luces."""
        luz = ctk.CTkLabel(padre, text=texto, width=ancho, height=28,
                           corner_radius=6, fg_color=C["luz_apagada"],
                           text_color=C["texto_tenue"],
                           font=ctk.CTkFont(size=12, weight="bold"))
        luz.pack(side="left", padx=2, pady=6)
        self.luces[clave] = luz

    def _crear_grupo_luces(self, padre, titulo, definiciones, ancho=40):
        """
        Cápsula con rótulo y sus luces. La cápsula se coloca a la derecha; las
        definiciones se dan de mayor a menor severidad, por eso se recorren al
        revés para que dentro de la cápsula se lean LL, L, H, HH de izquierda
        a derecha.
        """
        capsula = ctk.CTkFrame(padre, fg_color=C["panel_2"], corner_radius=10)
        capsula.pack(side="right", padx=(0, 10), pady=10)
        ctk.CTkLabel(capsula, text=titulo, text_color=C["texto_tenue"],
                     font=ctk.CTkFont(size=10, weight="bold")
                     ).pack(side="left", padx=(10, 4))
        for clave, texto in reversed(definiciones):
            self._crear_luz(capsula, clave, texto, ancho)
        # Pequeño margen a la derecha de la última luz.
        ctk.CTkFrame(capsula, width=4, height=1, fg_color="transparent").pack(side="left")

    # ------------------------------------------------------------------ cuadrante 2
    def _construir_sinoptico(self):
        marco = ctk.CTkFrame(self, fg_color=C["panel"], corner_radius=10,
                             border_width=1, border_color=C["borde"])
        marco.grid(row=1, column=0, padx=(12, 6), pady=(12, 6), sticky="nsew")
        self.sinoptico = Sinoptico(marco)
        # expand=True centra el sinóptico si el marco es más alto que el canvas.
        self.sinoptico.canvas.pack(expand=True, padx=8, pady=8)

    # ------------------------------------------------------------------ cuadrante 3
    def _seccion(self, titulo):
        """Crea un recuadro de la consola con su cabecera y lo devuelve."""
        marco = ctk.CTkFrame(self.consola, fg_color=C["panel_2"], corner_radius=8)
        marco.pack(fill="x", padx=10, pady=(0, 4))
        cabecera = ctk.CTkFrame(marco, fg_color="transparent")
        cabecera.pack(fill="x")
        ctk.CTkLabel(cabecera, text=titulo, text_color=C["pv"],
                     font=ctk.CTkFont(size=12, weight="bold")
                     ).pack(side="left", padx=12, pady=(6, 0))
        # Filete bajo la cabecera: ordena visualmente título y contenido.
        ctk.CTkFrame(marco, fg_color=C["borde"], height=1, corner_radius=0
                     ).pack(fill="x", padx=12, pady=(2, 1))
        return marco, cabecera

    def _construir_consola(self):
        m = self.modelo
        self.consola = ctk.CTkFrame(self, fg_color=C["panel"], corner_radius=10,
                                    border_width=1, border_color=C["borde"])
        self.consola.grid(row=1, column=1, padx=(6, 12), pady=(12, 6), sticky="nsew")
        # Margen superior interno (los recuadros se apilan con pack).
        ctk.CTkFrame(self.consola, fg_color="transparent", height=2).pack()

        # --- Entradas de proceso (las "perturbaciones normales" del pozo) ---
        marco, _ = self._seccion("ENTRADAS DE PROCESO")
        self.fila_ft = FilaSlider(marco, "FT-101  Caudal entrada", cfg.Q_IN_MIN,
                                  cfg.Q_IN_MAX, m.q_in_sp, "BPD",
                                  lambda v: setattr(self.modelo, "q_in_sp", v),
                                  pasos=200, decimales=0)
        self.fila_ft.pack(fill="x")
        self.fila_tt = FilaSlider(marco, "TT-101  Temperatura", cfg.T_MIN,
                                  cfg.T_MAX, m.t_sp, "°F",
                                  lambda v: setattr(self.modelo, "t_sp", v),
                                  pasos=160, decimales=0)
        self.fila_tt.pack(fill="x", pady=(0, 4))

        # --- Lazo de NIVEL ---
        marco, cab = self._seccion("LAZO DE NIVEL  LIC-101 → LCV-101")
        self.sw_nivel = ctk.CTkSwitch(cab, text="AUTO", width=110, progress_color="#2e8b57",
                                      command=self._al_cambiar_modo_nivel,
                                      font=ctk.CTkFont(size=12, weight="bold"))
        self.sw_nivel.pack(side="right", padx=12, pady=(6, 0))
        self.fila_sp_nivel = FilaSlider(marco, "Setpoint nivel", 5, 95,
                                        m.sp_nivel, "%",
                                        lambda v: setattr(self.modelo, "sp_nivel", v),
                                        pasos=180, decimales=1)
        self.fila_sp_nivel.pack(fill="x")
        self.fila_lcv = FilaSlider(marco, "LCV-101  Apertura", 0, 100,
                                   m.lcv_manual, "%",
                                   lambda v: setattr(self.modelo, "lcv_manual", v),
                                   pasos=200, decimales=1)
        self.fila_lcv.pack(fill="x", pady=(0, 4))

        # --- Lazo de PRESIÓN ---
        marco, cab = self._seccion("LAZO DE PRESIÓN  PIC-101 → PCV-101")
        self.sw_presion = ctk.CTkSwitch(cab, text="AUTO", width=110, progress_color="#2e8b57",
                                        command=self._al_cambiar_modo_presion,
                                        font=ctk.CTkFont(size=12, weight="bold"))
        self.sw_presion.pack(side="right", padx=12, pady=(6, 0))
        self.fila_sp_pres = FilaSlider(marco, "Setpoint presión", 20, 120,
                                       m.sp_presion, "PSI",
                                       lambda v: setattr(self.modelo, "sp_presion", v),
                                       pasos=200, decimales=1)
        self.fila_sp_pres.pack(fill="x")
        self.fila_pcv = FilaSlider(marco, "PCV-101  Apertura", 0, 100,
                                   m.pcv_manual, "%",
                                   lambda v: setattr(self.modelo, "pcv_manual", v),
                                   pasos=200, decimales=1)
        self.fila_pcv.pack(fill="x", pady=(0, 4))

        # --- Perturbaciones / fallas ---
        marco, _ = self._seccion("PERTURBACIONES Y FALLAS")
        fila = ctk.CTkFrame(marco, fg_color="transparent")
        fila.pack(fill="x", padx=12, pady=(4, 10))
        fila.columnconfigure((0, 1), weight=1)
        estilo = dict(height=36, corner_radius=8, font=ctk.CTkFont(size=12, weight="bold"))
        self.btn_surge = ctk.CTkButton(fila, text="⚡ Golpe de flujo (Surge)",
                                       fg_color="#b9791f", hover_color="#d18e2c",
                                       command=self.modelo.activar_surge, **estilo)
        self.btn_surge.grid(row=0, column=0, padx=(0, 6), sticky="ew")
        self.btn_bloqueo = ctk.CTkButton(fila, text="⛔ Bloquear PCV-101",
                                         fg_color="#a8332b", hover_color="#c4423a",
                                         command=self._al_bloquear_pcv, **estilo)
        self.btn_bloqueo.grid(row=0, column=1, padx=(6, 0), sticky="ew")

    # ------------------------------------------------------------------ cuadrante 4
    def _construir_tendencias(self):
        marco = ctk.CTkFrame(self, fg_color=C["panel"], corner_radius=10,
                             border_width=1, border_color=C["borde"])
        marco.grid(row=2, column=0, columnspan=2, padx=12, pady=(6, 12), sticky="nsew")
        self.tendencias = PanelTendencias(marco)
        self.tendencias.widget.pack(fill="both", expand=True, padx=10, pady=8)

    # ------------------------------------------------------------- eventos de usuario
    def _al_pausar(self):
        """Alterna entre simulación en marcha y en pausa."""
        self.pausado = not self.pausado
        self.btn_pausa.configure(text="▶  Reanudar" if self.pausado else "⏸  Pausa",
                                 fg_color="#2e8b57" if self.pausado else ["#3a7ebf", "#1f538d"])

    def _al_reset(self):
        """Reinicia el proceso, los controles y el historial de tendencias."""
        self.modelo.reiniciar()
        self.tendencias.limpiar()
        self._sincronizar_controles()
        self._actualizar_vista(self.modelo.obtener_estado())

    def _al_cambiar_modo_nivel(self):
        """Switch AUTO/MANUAL de LIC-101 (el modelo hace la transferencia sin salto)."""
        self.modelo.set_modo_nivel(bool(self.sw_nivel.get()))
        self._sincronizar_controles()

    def _al_cambiar_modo_presion(self):
        """Switch AUTO/MANUAL de PIC-101."""
        self.modelo.set_modo_presion(bool(self.sw_presion.get()))
        self._sincronizar_controles()

    def _al_bloquear_pcv(self):
        """Alterna el bloqueo de PCV-101 (falla mecánica simulada)."""
        self.modelo.set_bloqueo_pcv(not self.modelo.pcv_bloqueada)
        self._actualizar_boton_bloqueo()

    def _al_reconocer(self):
        """Botón ACK: calla la bocina mientras no aparezca una alarma más urgente."""
        self.sonido.reconocer()

    def _al_alternar_sonido(self):
        """Botón Sonido ON/OFF: activa o silencia por completo las alarmas sonoras."""
        self.sonido.alternar_habilitado()
        self._actualizar_boton_sonido()

    def _actualizar_boton_sonido(self):
        self.btn_sonido.configure(text="Sonido ON" if self.sonido.habilitado else "Sonido OFF",
                                  fg_color="#5a6270" if self.sonido.habilitado else "#8a5a1f")

    def _al_cerrar(self):
        """Cierre ordenado: apaga la bocina, cancela el ciclo pendiente y destruye la ventana."""
        self.sonido.detener()
        if self._id_after is not None:
            self.after_cancel(self._id_after)
        self.destroy()

    # ------------------------------------------------------------ sincronización GUI<->modelo
    def _actualizar_boton_bloqueo(self):
        bloqueada = self.modelo.pcv_bloqueada
        self.btn_bloqueo.configure(
            text="✔ Liberar PCV-101" if bloqueada else "⛔ Bloquear PCV-101",
            fg_color="#2e8b57" if bloqueada else "#a8332b",
            hover_color="#3aa468" if bloqueada else "#c4423a")

    def _sincronizar_controles(self):
        """
        Pone sliders, switches y botones en el estado real del modelo.
        Se usa al arrancar, al hacer Reset y al cambiar AUTO/MANUAL.
        Regla: en AUTO se habilita el SETPOINT; en MANUAL, la APERTURA.
        """
        m = self.modelo
        self.fila_ft.set(m.q_in_sp)
        self.fila_tt.set(m.t_sp)
        self.fila_sp_nivel.set(m.sp_nivel)
        self.fila_sp_pres.set(m.sp_presion)

        for auto, switch, fila_sp, fila_val, apertura_manual in (
                (m.modo_nivel_auto, self.sw_nivel, self.fila_sp_nivel, self.fila_lcv, m.lcv_manual),
                (m.modo_presion_auto, self.sw_presion, self.fila_sp_pres, self.fila_pcv, m.pcv_manual)):
            switch.select() if auto else switch.deselect()
            switch.configure(text="AUTO" if auto else "MANUAL")
            fila_sp.habilitar(auto)
            fila_val.habilitar(not auto)
            if not auto:
                fila_val.set(apertura_manual)   # en manual el slider manda
        self._actualizar_boton_bloqueo()

    # ------------------------------------------------------------------ vista
    def _actualizar_luces(self, alarmas):
        """
        Anunciador: apagada (gris) / amarilla fija (L, H) / roja parpadeante
        (LL, HH, PSV). Solo se reconfigura una luz si su color realmente cambió.
        """
        fase_on = (self.ciclo // 3) % 2 == 0       # cambia cada ~0.6 s
        for clave, luz in self.luces.items():
            if not alarmas[clave]:
                fg, txt = C["luz_apagada"], C["texto_tenue"]
            elif clave in ALARMAS_ROJAS:
                fg, txt = (C["alarma"] if fase_on else C["alarma_oscura"]), "#ffffff"
            else:
                fg, txt = C["advertencia"], "#1a1a1a"
            if self._cache_luces.get(clave) != (fg, txt):
                luz.configure(fg_color=fg, text_color=txt)
                self._cache_luces[clave] = (fg, txt)

    def _actualizar_vista(self, estado):
        """Redibuja todo lo que depende del estado del proceso."""
        self.sinoptico.actualizar(estado)
        self._actualizar_luces(estado["ALARMAS"])
        self.sonido.actualizar(estado["ALARMAS"])
        # En AUTO el slider de apertura (deshabilitado) muestra la salida real del PI.
        if estado["AUTO_NIVEL"]:
            self.fila_lcv.set(estado["LCV"])
        if estado["AUTO_PRES"]:
            self.fila_pcv.set(estado["PCV"])

    # ------------------------------------------------------------------ ciclo
    def _ciclo(self):
        """
        Corazón de la simulación. Cada ~200 ms:
          1) avanza el modelo un paso (si no está en pausa),
          2) guarda la muestra para las tendencias,
          3) redibuja,
          4) se reprograma a sí mismo con after().
        El retraso se compensa descontando lo que tardó este ciclo, así 60 s de
        simulación duran ~60 s de reloj aunque el dibujado sea lento.
        """
        inicio = time.perf_counter()
        if not self.pausado:
            try:
                estado = self.modelo.paso()
                self.tendencias.registrar(estado)
                self._actualizar_vista(estado)
                if self.ciclo % CICLOS_POR_REFRESCO_GRAFICA == 0:
                    self.tendencias.refrescar()
            except Exception:
                # Un error de dibujo no debe congelar toda la HMI en plena
                # defensa: se imprime en consola y el ciclo continúa.
                traceback.print_exc()
        else:
            # En pausa la bocina se calla (al reanudar vuelve si la alarma sigue).
            self.sonido.actualizar({}, activo=False)
        self.ciclo += 1
        gastado_ms = (time.perf_counter() - inicio) * 1000.0
        espera = max(1, int(cfg.INTERVALO_MS - gastado_ms))
        self._id_after = self.after(espera, self._ciclo)
