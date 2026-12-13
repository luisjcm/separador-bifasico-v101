"""
config.py
=========
Configuración central del simulador del Separador Bifásico Horizontal V-101.

¿POR QUÉ EXISTE ESTE ARCHIVO?
-----------------------------
Aquí vive TODO número "mágico" del proyecto: rangos de instrumentos, constantes
físicas, sintonía de los PI, límites de alarma y colores de la HMI.
Si en la defensa te piden "¿qué pasa si el PSV dispara a 120 PSI?" o "¿y si el
tanque es más grande?", cambias UNA línea aquí y no tocas la lógica del modelo
(modelo_fisico.py) ni la interfaz (interfaz.py).

Este archivo no contiene funciones: solo constantes (por convención, en
MAYÚSCULAS). Los demás módulos lo importan así:   import config as cfg
y lo usan así:                                      cfg.KP_NIVEL
"""

# =============================================================================
# 1. TIEMPO DE SIMULACIÓN
# =============================================================================

# Paso de integración (en segundos). Cada llamada a ModeloSeparador.paso()
# avanza el proceso exactamente DT segundos "de planta".
# 0.2 s equivale a 5 Hz: suficientemente fino para que las curvas se vean
# suaves y suficientemente lento para que Tkinter/Matplotlib no se saturen.
DT = 0.2

# Intervalo (en milisegundos) que usará app.after(...) en la interfaz.
# Se deriva de DT para que el tiempo simulado vaya en tiempo real (1:1).
INTERVALO_MS = int(DT * 1000)

# Ancho de la ventana de tendencias (segundos) y número de muestras que caben
# en ella. Lo usará la gráfica de Matplotlib (buffers de NumPy).
VENTANA_TENDENCIA_S = 60
N_MUESTRAS = int(VENTANA_TENDENCIA_S / DT)   # 60 / 0.2 = 300 puntos

# =============================================================================
# 2. TAGS ISA-5.1 (identificación de instrumentos)
# =============================================================================
# Formato ISA-5.1:  [Variable medida][Función] - [Número de lazo]
#   F = Flow (flujo)   T = Temperature   L = Level   P = Pressure
#   T = Transmitter    IC = Indicating Controller   CV = Control Valve
#   SV = Safety Valve
# Se guardan como constantes para no escribir el texto "a mano" en 20 sitios
# (un error tipográfico en un tag se vería feo en la defensa).
TAG_EQUIPO = "V-101"      # el recipiente (separador bifásico)
TAG_FT = "FT-101"         # Transmisor de flujo de entrada
TAG_TT = "TT-101"         # Transmisor de temperatura
TAG_LT = "LT-101"         # Transmisor de nivel
TAG_LIC = "LIC-101"       # Controlador indicador de nivel (PI)
TAG_LCV = "LCV-101"       # Válvula de control de nivel (salida de crudo)
TAG_PT = "PT-101"         # Transmisor de presión
TAG_PIC = "PIC-101"       # Controlador indicador de presión (PI)
TAG_PCV = "PCV-101"       # Válvula de control de presión (salida de gas)
TAG_PSV = "PSV-101"       # Válvula de seguridad por sobrepresión

# =============================================================================
# 3. RANGOS DE INSTRUMENTACIÓN (rango calibrado de cada transmisor)
# =============================================================================
Q_IN_MIN, Q_IN_MAX = 0.0, 2000.0      # FT-101: caudal de entrada [BPD]
T_MIN, T_MAX = 60.0, 220.0            # TT-101: temperatura [°F]
NIVEL_MIN, NIVEL_MAX = 0.0, 100.0     # LT-101: nivel de crudo [%]
P_MIN, P_MAX = 0.0, 150.0             # PT-101: presión de gas [PSI]
VALVULA_MIN, VALVULA_MAX = 0.0, 100.0 # LCV/PCV: apertura [%]

# Tope físico interno de la presión (solo protege contra desbordes
# numéricos si el usuario fuerza condiciones absurdas; está por encima
# del rango del transmisor para que PT-101 pueda "saturar" en 150).
P_FISICA_TOPE = 200.0

# =============================================================================
# 4. PARÁMETROS FÍSICOS DEL MODELO
# =============================================================================
# --- Balance de nivel (crudo) ---
# Caudal máximo que sale con LCV-101 al 100 % y presión de referencia [BPD].
Q_OUT_MAX = 2000.0
# Presión de referencia para el término sqrt(P/P_ref) de la ecuación de
# descarga (a esa presión y LCV=50 %, sale exactamente Q_OUT_MAX/2).
P_REF_LIQUIDO = 80.0
# "Capacidad" del tanque: cuántos [BPD·s] hacen falta para subir 1 % de nivel.
# Con 500, un desbalance de 1000 BPD mueve el nivel 2 %/s. Mayor valor =
# recipiente más "grande" y lento; menor valor = más nervioso.
C_TANQUE = 500.0

# --- Balance de presión (gas) ---
# k_in : cuántos PSI/s aporta cada BPD de entrada (relación gas-petróleo, GOR).
# k_out: velocidad con que la PCV-101 desahoga gas, [1/s] a PCV=100 %.
# Valores elegidos para que, con 1000 BPD, el equilibrio a 80 PSI ocurra con
# PCV ≈ 39 % (zona media de la válvula = buen margen de control en ambos lados).
K_IN = 0.0048
K_OUT = 0.16

