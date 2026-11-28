"""
pruebas_controladas.py
======================
Pruebas CONTROLADAS del separador V-101, pensadas para explicarlas en la defensa.

Qué es una prueba controlada
----------------------------
Se cambia UNA sola cosa a la vez, desde el mismo punto de partida (régimen
nominal), y se compara lo que PREDICE la teoría (un cálculo a mano) contra lo que
MIDE la simulación. Si coinciden, el modelo es coherente y se puede defender.

Cada prueba tiene:
    1. Objetivo        qué se quiere demostrar
    2. Acción          qué se cambia y en qué segundo
    3. Esperado        cálculo a mano (con la fórmula)
    4. Medido          lo que da la simulación
    5. Gráfica         se guarda en docs/pruebas/ (para las láminas)

Uso:
    python3 pruebas_controladas.py

Salidas:
    - Tabla de resultados en consola
    - docs/pruebas/*.png        (una gráfica por prueba)
    - docs/pruebas/resultados.md (tabla lista para pegar en el README o láminas)
"""

# --- IMPORTACIONES -----------------------------------------------------------
# os      : crear la carpeta de salida y construir rutas sin depender del SO.
# math    : raíces cuadradas para las predicciones a mano.
import os
import math

# numpy   : arreglos para calcular máximos, tiempos de asentamiento, etc.
import numpy as np

# matplotlib.use("Agg") DEBE ir antes de importar pyplot: "Agg" dibuja a archivo
# sin abrir ventana. Así el script corre aunque no haya pantalla y no choca con
# Tkinter.
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import config as cfg
from modelo_fisico import ModeloSeparador

# Carpeta de salida, junto a este archivo: <proyecto>/docs/pruebas
CARPETA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "pruebas")

T_EVENTO = 10.0   # segundo en que se aplica la perturbación en casi todas las pruebas


# =============================================================================
# 1. HERRAMIENTAS DE SIMULACIÓN Y MEDICIÓN
# =============================================================================
def correr(m, duracion, eventos=()):
    """
    Corre el modelo 'duracion' segundos aplicando 'eventos' a su tiempo.

    eventos : lista de (segundo, función). La función recibe el modelo y cambia
              lo que corresponda (p. ej. lambda m: setattr(m, "q_in_sp", 1500)).
    Devuelve un dict de arreglos NumPy con la historia de la prueba.
    """
    pendientes = sorted(eventos, key=lambda ev: ev[0])
    claves = ("t", "LT", "PT", "LCV", "PCV", "FT", "TT", "SPN", "SPP", "PSV")
    h = {k: [] for k in claves}
    for _ in range(int(round(duracion / cfg.DT))):
        # Dispara los eventos cuyo momento ya llegó (antes de calcular el paso).
        while pendientes and m.tiempo >= pendientes[0][0] - 1e-9:
            pendientes.pop(0)[1](m)
        e = m.paso()
        h["t"].append(e["tiempo"]);   h["LT"].append(e["LT"])
        h["PT"].append(e["PT"]);      h["LCV"].append(e["LCV"])
        h["PCV"].append(e["PCV"]);    h["FT"].append(e["FT"])
        h["TT"].append(e["TT"]);      h["SPN"].append(e["SP_NIVEL"])
        h["SPP"].append(e["SP_PRES"]); h["PSV"].append(e["PSV_ABIERTA"])
    return {k: np.array(v) for k, v in h.items()}


def asentamiento(h, clave, objetivo, tol, t0):
    """
    Tiempo de asentamiento: segundos desde t0 hasta que la variable entra a
    objetivo ± tol y YA NO SALE. Devuelve None si nunca se asienta.
    """
    t, y = h["t"], h[clave]
    fuera = np.where((t >= t0) & (np.abs(y - objetivo) > tol))[0]
    if len(fuera) == 0:
        return 0.0
    if fuera[-1] >= len(t) - 1:
        return None
    return float(t[fuera[-1]] - t0)


def final(h, clave):
    """Valor al final de la prueba (promedio de los últimos 5 s, quita ruido numérico)."""
    n = int(5 / cfg.DT)
    return float(np.mean(h[clave][-n:]))


