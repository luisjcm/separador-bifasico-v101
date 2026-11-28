"""
modelo_fisico.py
================
Motor matemático del Separador Bifásico V-101. NO sabe nada de ventanas ni de
gráficas: solo recibe "órdenes del operador" (atributos) y calcula cómo
evoluciona el proceso cada DT segundos.

Contiene dos clases:
  * ControladorPI     -> un controlador PI genérico (se instancia 2 veces:
                         LIC-101 para nivel y PIC-101 para presión).
  * ModeloSeparador   -> la planta completa: balances de nivel y presión,
                         efecto térmico, PSV-101, perturbaciones y alarmas.

Uso típico desde la interfaz (cada 200 ms):
    modelo = ModeloSeparador()
    estado = modelo.paso()          # avanza DT segundos y devuelve un dict
    modelo.sp_nivel = 60.0          # el operador cambia un setpoint
"""

# --- IMPORTACIONES -----------------------------------------------------------
# math: solo para math.sqrt (raíz cuadrada de la presión en la ecuación de
#       descarga). Es de la librería estándar, no requiere instalación.
import math

# config: nuestras constantes. El alias "cfg" acorta el código:
#         cfg.DT en vez de config.DT.
import config as cfg


# =============================================================================
# FUNCIÓN AUXILIAR
# =============================================================================
def limitar(valor, minimo, maximo):
    """
    Satura (clamping) 'valor' dentro del intervalo [minimo, maximo].

    Es la herramienta base de la estabilidad numérica del proyecto:
      * evita válvulas al 130 % o al -20 %,
      * evita niveles negativos o mayores a 100 %.

    Ejemplos: limitar(130, 0, 100) -> 100 ; limitar(-5, 0, 100) -> 0
    Lógica: min(...) corta por arriba, max(...) corta por abajo.
    """
    return max(minimo, min(maximo, valor))


# =============================================================================
# CONTROLADOR PI
# =============================================================================
class ControladorPI:
    """
    Controlador Proporcional-Integral de ACCIÓN DIRECTA con:
      * saturación de la salida en [0, 100] %,
      * anti-windup (integración condicional + límite del término integral),
      * transferencia sin salto (bumpless) al pasar de MANUAL a AUTO.

    Ecuación:   u = Kp·e + Ki·I        donde  I = Σ (e·dt)   y   e = PV - SP

    Acción directa: si PV > SP (e > 0) la salida AUMENTA. Es lo correcto aquí
    porque la válvula controlada está en la SALIDA del recipiente: para bajar
    el nivel o la presión hay que abrir más.
    """

    def __init__(self, nombre, kp, ki):
        # nombre : etiqueta ISA solo para depuración (p. ej. "LIC-101").
        self.nombre = nombre
        # kp, ki : ganancias de sintonía (vienen de config.py).
        self.kp = kp
        self.ki = ki
        # integral: acumulador Σ(e·dt) [unidad·s]. Es la "memoria" del PI;
        #           es lo que elimina el error en estado estacionario.
        self.integral = 0.0
        # salida: última apertura calculada [%]. Útil para mostrarla en HMI.
        self.salida = 0.0

    def calcular(self, pv, sp, dt):
        """
        Calcula la nueva salida del controlador.

        pv : variable de proceso medida (nivel % o presión PSI).
        sp : setpoint deseado (misma unidad que pv).
        dt : paso de tiempo [s].
        Devuelve la apertura de válvula en [0, 100] %.
        """
        # 1) Error de acción directa.
        error = pv - sp

        # 2) Prueba "en seco": ¿cuánto valdría la salida si integráramos?
        integral_tentativa = self.integral + error * dt
        salida_tentativa = self.kp * error + self.ki * integral_tentativa

        # 3) ANTI-WINDUP por integración condicional.
        #    Windup = el integrador sigue creciendo mientras la válvula ya está
        #    al tope (0 o 100 %), y luego tarda muchísimo en "desenrollarse".
        #    Regla: si la salida ya está saturada y el error empuja más hacia
        #    el mismo lado, NO se integra (se congela el acumulador).
        saturada_alta = salida_tentativa > cfg.VALVULA_MAX and error > 0
        saturada_baja = salida_tentativa < cfg.VALVULA_MIN and error < 0
        if not (saturada_alta or saturada_baja):
            self.integral = integral_tentativa

        # 4) Segunda defensa: acotar el aporte integral Ki·I a ±PI_LIMITE_INTEGRAL.
        #    Es una red de seguridad contra acumulaciones absurdas; no se usa
        #    [0, 100] porque el integral debe poder compensar un término
        #    proporcional grande (ver comentario en config.py).
        #    (Se protege la división por Ki=0.)
        if self.ki > 0:
            i_lim = cfg.PI_LIMITE_INTEGRAL / self.ki
            self.integral = limitar(self.integral, -i_lim, i_lim)

        # 5) Salida final saturada (clamping) en [0, 100] %.
        self.salida = limitar(self.kp * error + self.ki * self.integral,
                              cfg.VALVULA_MIN, cfg.VALVULA_MAX)
        return self.salida

    def inicializar_desde_salida(self, salida_actual, pv, sp):
        """
        Transferencia sin salto (bumpless transfer).

        Se llama justo al pasar de MANUAL a AUTO. Despeja el integrador para
        que la primera salida automática sea IGUAL a la apertura que tenía la
        válvula en manual. Sin esto, la válvula pegaría un brinco brusco.

        De  u = Kp·e + Ki·I   se despeja   I = (u - Kp·e) / Ki.
        """
        error = pv - sp
        if self.ki > 0:
            self.integral = (salida_actual - self.kp * error) / self.ki
            # Se acota igual que en calcular() por coherencia.
            i_lim = cfg.PI_LIMITE_INTEGRAL / self.ki
            self.integral = limitar(self.integral, -i_lim, i_lim)
        self.salida = limitar(salida_actual, cfg.VALVULA_MIN, cfg.VALVULA_MAX)


