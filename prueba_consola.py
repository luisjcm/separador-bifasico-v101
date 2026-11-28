"""
prueba_consola.py
=================
Banco de pruebas SIN interfaz gráfica. Ejecuta el modelo por consola y verifica
que se comporta como un separador real:

    python3 prueba_consola.py

Escenarios:
  1. Régimen nominal estable.
  2. Cambio de caudal de entrada (FT-101) y recuperación de los PI.
  3. Cambio de setpoint de nivel.
  4. Golpe de flujo (surge).
  5. Bloqueo de PCV-101 -> disparo de PSV-101 -> liberación y recuperación.
  6. Cambio de temperatura (TT-101).
  7. Modo MANUAL y regreso a AUTO sin salto (bumpless).
  8. Prueba de estrés aleatoria: ninguna variable debe salirse de rango.

Un "OK" significa que la condición se cumplió; "FALLO" indica qué revisar.
"""

# random: para generar entradas aleatorias en la prueba de estrés.
import random
# math: para detectar valores no numéricos (NaN / infinito) con math.isfinite.
import math

import config as cfg
from modelo_fisico import ModeloSeparador

# Contador de fallos para devolver un resumen al final.
fallos = 0


def verificar(descripcion, condicion):
    """Imprime OK/FALLO para una condición y cuenta los fallos."""
    global fallos
    if condicion:
        print(f"   [OK]    {descripcion}")
    else:
        print(f"   [FALLO] {descripcion}")
        fallos += 1


def correr(modelo, segundos, cada=None):
    """
    Avanza 'segundos' de tiempo simulado llamando a modelo.paso() repetidamente.
    Si se indica 'cada', imprime una línea de estado cada ese número de segundos.
    Devuelve el máximo y mínimo de nivel/presión alcanzados (para medir picos).
    """
    pasos = int(round(segundos / cfg.DT))        # nº de pasos = tiempo / dt
    lmax = pmax = -1e9
    lmin = pmin = 1e9
    cada_pasos = int(round(cada / cfg.DT)) if cada else None
    for i in range(1, pasos + 1):
        e = modelo.paso()
        lmax, lmin = max(lmax, e["LT"]), min(lmin, e["LT"])
        pmax, pmin = max(pmax, e["PT"]), min(pmin, e["PT"])
        if cada_pasos and i % cada_pasos == 0:
            print(f"   t={e['tiempo']:6.1f}s  Qin={e['FT']:6.0f}  "
                  f"LT={e['LT']:5.1f}%  LCV={e['LCV']:5.1f}%  "
                  f"PT={e['PT']:6.1f}psi  PCV={e['PCV']:5.1f}%  "
                  f"T={e['TT']:5.1f}F  PSV={'ABIERTA' if e['PSV_ABIERTA'] else 'cerrada'}")
    return lmax, lmin, pmax, pmin


def cerca(valor, objetivo, tolerancia):
    """True si |valor - objetivo| <= tolerancia."""
    return abs(valor - objetivo) <= tolerancia


# -----------------------------------------------------------------------------
print("\n=== 1. RÉGIMEN NOMINAL (120 s) ===")
m = ModeloSeparador()
correr(m, 120, cada=20)
verificar("Nivel permanece en SP = 50 % (±0.5)", cerca(m.nivel, 50.0, 0.5))
verificar("Presión permanece en SP = 80 PSI (±0.5)", cerca(m.presion, 80.0, 0.5))
verificar("Sin alarmas activas", not any(m.alarmas.values()))

# -----------------------------------------------------------------------------
print("\n=== 2. CAMBIO DE CAUDAL FT-101: 1000 -> 1800 BPD (240 s) ===")
m.q_in_sp = 1800.0
lmax, lmin, pmax, pmin = correr(m, 240, cada=30)
verificar("Nivel vuelve a SP (±1 %)", cerca(m.nivel, 50.0, 1.0))
verificar("Presión vuelve a SP (±1 PSI)", cerca(m.presion, 80.0, 1.0))
verificar("LCV-101 ≈ 90 % (balance Q_in = Q_out)", cerca(m.lcv, 90.0, 3.0))
verificar("PSV-101 nunca disparó", pmax < cfg.P_PSV_APERTURA)

# -----------------------------------------------------------------------------
print("\n=== 3. CAMBIO DE SETPOINT DE NIVEL: 50 -> 65 % (180 s) ===")
m.sp_nivel = 65.0
correr(m, 180, cada=30)
verificar("Nivel alcanza el nuevo SP = 65 % (±1)", cerca(m.nivel, 65.0, 1.0))

# -----------------------------------------------------------------------------
print("\n=== 4. GOLPE DE FLUJO / SURGE (Qin al máximo 15 s, luego 120 s) ===")
m = ModeloSeparador()
correr(m, 30)
m.activar_surge()
lmax, lmin, pmax, pmin = correr(m, 150, cada=15)
print(f"   Picos durante la prueba: nivel máx = {lmax:.1f} %, presión máx = {pmax:.1f} PSI")
verificar("El PI contiene el nivel (pico < 85 % = sin HH)", lmax < cfg.ALM_NIVEL_HH)
verificar("Nivel regresa a SP (±1 %)", cerca(m.nivel, 50.0, 1.0))
verificar("Presión regresa a SP (±1 PSI)", cerca(m.presion, 80.0, 1.0))