def equilibrio(qin, temp, p):
    """
    PREDICCIÓN A MANO: aperturas de LCV y PCV que equilibran el proceso.
      Nivel estable   : Qin = Qout            -> LCV = 100·Qin / (Qmax·√(P/Pref))
      Presión estable : k_in·Qin = k_out·(PCV/100)·P_base
                        con P_base = P / factor_térmico
    """
    factor = (temp + cfg.RANKINE) / (cfg.T_REF + cfg.RANKINE)
    lcv = 100.0 * qin / (cfg.Q_OUT_MAX * math.sqrt(p / cfg.P_REF_LIQUIDO))
    pcv = 100.0 * cfg.K_IN * qin / (cfg.K_OUT * (p / factor))
    return lcv, pcv


def fila(descripcion, esperado, medido, ok):
    """Una línea de resultado: (qué se mide, valor esperado, valor medido, aprobó)."""
    return (descripcion, esperado, medido, bool(ok))


def cerca(a, b, tol):
    """True si |a - b| <= tol."""
    return abs(a - b) <= tol


def txt_t(valor):
    """Formatea un tiempo (o 'no asienta' si es None)."""
    return "no asienta" if valor is None else f"{valor:.1f} s"


# =============================================================================
# 2. GRÁFICA ESTÁNDAR (fondo blanco: se imprime y se ve bien en láminas)
# =============================================================================
def graficar(nombre, titulo, h, marcas):
    """
    Tres paneles con eje de tiempo común: Nivel, Presión y Válvulas.
    'marcas' : lista de (segundo, texto) que se dibujan como líneas verticales.
    """
    fig, ax = plt.subplots(3, 1, figsize=(10, 8), sharex=True)
    t = h["t"]

    ax[0].plot(t, h["LT"], color="#1f77b4", lw=2, label="LT-101 (nivel)")
    ax[0].plot(t, h["SPN"], "k--", lw=1.2, label="SP LIC-101")
    ax[0].axhline(cfg.ALM_NIVEL_HH, color="r", ls=":", lw=1)
    ax[0].axhline(cfg.ALM_NIVEL_H, color="orange", ls=":", lw=1)
    ax[0].set_ylabel("Nivel [%]"); ax[0].set_ylim(0, 100)

    ax[1].plot(t, h["PT"], color="#d62728", lw=2, label="PT-101 (presión)")
    ax[1].plot(t, h["SPP"], "k--", lw=1.2, label="SP PIC-101")
    ax[1].axhline(cfg.P_PSV_APERTURA, color="r", ls=":", lw=1)
    ax[1].axhline(cfg.ALM_PRES_HH, color="orange", ls=":", lw=1)
    ax[1].set_ylabel("Presión [PSI]"); ax[1].set_ylim(0, 150)

    ax[2].plot(t, h["LCV"], color="#2ca02c", lw=2, label="LCV-101")
    ax[2].plot(t, h["PCV"], color="#9467bd", lw=2, label="PCV-101")
    ax[2].set_ylabel("Apertura [%]"); ax[2].set_ylim(-3, 103)
    ax[2].set_xlabel("Tiempo [s]")

    for a in ax:
        a.grid(alpha=0.3)
        a.legend(loc="upper right", fontsize=8)
        for seg, _ in marcas:
            a.axvline(seg, color="gray", ls="--", lw=0.9)
    # Los textos de las marcas se escriben solo en el panel superior.
    for seg, txt in marcas:
        ax[0].text(seg + 0.8, 4, txt, fontsize=8, color="dimgray", rotation=90,
                   va="bottom")
    fig.suptitle(titulo, fontweight="bold")
    fig.tight_layout()
    fig.savefig(os.path.join(CARPETA, nombre + ".png"), dpi=130)
    plt.close(fig)


