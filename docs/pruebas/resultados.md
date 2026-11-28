# Resultados de las pruebas controladas

Generado por `pruebas_controladas.py`. *Esperado* = cálculo a mano; *Medido* = simulación.


## P1 · Régimen nominal

**Objetivo:** Demostrar que el punto de partida es un equilibrio real y el modelo no deriva.  
**Acción:** Ninguna. 60 s con Qin = 1000 BPD, T = 120 °F, SP = 50 % y 80 PSI.

| Qué se mide | Esperado | Medido | Resultado |
|---|---|---|---|
| Nivel LT-101 | 50.0 % | 50.00 % | ✅ |
| Presión PT-101 | 80.0 PSI | 80.00 PSI | ✅ |
| Apertura LCV-101 | 50.0 % | 50.0 % | ✅ |
| Apertura PCV-101 | 38.8 % | 38.8 % | ✅ |

![Régimen nominal](P1_nominal.png)

## P2 · Escalón de caudal

**Objetivo:** Mostrar que los PI absorben un aumento de producción y encuentran un nuevo equilibrio.  
**Acción:** A t = 10 s, FT-101 pasa de 1000 a 1500 BPD.

| Qué se mide | Esperado | Medido | Resultado |
|---|---|---|---|
| LCV-101 final (Qin = Qout) | 75.0 % | 75.0 % | ✅ |
| PCV-101 final | 58.3 % | 58.3 % | ✅ |
| Nivel final (sin error permanente) | 50.0 % | 50.00 % | ✅ |
| Presión final | 80.0 PSI | 80.00 PSI | ✅ |
| Desviación máx. del nivel | < 10 % (sin alarma) | 4.2 % | ✅ |
| Tiempo de asentamiento del nivel (±1 %) | < 100 s | 41.4 s | ✅ |

![Escalón de caudal](P2_escalon_caudal.png)

## P3 · Cambio de setpoint de nivel

**Objetivo:** Medir la calidad del control: sobrepaso (overshoot) y tiempo de asentamiento.  
**Acción:** A t = 10 s, el setpoint de LIC-101 pasa de 50 % a 70 %.

| Qué se mide | Esperado | Medido | Resultado |
|---|---|---|---|
| Nivel final = nuevo setpoint | 70.0 % | 70.00 % | ✅ |
| Sobrepaso (overshoot) | < 5 % | 1.89 % | ✅ |
| Tiempo de asentamiento (±1 %) | < 100 s | 43.4 s | ✅ |
| PCV-101 no se altera | ≈ 38.8 % | 38.8 % | ✅ |

![Cambio de setpoint de nivel](P3_setpoint_nivel.png)

## P4 · Golpe de flujo (surge)

**Objetivo:** Comprobar que el control contiene un bacheo sin llegar a alarmas críticas.  
**Acción:** A t = 10 s, FT-101 sube a 2000 BPD durante 15 s.

| Qué se mide | Esperado | Medido | Resultado |
|---|---|---|---|
| Nivel máximo | < 85 % (sin HH) | 58.3 % | ✅ |
| Presión máxima | < 110 PSI (sin H) | 88.0 PSI | ✅ |
| PSV-101 no dispara | No | No | ✅ |
| Regreso del nivel a 50 % (±1 %) | < 100 s tras el surge | 45.8 s | ✅ |

![Golpe de flujo (surge)](P4_surge.png)

## P5 · Bloqueo de PCV-101 y disparo de PSV-101

**Objetivo:** Demostrar la protección independiente: la PSV limita la presión cuando el control falla.  
**Acción:** A t = 10 s se traba PCV-101 en 0 %; a t = 70 s se libera.

| Qué se mide | Esperado | Medido | Resultado |
|---|---|---|---|
| Tiempo hasta abrir la PSV  = (135−80)/(k_in·Qin·f_T) | ≈ 11.1 s | 11.4 s | ✅ |
| Presión estable con PSV  = P_cierre + k_in·Qin/K_PSV | 126.3 PSI | 126.3 PSI | ✅ |
| Presión máxima < disparo + margen | < 145 PSI | 135.7 PSI | ✅ |
| PSV vuelve a cerrar tras liberar la PCV | Sí | 3.6 s | ✅ |
| Presión regresa a 80 PSI (±1) | < 100 s tras liberar | 38.8 s | ✅ |

![Bloqueo de PCV-101 y disparo de PSV-101](P5_bloqueo_pcv.png)

## P6 · Efecto de la temperatura

**Objetivo:** Mostrar la ley de gases (P ∝ T absoluta): al calentar, el PI debe abrir más la PCV.  
**Acción:** A t = 10 s, TT-101 pasa de 120 a 200 °F (con inercia τ = 8 s).

| Qué se mide | Esperado | Medido | Resultado |
|---|---|---|---|
| Temperatura final | 200 °F | 200.0 °F | ✅ |
| PCV-101 final (más abierta que 38.8 %) | 44.2 % | 44.2 % | ✅ |
| Presión final (el PI la mantiene) | 80.0 PSI | 80.00 PSI | ✅ |
| Pico de presión durante el calentamiento | < 90 PSI | 82.0 PSI | ✅ |

![Efecto de la temperatura](P6_temperatura.png)

## P7 · Lazo abierto (sin control)

**Objetivo:** Probar que el nivel es un integrador: sin control, un pequeño desbalance lo desborda.  
**Acción:** LIC-101 en MANUAL (LCV fija en 50 %). A t = 10 s, FT-101 sube a 1300 BPD.

| Qué se mide | Esperado | Medido | Resultado |
|---|---|---|---|
| Velocidad de subida = (Qin−Qout)/C | 0.60 %/s | 0.59 %/s | ✅ |
| Tiempo hasta alarma HH (85 %) | ≈ 58 s | 59.2 s | ✅ |
| Tiempo hasta recipiente lleno (100 %) | ≈ 83 s | 84.2 s | ✅ |

![Lazo abierto (sin control)](P7_lazo_abierto.png)

## P8 · Sin acción integral (solo P)

**Objetivo:** Justificar el término integral: el control P puro deja un error permanente.  
**Acción:** LIC-101 con Ki = 0 desde t = 0 (la presión sigue con PI normal).

| Qué se mide | Esperado | Medido | Resultado |
|---|---|---|---|
| Error permanente = LCV_necesaria / Kp = 50/4 | 12.5 % | 12.50 % | ✅ |
| Nivel final (SP = 50 %) | 62.5 % | 62.50 % | ✅ |
| LCV-101 final | 50.0 % | 50.0 % | ✅ |

![Sin acción integral (solo P)](P8_sin_integral.png)