# =============================================================================
# MODELO DEL SEPARADOR
# =============================================================================
class ModeloSeparador:
    """
    Planta completa del separador V-101.

    ENTRADAS (el operador/GUI las escribe directamente como atributos):
        q_in_sp, t_sp                 -> FT-101 y TT-101 (valores deseados)
        sp_nivel, sp_presion          -> setpoints de LIC-101 y PIC-101
        lcv_manual, pcv_manual        -> aperturas en modo MANUAL
        (los modos AUTO/MANUAL se cambian con set_modo_nivel / set_modo_presion
         para poder hacer la transferencia sin salto)

    SALIDAS (las lee la GUI, sobre todo con obtener_estado()):
        nivel, presion, temperatura, q_in, q_out, lcv, pcv, psv_abierta,
        alarmas, tiempo
    """

    def __init__(self):
        # Los dos controladores PI, con la sintonía de config.py.
        self.pi_nivel = ControladorPI(cfg.TAG_LIC, cfg.KP_NIVEL, cfg.KI_NIVEL)
        self.pi_presion = ControladorPI(cfg.TAG_PIC, cfg.KP_PRES, cfg.KI_PRES)
        # reiniciar() fija TODAS las variables a su valor inicial.
        # Se usa también para el botón "Reset" de la HMI.
        self.reiniciar()

    # -------------------------------------------------------------------------
    # Inicialización / Reset
    # -------------------------------------------------------------------------
    def reiniciar(self):
        """Devuelve el proceso al régimen estable inicial (botón Reset)."""
        # --- Órdenes del operador ---
        self.q_in_sp = cfg.Q_IN_INICIAL          # caudal deseado [BPD]
        self.t_sp = cfg.T_INICIAL                # temperatura deseada [°F]
        self.sp_nivel = cfg.SP_NIVEL_INICIAL     # setpoint de LIC-101 [%]
        self.sp_presion = cfg.SP_PRES_INICIAL    # setpoint de PIC-101 [PSI]
        self.modo_nivel_auto = True              # LIC-101 en AUTO
        self.modo_presion_auto = True            # PIC-101 en AUTO

        # --- Perturbaciones ---
        self.surge_restante = 0.0                # segundos de surge pendientes
        self.pcv_bloqueada = False               # PCV-101 trabada en 0 %

        # --- Estado del proceso ---
        self.tiempo = 0.0                        # tiempo simulado [s]
        self.temperatura = self.t_sp             # TT-101 [°F]
        self.q_in = self.q_in_sp                 # caudal real de entrada [BPD]
        self.nivel = cfg.SP_NIVEL_INICIAL        # LT-101 [%]

        # Factor térmico inicial: P_real = P_base · factor
        factor = self._factor_termico()
        # p_base es la "presión a temperatura de referencia" (variable de
        # estado del balance). Se inicia para que P_real = SP inicial.
        self.p_base = cfg.SP_PRES_INICIAL / factor
        self.presion = self.p_base * factor      # PT-101 [PSI]

        self.q_out = 0.0                         # caudal de crudo que sale [BPD]
        self.q_psv = 0.0                         # gas aliviado por PSV [PSI/s]
        self.psv_abierta = False                 # estado (con histéresis) de PSV-101

        # --- Aperturas iniciales = las que dan el equilibrio exacto ---
        # LCV: en equilibrio  Q_in = Q_out  ->  despejamos la apertura.
        raiz = math.sqrt(max(self.presion, 5.0) / cfg.P_REF_LIQUIDO)
        self.lcv = 100.0 * self.q_in / (cfg.Q_OUT_MAX * raiz)
        # PCV: en equilibrio  k_in·Q_in = k_out·(PCV/100)·P_base.
        self.pcv = 100.0 * cfg.K_IN * self.q_in / (cfg.K_OUT * self.p_base)
        self.lcv = limitar(self.lcv, cfg.VALVULA_MIN, cfg.VALVULA_MAX)
        self.pcv = limitar(self.pcv, cfg.VALVULA_MIN, cfg.VALVULA_MAX)

        # Valores que tomarán las válvulas si el operador pasa a MANUAL.
        self.lcv_manual = self.lcv
        self.pcv_manual = self.pcv

        # Arranque sin salto: el PI parte exactamente de la apertura de equilibrio.
        self.pi_nivel.inicializar_desde_salida(self.lcv, self.nivel, self.sp_nivel)
        self.pi_presion.inicializar_desde_salida(self.pcv, self.presion, self.sp_presion)

        # Diccionario de alarmas (todas apagadas al inicio).
        self.alarmas = self._evaluar_alarmas()

    # -------------------------------------------------------------------------
    # Cambios de modo AUTO/MANUAL (con transferencia sin salto)
    # -------------------------------------------------------------------------
    def set_modo_nivel(self, auto):
        """
        Cambia LIC-101 entre AUTO (True) y MANUAL (False).
        Al ir a AUTO se inicializa el PI desde la apertura actual (bumpless).
        Al ir a MANUAL el slider arranca en la apertura actual de la válvula.
        """
        if auto and not self.modo_nivel_auto:
            self.pi_nivel.inicializar_desde_salida(self.lcv, self.nivel, self.sp_nivel)
        if not auto and self.modo_nivel_auto:
            self.lcv_manual = self.lcv
        self.modo_nivel_auto = auto

    def set_modo_presion(self, auto):
        """Igual que set_modo_nivel pero para PIC-101 / PCV-101."""
        if auto and not self.modo_presion_auto:
            self.pi_presion.inicializar_desde_salida(self.pcv, self.presion, self.sp_presion)
        if not auto and self.modo_presion_auto:
            self.pcv_manual = self.pcv
        self.modo_presion_auto = auto

    # -------------------------------------------------------------------------
    # Perturbaciones
    # -------------------------------------------------------------------------
    def activar_surge(self):
        """Golpe de flujo (bacheo): fuerza Q_in al máximo por DURACION_SURGE_S."""
        self.surge_restante = cfg.DURACION_SURGE_S

    def set_bloqueo_pcv(self, bloqueada):
        """
        Traba (True) o libera (False) PCV-101 en 0 %.
        Al liberarla con el lazo en AUTO se hace transferencia sin salto desde
        0 %, así el PI reacciona de inmediato al error de presión acumulado.
        """
        if self.pcv_bloqueada and not bloqueada and self.modo_presion_auto:
            self.pi_presion.inicializar_desde_salida(0.0, self.presion, self.sp_presion)
        self.pcv_bloqueada = bloqueada

    # -------------------------------------------------------------------------
    # Cálculos internos (métodos "privados": nombre con guion bajo)
    # -------------------------------------------------------------------------
    def _factor_termico(self):
        """
        Ley de gases ideales a volumen constante:  P1/T1 = P2/T2  (T absoluta).
        Factor = (T_actual + 459.67) / (T_ref + 459.67), con T en °F -> °R.
        Con T = T_ref el factor vale 1; más caliente -> presión mayor.
        """
        return (self.temperatura + cfg.RANKINE) / (cfg.T_REF + cfg.RANKINE)

    def _evaluar_alarmas(self):
        """
        Devuelve un dict de booleanos con el estado de cada alarma.
        Las alarmas son ACUMULATIVAS: si el nivel < 15 %, tanto 'LL' como 'L'
        están activas (así lo muestran los anunciadores reales).
        """
        n, p = self.nivel, self.presion
        return {
            "nivel_LL": n < cfg.ALM_NIVEL_LL,
            "nivel_L": n < cfg.ALM_NIVEL_L,
            "nivel_H": n > cfg.ALM_NIVEL_H,
            "nivel_HH": n > cfg.ALM_NIVEL_HH,
            "presion_L": p < cfg.ALM_PRES_L,
            "presion_H": p > cfg.ALM_PRES_H,
            "presion_HH": p > cfg.ALM_PRES_HH,
            "psv": self.psv_abierta,
        }

    # -------------------------------------------------------------------------
    # PASO DE SIMULACIÓN (se llama cada DT segundos)
    # -------------------------------------------------------------------------
    def paso(self):
        """
        Avanza el proceso DT segundos. Orden de cálculo (importa):
          1. Reloj y entradas (temperatura con inercia, caudal con surge)
          2. Controladores -> aperturas de LCV y PCV
          3. Balance de nivel (crudo)
          4. PSV-101 (histéresis) y balance de presión (gas + efecto térmico)
          5. Alarmas
        Devuelve el estado completo (dict) para la HMI.
        """
        dt = cfg.DT
        self.tiempo += dt

        # ---- 1. ENTRADAS ----------------------------------------------------
        # Temperatura: respuesta de primer orden hacia el valor deseado.
        # T_nueva = T + (T_deseada - T)/tau · dt   (método de Euler)
        self.temperatura += (self.t_sp - self.temperatura) / cfg.TAU_TEMP * dt

        # Caudal: si hay surge activo se fuerza al máximo y se descuenta tiempo.
        if self.surge_restante > 0.0:
            self.q_in = cfg.Q_IN_MAX
            self.surge_restante = max(0.0, self.surge_restante - dt)
        else:
            self.q_in = limitar(self.q_in_sp, cfg.Q_IN_MIN, cfg.Q_IN_MAX)

        # ---- 2. CONTROL -----------------------------------------------------
        # Lazo de NIVEL: AUTO -> PI calcula; MANUAL -> slider del operador.
        if self.modo_nivel_auto:
            self.lcv = self.pi_nivel.calcular(self.nivel, self.sp_nivel, dt)
        else:
            self.lcv = limitar(self.lcv_manual, cfg.VALVULA_MIN, cfg.VALVULA_MAX)

        # Lazo de PRESIÓN: el bloqueo tiene prioridad sobre todo (falla mecánica).
        # Con la válvula trabada NO se llama al PI: no tiene sentido que
        # integre contra un actuador que no responde (otro modo de windup).
        if self.pcv_bloqueada:
            self.pcv = 0.0
        elif self.modo_presion_auto:
            self.pcv = self.pi_presion.calcular(self.presion, self.sp_presion, dt)
        else:
            self.pcv = limitar(self.pcv_manual, cfg.VALVULA_MIN, cfg.VALVULA_MAX)

        # ---- 3. BALANCE DE NIVEL (crudo) -----------------------------------
        # Q_out = Q_max · (LCV/100) · sqrt( max(P,5) / P_ref )
        #   * (LCV/100): fracción de apertura.
        #   * sqrt(P):   más presión empuja más líquido (flujo por orificio).
        #   * max(P,5):  evita raíz de ~0 si la presión colapsa.
        self.q_out = (cfg.Q_OUT_MAX * (self.lcv / 100.0)
                      * math.sqrt(max(self.presion, 5.0) / cfg.P_REF_LIQUIDO))
        # L_nuevo = L + (Q_in - Q_out)/C · dt   y luego se limita a [0, 100] %.
        self.nivel += (self.q_in - self.q_out) / cfg.C_TANQUE * dt
        self.nivel = limitar(self.nivel, cfg.NIVEL_MIN, cfg.NIVEL_MAX)

        # ---- 4. PSV-101 y BALANCE DE PRESIÓN --------------------------------
        # Histéresis: abre a >= 135 PSI y NO cierra hasta bajar a <= 121.5 PSI.
        # (Una PSV real se queda abierta hasta que la presión cae ~10 %.)
        if self.presion >= cfg.P_PSV_APERTURA:
            self.psv_abierta = True
        elif self.presion <= cfg.P_PSV_CIERRE:
            self.psv_abierta = False
        # Alivio proporcional a cuánto se pasó del reasiento [PSI/s].
        self.q_psv = (cfg.K_PSV * (self.presion - cfg.P_PSV_CIERRE)
                      if self.psv_abierta else 0.0)

        # P_base_nueva = P_base + ( k_in·Q_in  -  k_out·(PCV/100)·P_base  -  Q_psv )·dt
        #   + k_in·Q_in            : el gas que llega con el crudo
        #   - k_out·(PCV/100)·P    : gas que sale por PCV-101 (más presión, más sale)
        #   - Q_psv                : gas aliviado por la válvula de seguridad
        self.p_base += (cfg.K_IN * self.q_in
                        - cfg.K_OUT * (self.pcv / 100.0) * self.p_base
                        - self.q_psv) * dt
        self.p_base = limitar(self.p_base, 0.0, cfg.P_FISICA_TOPE)

        # Corrección térmica: P_real = P_base · (T + 459.67)/(T_ref + 459.67)
        self.presion = self.p_base * self._factor_termico()

        # ---- 5. ALARMAS -----------------------------------------------------
        self.alarmas = self._evaluar_alarmas()

        return self.obtener_estado()

    # -------------------------------------------------------------------------
    # Lectura del estado para la interfaz
    # -------------------------------------------------------------------------
    def obtener_estado(self):
        """
        Foto del proceso en este instante. La GUI usa SOLO este dict para
        dibujar; así interfaz y modelo quedan totalmente desacoplados.
        Las lecturas de transmisor (nivel, presión) se limitan a su rango
        calibrado, como haría un instrumento real al saturarse.
        """
        return {
            "tiempo": self.tiempo,
            "FT": self.q_in,                                           # FT-101 [BPD]
            "TT": self.temperatura,                                    # TT-101 [°F]
            "LT": limitar(self.nivel, cfg.NIVEL_MIN, cfg.NIVEL_MAX),   # LT-101 [%]
            "PT": limitar(self.presion, cfg.P_MIN, cfg.P_MAX),         # PT-101 [PSI]
            "LCV": self.lcv,                                           # apertura LCV-101 [%]
            "PCV": self.pcv,                                           # apertura PCV-101 [%]
            "Q_OUT": self.q_out,                                       # caudal de crudo [BPD]
            "SP_NIVEL": self.sp_nivel,
            "SP_PRES": self.sp_presion,
            "AUTO_NIVEL": self.modo_nivel_auto,
            "AUTO_PRES": self.modo_presion_auto,
            "PSV_ABIERTA": self.psv_abierta,
            "PCV_BLOQUEADA": self.pcv_bloqueada,
            "SURGE_ACTIVO": self.surge_restante > 0.0,
            "ALARMAS": dict(self.alarmas),   # copia: la GUI no altera el modelo
        }