# =============================================================================
# 3. LAS PRUEBAS
# =============================================================================
def prueba_1_nominal():
    """P1 — Régimen nominal: ¿el punto de partida es de verdad un equilibrio?"""
    m = ModeloSeparador()
    h = correr(m, 60)
    lcv_e, pcv_e = equilibrio(1000, 120, 80)
    graficar("P1_nominal", "P1 · Régimen nominal (sin perturbaciones)", h, [])
    return {
        "id": "P1", "titulo": "Régimen nominal",
        "objetivo": "Demostrar que el punto de partida es un equilibrio real y el modelo no deriva.",
        "accion": "Ninguna. 60 s con Qin = 1000 BPD, T = 120 °F, SP = 50 % y 80 PSI.",
        "filas": [
            fila("Nivel LT-101", "50.0 %", f"{final(h,'LT'):.2f} %", cerca(final(h, 'LT'), 50, 0.2)),
            fila("Presión PT-101", "80.0 PSI", f"{final(h,'PT'):.2f} PSI", cerca(final(h, 'PT'), 80, 0.2)),
            fila("Apertura LCV-101", f"{lcv_e:.1f} %", f"{final(h,'LCV'):.1f} %", cerca(final(h, 'LCV'), lcv_e, 0.5)),
            fila("Apertura PCV-101", f"{pcv_e:.1f} %", f"{final(h,'PCV'):.1f} %", cerca(final(h, 'PCV'), pcv_e, 0.5)),
        ]}


def prueba_2_escalon_caudal():
    """P2 — Escalón de caudal FT-101: 1000 -> 1500 BPD."""
    m = ModeloSeparador()
    h = correr(m, 150, [(T_EVENTO, lambda mm: setattr(mm, "q_in_sp", 1500.0))])
    lcv_e, pcv_e = equilibrio(1500, 120, 80)
    desv = float(np.max(np.abs(h["LT"] - 50)))
    ta = asentamiento(h, "LT", 50, 1.0, T_EVENTO)
    graficar("P2_escalon_caudal", "P2 · Escalón de caudal FT-101: 1000 → 1500 BPD", h,
             [(T_EVENTO, "FT 1000→1500")])
    return {
        "id": "P2", "titulo": "Escalón de caudal",
        "objetivo": "Mostrar que los PI absorben un aumento de producción y encuentran un nuevo equilibrio.",
        "accion": f"A t = {T_EVENTO:.0f} s, FT-101 pasa de 1000 a 1500 BPD.",
        "filas": [
            fila("LCV-101 final (Qin = Qout)", f"{lcv_e:.1f} %", f"{final(h,'LCV'):.1f} %", cerca(final(h, 'LCV'), lcv_e, 1.0)),
            fila("PCV-101 final", f"{pcv_e:.1f} %", f"{final(h,'PCV'):.1f} %", cerca(final(h, 'PCV'), pcv_e, 1.5)),
            fila("Nivel final (sin error permanente)", "50.0 %", f"{final(h,'LT'):.2f} %", cerca(final(h, 'LT'), 50, 0.5)),
            fila("Presión final", "80.0 PSI", f"{final(h,'PT'):.2f} PSI", cerca(final(h, 'PT'), 80, 0.5)),
            fila("Desviación máx. del nivel", "< 10 % (sin alarma)", f"{desv:.1f} %", desv < 10),
            fila("Tiempo de asentamiento del nivel (±1 %)", "< 100 s", txt_t(ta), ta is not None and ta < 100),
        ]}


def prueba_3_setpoint_nivel():
    """P3 — Cambio de consigna de nivel: 50 -> 70 %."""
    m = ModeloSeparador()
    h = correr(m, 150, [(T_EVENTO, lambda mm: setattr(mm, "sp_nivel", 70.0))])
    sobre = float(np.max(h["LT"]) - 70)
    ta = asentamiento(h, "LT", 70, 1.0, T_EVENTO)
    graficar("P3_setpoint_nivel", "P3 · Cambio de setpoint de nivel: 50 → 70 %", h,
             [(T_EVENTO, "SP 50→70 %")])
    return {
        "id": "P3", "titulo": "Cambio de setpoint de nivel",
        "objetivo": "Medir la calidad del control: sobrepaso (overshoot) y tiempo de asentamiento.",
        "accion": f"A t = {T_EVENTO:.0f} s, el setpoint de LIC-101 pasa de 50 % a 70 %.",
        "filas": [
            fila("Nivel final = nuevo setpoint", "70.0 %", f"{final(h,'LT'):.2f} %", cerca(final(h, 'LT'), 70, 0.5)),
            fila("Sobrepaso (overshoot)", "< 5 %", f"{max(sobre, 0):.2f} %", sobre < 5),
            fila("Tiempo de asentamiento (±1 %)", "< 100 s", txt_t(ta), ta is not None and ta < 100),
            fila("PCV-101 no se altera", "≈ 38.8 %", f"{final(h,'PCV'):.1f} %", cerca(final(h, 'PCV'), 38.8, 1.0)),
        ]}