# -----------------------------------------------------------------------------
print("\n=== 5. BLOQUEO DE PCV-101 -> PSV-101 (60 s bloqueada + 150 s liberada) ===")
m = ModeloSeparador()
correr(m, 20)
m.set_bloqueo_pcv(True)
lmax, lmin, pmax, pmin = correr(m, 60, cada=10)
verificar("PSV-101 se abrió", m.psv_abierta or pmax >= cfg.P_PSV_APERTURA)
verificar("PSV limita la presión (máx < 145 PSI)", pmax < 145.0)
verificar("La presión llegó a la zona HH (> 130 PSI) antes de que PSV actuara", pmax > cfg.ALM_PRES_HH)
verificar("Alarma presión H (> 110 PSI) sigue activa con PSV abierta", m.alarmas["presion_H"])
print("   -- Se libera la válvula --")
m.set_bloqueo_pcv(False)
lmax, lmin, pmax, pmin = correr(m, 150, cada=15)
verificar("PSV-101 volvió a cerrar", not m.psv_abierta)
verificar("Presión se recupera al SP (±1 PSI)", cerca(m.presion, 80.0, 1.0))

# -----------------------------------------------------------------------------
print("\n=== 6. CAMBIO DE TEMPERATURA TT-101: 120 -> 200 °F (150 s) ===")
m = ModeloSeparador()
correr(m, 20)
m.t_sp = 200.0
lmax, lmin, pmax, pmin = correr(m, 150, cada=25)
verificar("Temperatura alcanzó ~200 °F (±2)", cerca(m.temperatura, 200.0, 2.0))
verificar("PIC-101 mantiene la presión en SP (±1.5 PSI)", cerca(m.presion, 80.0, 1.5))
print(f"   Pico de presión por el calentamiento: {pmax:.1f} PSI")

# -----------------------------------------------------------------------------
print("\n=== 7. MANUAL y retorno a AUTO sin salto (bumpless) ===")
m = ModeloSeparador()
correr(m, 20)
m.set_modo_presion(False)         # PIC-101 a MANUAL
m.pcv_manual = 60.0               # el operador abre PCV-101 al 60 %
correr(m, 30, cada=10)
verificar("En MANUAL, PCV-101 = 60 % exacto", cerca(m.pcv, 60.0, 0.01))
verificar("Presión cae por debajo de 80 (válvula muy abierta)", m.presion < 80.0)
pcv_antes = m.pcv
m.set_modo_presion(True)          # de vuelta a AUTO
m.paso()
verificar(f"Sin salto al pasar a AUTO (|Δ PCV| < 5 %): {pcv_antes:.1f} -> {m.pcv:.1f}",
          abs(m.pcv - pcv_antes) < 5.0)
correr(m, 150)
verificar("PIC-101 recupera el SP (±1 PSI)", cerca(m.presion, 80.0, 1.0))

# -----------------------------------------------------------------------------
print("\n=== 8. ESTRÉS ALEATORIO (6000 pasos = 20 min simulados) ===")
random.seed(42)                   # semilla fija: resultado reproducible
m = ModeloSeparador()
rango_ok = True
for i in range(6000):
    if i % 50 == 0:               # cada 10 s el "operador" mueve todo al azar
        m.q_in_sp = random.uniform(cfg.Q_IN_MIN, cfg.Q_IN_MAX)
        m.t_sp = random.uniform(cfg.T_MIN, cfg.T_MAX)
        m.sp_nivel = random.uniform(10, 90)
        m.sp_presion = random.uniform(40, 120)
        m.lcv_manual = random.uniform(0, 100)
        m.pcv_manual = random.uniform(0, 100)
        m.set_modo_nivel(random.random() < 0.6)
        m.set_modo_presion(random.random() < 0.6)
        m.set_bloqueo_pcv(random.random() < 0.15)
        if random.random() < 0.2:
            m.activar_surge()
    e = m.paso()
    # Todas las variables deben ser números finitos y estar dentro de rango.
    valores = [e["LT"], e["PT"], e["LCV"], e["PCV"], e["TT"], e["Q_OUT"]]
    if not all(math.isfinite(v) for v in valores):
        rango_ok = False
    if not (0 <= e["LT"] <= 100 and 0 <= e["PT"] <= 150
            and 0 <= e["LCV"] <= 100 and 0 <= e["PCV"] <= 100):
        rango_ok = False
verificar("Ninguna variable salió de rango ni dio NaN/inf", rango_ok)

# -----------------------------------------------------------------------------
print("\n" + "=" * 60)
print("RESULTADO FINAL:", "TODAS LAS PRUEBAS OK" if fallos == 0 else f"{fallos} FALLO(S)")
print("=" * 60)