# --- Efecto térmico (Ley de gases ideales, P ∝ T absoluta) ---
T_REF = 100.0        # temperatura de referencia [°F] a la que P_base = P_real
RANKINE = 459.67     # °F + 459.67 = °R (escala absoluta; evita dividir por 0)
# Inercia térmica: el fluido tarda en calentarse/enfriarse. TT-101 sigue al
# valor del slider con una constante de tiempo de 8 s (primer orden).
TAU_TEMP = 8.0

# --- Válvula de seguridad PSV-101 (mecánica, NO la gobierna el PI) ---
P_PSV_APERTURA = 135.0           # abre al alcanzar esta presión [PSI]
P_PSV_CIERRE = 121.5             # se reasienta aquí (10 % de "blowdown") [PSI]
K_PSV = 1.0                      # [PSI/s por cada PSI sobre el reasiento]

# --- Perturbación "Golpe de flujo / Surge" ---
DURACION_SURGE_S = 15.0          # tiempo que el caudal se queda al máximo [s]

# =============================================================================
# 5. SINTONÍA DE LOS CONTROLADORES PI
# =============================================================================
# Ambos lazos son de ACCIÓN DIRECTA: error e = PV - SP. Si el nivel/presión
# sube por encima del setpoint, e > 0 y la válvula ABRE más para desahogar.
#   u(t) = Kp·e + Ki·Σ(e·dt)       con u en [0, 100] % de apertura.
# Unidades: Kp [% apertura / % nivel] (o / PSI); Ki [% apertura / (unidad·s)].
KP_NIVEL, KI_NIVEL = 4.0, 0.2    # LIC-101
KP_PRES, KI_PRES = 3.0, 0.3      # PIC-101

# Cota de seguridad del aporte integral Ki·I, en % de apertura equivalente:
# se permite que Ki·I vaya de -200 a +200 %. NO se limita a [0, 100] porque
# cuando el error es grande el término proporcional (Kp·e) puede valer, por
# ejemplo, -80 %, y el integral debe poder aportar +140 % para sostener la
# válvula donde está (necesario para la transferencia sin salto MANUAL->AUTO).
# El anti-windup "principal" es la integración condicional de ControladorPI.
PI_LIMITE_INTEGRAL = 200.0

# =============================================================================
# 6. LÍMITES DE ALARMA
# =============================================================================
# Nomenclatura: LL = Low-Low, L = Low, H = High, HH = High-High.
ALM_NIVEL_LL = 15.0   # [%]  nivel < 15 -> LL (riesgo de pasar gas a la línea de crudo)
ALM_NIVEL_L = 25.0    # [%]  nivel < 25 -> L
ALM_NIVEL_H = 75.0    # [%]  nivel > 75 -> H
ALM_NIVEL_HH = 85.0   # [%]  nivel > 85 -> HH (riesgo de arrastre de líquido al gas)
ALM_PRES_L = 40.0     # [PSI]
ALM_PRES_H = 110.0    # [PSI]
ALM_PRES_HH = 130.0   # [PSI]  (justo debajo del disparo del PSV a 135)

# =============================================================================
# 7. CONDICIONES INICIALES (el simulador arranca ya en régimen estable)
# =============================================================================
Q_IN_INICIAL = 1000.0     # [BPD]
T_INICIAL = 120.0         # [°F]
SP_NIVEL_INICIAL = 50.0   # [%]
SP_PRES_INICIAL = 80.0    # [PSI]

# =============================================================================
# 8. PALETA DE COLORES DE LA HMI (modo oscuro industrial)
# =============================================================================
# Se define aquí para que cambiar el "look" completo sea editar este dict.
COLORES = {
    "fondo": "#14171c",         # fondo general
    "panel": "#1e232b",         # fondo de paneles
    "panel_2": "#262c36",       # fondo de las secciones dentro de la consola
    "luz_apagada": "#2a2f38",   # indicador del anunciador sin alarma
    "alarma_oscura": "#7b2a24", # rojo apagado (fase "off" del parpadeo)
    "borde": "#3a4350",         # contorno de recipiente/tuberías
    "texto": "#e6e9ee",         # texto normal
    "texto_tenue": "#8a94a3",   # etiquetas secundarias
    "crudo": "#b9791f",         # líquido (ámbar/marrón)
    "gas": "#2b3a4a",           # zona de gas dentro del recipiente
    "valvula_abierta": "#2ecc71",  # verde
    "valvula_cerrada": "#7f8c8d",  # gris
    "alarma": "#e74c3c",        # rojo
    "advertencia": "#f1c40f",   # amarillo (L / H)
    "pv": "#3498db",            # curva de variable de proceso
    "sp": "#ecf0f1",            # curva punteada de setpoint
}

# =============================================================================
# 9. ALARMAS SONORAS (módulo sonidos.py)
# =============================================================================
SONIDO_HABILITADO = True   # arranca con la bocina activa (botón 'Sonido' para silenciar todo)
SONIDO_FS = 22050          # [Hz] frecuencia de muestreo de los .wav sintetizados
SONIDO_VOLUMEN = 0.5       # 0.0 .. 1.0 (amplitud de la onda; el volumen real lo da el equipo)