def prueba_4_surge():
    """P4 — Golpe de flujo (bacheo): Qin = 2000 BPD durante 15 s."""
    m = ModeloSeparador()
    h = correr(m, 150, [(T_EVENTO, lambda mm: mm.activar_surge())])
    ta = asentamiento(h, "LT", 50, 1.0, T_EVENTO + cfg.DURACION_SURGE_S)
    graficar("P4_surge", "P4 · Golpe de flujo (Surge) de 15 s", h, [(T_EVENTO, "Surge")])
    return {
        "id": "P4", "titulo": "Golpe de flujo (surge)",
        "objetivo": "Comprobar que el control contiene un bacheo sin llegar a alarmas críticas.",
        "accion": f"A t = {T_EVENTO:.0f} s, FT-101 sube a 2000 BPD durante {cfg.DURACION_SURGE_S:.0f} s.",
        "filas": [
            fila("Nivel máximo", f"< {cfg.ALM_NIVEL_HH:.0f} % (sin HH)", f"{np.max(h['LT']):.1f} %", np.max(h["LT"]) < cfg.ALM_NIVEL_HH),
            fila("Presión máxima", f"< {cfg.ALM_PRES_H:.0f} PSI (sin H)", f"{np.max(h['PT']):.1f} PSI", np.max(h["PT"]) < cfg.ALM_PRES_H),
            fila("PSV-101 no dispara", "No", "Sí" if h["PSV"].any() else "No", not h["PSV"].any()),
            fila("Regreso del nivel a 50 % (±1 %)", "< 100 s tras el surge", txt_t(ta), ta is not None and ta < 100),
        ]}


def prueba_5_bloqueo_pcv():
    """P5 — Falla de PCV-101 cerrada -> PSV-101 -> liberación."""
    m = ModeloSeparador()
    t_lib = 70.0
    h = correr(m, 230, [(T_EVENTO, lambda mm: mm.set_bloqueo_pcv(True)),
                        (t_lib, lambda mm: mm.set_bloqueo_pcv(False))])
    # Predicciones a mano:
    f_t = (120 + cfg.RANKINE) / (cfg.T_REF + cfg.RANKINE)
    t_psv_esp = (cfg.P_PSV_APERTURA - 80) / (cfg.K_IN * 1000 * f_t)
    p_ss_esp = cfg.P_PSV_CIERRE + cfg.K_IN * 1000 / cfg.K_PSV
    # Mediciones:
    i_psv = int(np.argmax(h["PSV"]))
    t_psv = float(h["t"][i_psv] - T_EVENTO)
    # Presión estable con la PSV abierta (antes de liberar).
    mask = (h["t"] > t_lib - 10) & (h["t"] < t_lib)
    p_ss = float(np.mean(h["PT"][mask]))
    # Cierre de la PSV tras liberar.
    despues = np.where((h["t"] > t_lib) & (~h["PSV"]))[0]
    t_cierre = float(h["t"][despues[0]] - t_lib) if len(despues) else None
    ta = asentamiento(h, "PT", 80, 1.0, t_lib)
    graficar("P5_bloqueo_pcv", "P5 · PCV-101 bloqueada → PSV-101 → liberación", h,
             [(T_EVENTO, "PCV bloqueada"), (t_lib, "PCV liberada")])
    return {
        "id": "P5", "titulo": "Bloqueo de PCV-101 y disparo de PSV-101",
        "objetivo": "Demostrar la protección independiente: la PSV limita la presión cuando el control falla.",
        "accion": f"A t = {T_EVENTO:.0f} s se traba PCV-101 en 0 %; a t = {t_lib:.0f} s se libera.",
        "filas": [
            fila("Tiempo hasta abrir la PSV  = (135−80)/(k_in·Qin·f_T)", f"≈ {t_psv_esp:.1f} s", f"{t_psv:.1f} s", cerca(t_psv, t_psv_esp, 2.0)),
            fila("Presión estable con PSV  = P_cierre + k_in·Qin/K_PSV", f"{p_ss_esp:.1f} PSI", f"{p_ss:.1f} PSI", cerca(p_ss, p_ss_esp, 0.7)),
            fila("Presión máxima < disparo + margen", "< 145 PSI", f"{np.max(h['PT']):.1f} PSI", np.max(h["PT"]) < 145),
            fila("PSV vuelve a cerrar tras liberar la PCV", "Sí", txt_t(t_cierre), t_cierre is not None),
            fila("Presión regresa a 80 PSI (±1)", "< 100 s tras liberar", txt_t(ta), ta is not None and ta < 100),
        ]}


def prueba_6_temperatura():
    """P6 — Escalón de temperatura TT-101: 120 -> 200 °F."""
    m = ModeloSeparador()
    h = correr(m, 120, [(T_EVENTO, lambda mm: setattr(mm, "t_sp", 200.0))])
    _, pcv_e = equilibrio(1000, 200, 80)
    graficar("P6_temperatura", "P6 · Escalón de temperatura TT-101: 120 → 200 °F", h,
             [(T_EVENTO, "TT 120→200 °F")])
    return {
        "id": "P6", "titulo": "Efecto de la temperatura",
        "objetivo": "Mostrar la ley de gases (P ∝ T absoluta): al calentar, el PI debe abrir más la PCV.",
        "accion": f"A t = {T_EVENTO:.0f} s, TT-101 pasa de 120 a 200 °F (con inercia τ = {cfg.TAU_TEMP:.0f} s).",
        "filas": [
            fila("Temperatura final", "200 °F", f"{final(h,'TT'):.1f} °F", cerca(final(h, 'TT'), 200, 1.0)),
            fila("PCV-101 final (más abierta que 38.8 %)", f"{pcv_e:.1f} %", f"{final(h,'PCV'):.1f} %", cerca(final(h, 'PCV'), pcv_e, 1.0)),
            fila("Presión final (el PI la mantiene)", "80.0 PSI", f"{final(h,'PT'):.2f} PSI", cerca(final(h, 'PT'), 80, 0.5)),
            fila("Pico de presión durante el calentamiento", "< 90 PSI", f"{np.max(h['PT']):.1f} PSI", np.max(h["PT"]) < 90),
        ]}


def prueba_7_lazo_abierto():
    """P7 — Mismo escalón que P2 pero SIN control (LIC-101 en MANUAL)."""
    m = ModeloSeparador()
    m.set_modo_nivel(False)             # LIC-101 a MANUAL (la LCV queda en 50 %)

    def escalon(mm):
        mm.q_in_sp = 1300.0
    h = correr(m, 120, [(T_EVENTO, escalon)])
    # Predicción: el nivel sube a (Qin − Qout)/C = (1300 − 1000)/500 = 0.6 %/s.
    vel = (1300 - 1000) / cfg.C_TANQUE
    t_hh_esp = (cfg.ALM_NIVEL_HH - 50) / vel
    t_100_esp = (100 - 50) / vel
    # Velocidad medida: pendiente del nivel entre 10 s y 30 s después del escalón.
    vel_med = (h["LT"][int((T_EVENTO + 30) / cfg.DT)]
               - h["LT"][int((T_EVENTO + 10) / cfg.DT)]) / 20.0
    i_hh = np.where(h["LT"] > cfg.ALM_NIVEL_HH)[0]
    t_hh = float(h["t"][i_hh[0]] - T_EVENTO) if len(i_hh) else None
    i_100 = np.where(h["LT"] >= 99.99)[0]
    t_100 = float(h["t"][i_100[0]] - T_EVENTO) if len(i_100) else None
    graficar("P7_lazo_abierto", "P7 · SIN control de nivel (MANUAL): el nivel se desborda", h,
             [(T_EVENTO, "FT 1000→1300")])
    return {
        "id": "P7", "titulo": "Lazo abierto (sin control)",
        "objetivo": "Probar que el nivel es un integrador: sin control, un pequeño desbalance lo desborda.",
        "accion": f"LIC-101 en MANUAL (LCV fija en 50 %). A t = {T_EVENTO:.0f} s, FT-101 sube a 1300 BPD.",
        "filas": [
            fila("Velocidad de subida = (Qin−Qout)/C", f"{vel:.2f} %/s", f"{vel_med:.2f} %/s", cerca(vel_med, vel, 0.05)),
            fila("Tiempo hasta alarma HH (85 %)", f"≈ {t_hh_esp:.0f} s", txt_t(t_hh), t_hh is not None and cerca(t_hh, t_hh_esp, 5)),
            fila("Tiempo hasta recipiente lleno (100 %)", f"≈ {t_100_esp:.0f} s", txt_t(t_100), t_100 is not None and cerca(t_100, t_100_esp, 5)),
        ]}


def prueba_8_sin_integral():
    """P8 — Controlador solo proporcional (Ki = 0): error permanente."""
    m = ModeloSeparador()
    m.pi_nivel.ki = 0.0                 # se anula la acción integral
    m.pi_nivel.integral = 0.0
    h = correr(m, 120)
    # Predicción: Kp·e = 50 % de apertura necesaria  ->  e = 50 / Kp.
    lcv_nec = 50.0
    e_esp = lcv_nec / cfg.KP_NIVEL
    graficar("P8_sin_integral", "P8 · Solo proporcional (Ki = 0): error permanente", h, [])
    return {
        "id": "P8", "titulo": "Sin acción integral (solo P)",
        "objetivo": "Justificar el término integral: el control P puro deja un error permanente.",
        "accion": "LIC-101 con Ki = 0 desde t = 0 (la presión sigue con PI normal).",
        "filas": [
            fila("Error permanente = LCV_necesaria / Kp = 50/4", f"{e_esp:.1f} %", f"{final(h,'LT') - 50:.2f} %", cerca(final(h, 'LT') - 50, e_esp, 0.5)),
            fila("Nivel final (SP = 50 %)", f"{50 + e_esp:.1f} %", f"{final(h,'LT'):.2f} %", cerca(final(h, 'LT'), 50 + e_esp, 0.5)),
            fila("LCV-101 final", "50.0 %", f"{final(h,'LCV'):.1f} %", cerca(final(h, 'LCV'), 50, 1.0)),
        ]}


# =============================================================================
# 4. EJECUCIÓN E INFORME
# =============================================================================
def main():
    os.makedirs(CARPETA, exist_ok=True)
    pruebas = [prueba_1_nominal, prueba_2_escalon_caudal, prueba_3_setpoint_nivel,
               prueba_4_surge, prueba_5_bloqueo_pcv, prueba_6_temperatura,
               prueba_7_lazo_abierto, prueba_8_sin_integral]
    md = ["# Resultados de las pruebas controladas\n",
          "Generado por `pruebas_controladas.py`. *Esperado* = cálculo a mano; "
          "*Medido* = simulación.\n"]
    fallos = 0
    for fn in pruebas:
        r = fn()
        print(f"\n=== {r['id']} · {r['titulo']} ===")
        print(f"   Acción: {r['accion']}")
        md.append(f"\n## {r['id']} · {r['titulo']}\n")
        md.append(f"**Objetivo:** {r['objetivo']}  \n**Acción:** {r['accion']}\n")
        md.append("| Qué se mide | Esperado | Medido | Resultado |\n|---|---|---|---|")
        for desc, esp, med, ok in r["filas"]:
            print(f"   [{'OK' if ok else 'FALLO'}] {desc}: esperado {esp} | medido {med}")
            md.append(f"| {desc} | {esp} | {med} | {'✅' if ok else '❌'} |")
            fallos += (not ok)
        # Enlace a la gráfica de esta prueba (el archivo empieza con su id: P1_..., P2_...).
        for archivo in sorted(os.listdir(CARPETA)):
            if archivo.startswith(r["id"] + "_") and archivo.endswith(".png"):
                md.append(f"\n![{r['titulo']}]({archivo})")
    with open(os.path.join(CARPETA, "resultados.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    print("\n" + "=" * 60)
    print("RESULTADO:", "TODAS LAS PRUEBAS CONTROLADAS OK" if fallos == 0 else f"{fallos} FALLO(S)")
    print(f"Gráficas y tabla guardadas en: {CARPETA}")
    print("=" * 60)


if __name__ == "__main__":
    main()