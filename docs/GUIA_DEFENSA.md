# Guía de defensa — Simulador del Separador Bifásico V-101

Objetivo: poder explicar **cada pieza del proyecto, en orden, y responder el "¿por qué?"**

---

## 0. La idea en 30 segundos

> "Simulé un separador bifásico de una batería petrolera. Entra mezcla de crudo y gas. El
> gas se acumula arriba y crea **presión**; el crudo se acumula abajo y crea **nivel**.
> Dos controladores PI mantienen cada variable en su valor deseado moviendo una válvula.
> Si todo falla, una válvula de seguridad mecánica protege el recipiente. También mido
> **flujo y temperatura**: así cubro las cuatro variables fundamentales de la
> instrumentación."

**Por qué importa:** nivel muy alto → el crudo se arrastra a la línea de gas y daña los
compresores. Nivel muy bajo → el gas se escapa por la línea de crudo. Presión muy alta →
riesgo de ruptura del recipiente.

---

## 1. Glosario: qué significa cada sigla

### 1.1 Los instrumentos (norma ISA-5.1)

Un tag como **PT-101** se lee así: **P** = variable medida (*Pressure*), **T** = función
(*Transmitter*), **101** = número de lazo.

| Tag | Significa | En español | Qué hace en el proyecto |
|---|---|---|---|
| **FT-101** | Flow Transmitter | Transmisor de flujo | Mide el caudal de entrada (0–2000 BPD) |
| **TT-101** | Temperature Transmitter | Transmisor de temperatura | Mide la temperatura del fluido (60–220 °F) |
| **LT-101** | Level Transmitter | Transmisor de nivel | Mide el nivel de crudo (0–100 %) |
| **PT-101** | Pressure Transmitter | Transmisor de presión | Mide la presión del gas (0–150 PSI) |
| **LIC-101** | Level Indicating Controller | Controlador indicador de nivel | Calcula cuánto abrir la LCV (es un PI) |
| **PIC-101** | Pressure Indicating Controller | Controlador indicador de presión | Calcula cuánto abrir la PCV (es un PI) |
| **LCV-101** | Level Control Valve | Válvula de control de nivel | Descarga el crudo por el fondo |
| **PCV-101** | Pressure Control Valve | Válvula de control de presión | Saca el gas por la parte superior |
| **PSV-101** | Pressure Safety Valve | Válvula de seguridad de presión | Abre sola a 135 PSI para aliviar. Es mecánica |
| **V-101** | Vessel | Recipiente | El separador bifásico |

> *Nota:* en tu lista aparece "LT" dos veces; es el mismo instrumento (transmisor de nivel).

**Letras de ISA que verás:** F = flujo, T = temperatura, L = nivel, P = presión.
Función: T = transmisor, IC = controlador indicador, CV = válvula de control, SV = válvula de seguridad.

### 1.2 Unidades y siglas generales

| Sigla | Significa | Explicación sencilla |
|---|---|---|
| **HMI** | Human-Machine Interface | La pantalla con la que el operador ve y maneja el proceso |
| **SCADA** | Supervisory Control And Data Acquisition | Sistema que supervisa la planta y guarda datos. Nuestra HMI incluye funciones tipo SCADA: tendencias y alarmas |
| **BPD** | Barrels Per Day | Barriles por día. Unidad de caudal petrolero. 1 barril = 42 galones US = 159 litros |
| **PSI** | Pounds per Square Inch | Libras por pulgada cuadrada. Unidad de presión |
| **°F** | Grados Fahrenheit | Unidad de temperatura usada en la industria petrolera de EE. UU. |
| **PV** | Process Variable | Variable de proceso: lo que se **mide** (nivel o presión reales) |
| **SP** | Setpoint | Valor **deseado** (consigna) |
| **OP** | Output | Salida del controlador: apertura de la válvula (0–100 %) |
| **PI** | Proporcional-Integral | Tipo de controlador (ver sección 3) |
| **AUTO / MANUAL** | Modo del controlador | AUTO: el PI mueve la válvula. MANUAL: la mueve el operador |
| **LL / L / H / HH** | Low-Low, Low, High, High-High | Niveles de alarma: bajo-bajo, bajo, alto, alto-alto |
| **GOR** | Gas-Oil Ratio | Relación gas-petróleo: cuánto gas viene con cada barril de crudo |
| **Surge / bacheo** | — | Llegada brusca de un "tapón" de líquido al separador |
| **Setpoint** | — | Valor al que queremos que llegue la variable |
| **Histéresis / blowdown** | — | Diferencia entre la presión de apertura y la de cierre de la PSV |
| **Windup** | — | El integrador del PI crece sin control cuando la válvula ya está al tope |
| **Bumpless** | — | Cambio de MANUAL a AUTO sin saltos bruscos en la válvula |
| **Δt (dt)** | Paso de tiempo | Cada cuántos segundos recalcula la simulación (0.2 s) |

---

## 2. Constantes y conversiones que debes manejar

### 2.1 Presión atmosférica y barométrica

| Valor | Equivale a |
|---|---|
| **Presión atmosférica estándar (nivel del mar)** | **14.696 psi** (se usa 14.7) = 101.325 kPa = 1.01325 bar = 760 mmHg = 29.92 inHg |

- **Presión atmosférica:** el peso del aire sobre nosotros. El valor *estándar* (14.7 psi) es una referencia al nivel del mar.
- **Presión barométrica:** es la presión atmosférica **real del lugar y del día**, la que marca un barómetro. Cambia con el clima y, sobre todo, con la altura: baja ≈ **0.5 psi por cada 1000 ft** (≈ 300 m) de ascenso.
- En la práctica, "atmosférica" es el valor de referencia y "barométrica" es el valor medido localmente.

### 2.2 Los tres tipos de presión

| Tipo | Se mide respecto a | Sigla | Relación |
|---|---|---|---|
| Manométrica | La atmósfera | **psig** | psig = psia − 14.7 |
| Absoluta | El vacío perfecto | **psia** | psia = psig + 14.7 |
| Vacío | Debajo de la atmósfera | — | Es presión manométrica negativa |

Ejemplos: 0 psig = 14.7 psia · **80 psig = 94.7 psia** · **135 psig = 149.7 psia**.

> **Convención en este proyecto:** los PSI de la HMI son **manométricos (psig)**, como los
> mide un manómetro en campo. Los puntos de ajuste de la PSV (135 PSI) también son psig,
> que es la costumbre en la industria.

### 2.3 Conversiones de presión

| 1 psi = | |
|---|---|
| 6.895 kPa | 0.06895 bar |
| 51.71 mmHg | 0.07031 kg/cm² |

| Valor del proyecto | psi | bar | kPa | kg/cm² |
|---|---|---|---|---|
| Setpoint | 80 | 5.52 | 551.6 | 5.62 |
| Alarma H | 110 | 7.58 | 758.4 | 7.73 |
| Alarma HH | 130 | 8.96 | 896.3 | 9.14 |
| Disparo PSV | 135 | 9.31 | 930.8 | 9.49 |
| Fondo de escala | 150 | 10.34 | 1034.2 | 10.55 |

Atajo mental: **1 bar ≈ 14.5 psi**; **1 kg/cm² ≈ 14.2 psi**; **1 atm = 14.7 psi**.

### 2.4 Temperatura (muy importante para las ecuaciones)

$$°C = \frac{°F - 32}{1.8} \qquad K = °C + 273.15 \qquad °R = °F + 459.67$$

| °F | °C | K | °R (Rankine) |
|---|---|---|---|
| 60 | 15.6 | 288.7 | 519.67 |
| **120 (inicial)** | 48.9 | 322.0 | 579.67 |
| 200 | 93.3 | 366.5 | 659.67 |
| 220 | 104.4 | 377.6 | 679.67 |

**Kelvin y Rankine son escalas absolutas** (su cero es el cero absoluto). Las leyes de los
gases **exigen** temperatura absoluta. En el modelo se usa Rankine porque trabajamos en °F.

### 2.5 Caudal y volumen

| 1 barril (bbl) | = 42 galones US = 158.99 litros = 0.159 m³ |
|---|---|
| **1000 BPD** | = 159 m³/día = 6.62 m³/h = 1.84 L/s |
| **2000 BPD** (máximo) | = 318 m³/día = 13.2 m³/h = 3.68 L/s |

### 2.6 La ley de los gases (la base del efecto de la temperatura)

Gas ideal: **PV = nRT**. En un recipiente de volumen y cantidad de gas constantes, la
presión es proporcional a la temperatura absoluta (**ley de Gay-Lussac**):

$$\frac{P_1}{T_1} = \frac{P_2}{T_2}$$

Ejemplo: calentar de 120 °F a 200 °F → factor = 659.67 / 579.67 = **1.138** → la presión
sube **13.8 %** si nadie la controla (80 → 91 PSI).

> **Simplificación honesta del modelo:** la ley de gases pide presión **absoluta**; el
> modelo aplica el factor directamente sobre los PSI manométricos. Con presión absoluta, el
> ejemplo daría 93.1 PSI en vez de 91.0 (≈ 2 PSI, 2 % de diferencia). Para estudiar el
> **comportamiento del control** no cambia nada; es una mejora identificada.

### 2.7 Constantes del modelo (están en `config.py`)

| Constante | Valor | Qué significa |
|---|---|---|
| `DT` | 0.2 s | Paso de simulación (5 veces por segundo) |
| `Q_OUT_MAX` | 2000 BPD | Caudal de crudo con LCV al 100 % y presión de referencia |
| `P_REF_LIQUIDO` | 80 PSI | Presión de referencia de la ecuación de descarga |
| `C_TANQUE` | 500 | "Tamaño" del tanque: más alto = nivel más lento |
| `K_IN` | 0.0048 | PSI por segundo que aporta cada BPD de entrada |
| `K_OUT` | 0.16 | Rapidez de salida del gas con PCV al 100 % |
| `T_REF` | 100 °F | Temperatura de referencia del balance de presión |
| `TAU_TEMP` | 8 s | Inercia térmica de TT-101 |
| `P_PSV_APERTURA` / `P_PSV_CIERRE` | 135 / 121.5 PSI | Abre / se reasienta (10 % de blowdown) |
| `K_PSV` | 1.0 | Rapidez de alivio de la PSV |
| `DURACION_SURGE_S` | 15 s | Duración del golpe de flujo |
| `KP, KI` nivel | 4.0, 0.2 | Sintonía de LIC-101 |
| `KP, KI` presión | 3.0, 0.3 | Sintonía de PIC-101 |

---

## 3. El modelo en pocas líneas

**Nivel.** El nivel acumula lo que entra menos lo que sale:

$$L_{nuevo} = L + \frac{Q_{in} - Q_{out}}{C_{tanque}} \cdot \Delta t \qquad
Q_{out} = Q_{max}\cdot\frac{LCV}{100}\cdot\sqrt{\frac{P}{P_{ref}}}$$

La raíz de P viene de la ecuación de flujo por un orificio: más presión empuja más líquido.

**Presión.** El gas que entra menos el gas que sale (por PCV y por PSV):

$$P_{base,nueva} = P_{base} + (k_{in} Q_{in} - k_{out}\tfrac{PCV}{100} P_{base} - Q_{PSV})\Delta t
\qquad P = P_{base}\cdot\frac{T+459.67}{T_{ref}+459.67}$$

**Temperatura.** Sigue al valor pedido con inercia: $T_{nueva} = T + \frac{T_{deseada}-T}{8}\Delta t$

**PSV.** Abre a 135 PSI y no cierra hasta bajar a 121.5 (histéresis). Sin histéresis abriría y
cerraría sin parar ("chattering"). La PSV **no la controla nadie**: es la última barrera.

**Controlador PI** (acción directa, error = PV − SP):

$$OP = K_p\cdot e + K_i \sum e\,\Delta t \qquad OP\in[0,100]\ \%$$

- **P** reacciona al error de ahora. **I** acumula el error pasado y **elimina el error final**.
- *Acción directa:* las válvulas están en la **salida**; si el nivel sube, hay que abrir más.
- Tres protecciones: **saturación** 0–100 %, **anti-windup** (si la válvula ya está al tope,
  se congela el integrador) y **transferencia sin salto** MANUAL→AUTO.

### Dos fórmulas que te hacen ver muy seguro (se comprueban en las pruebas)

- **Equilibrio:** para Qin = 1000 BPD → **LCV = 50 %** y **PCV = 38.8 %**.
  Nivel: LCV = 100·Qin / (2000·√(P/80)). Presión: PCV = 100·k_in·Qin / (k_out·P_base).
- **Presión con la PSV abierta:** $P_{estable} = 121.5 + k_{in}\cdot Q_{in}$. Con 1000 BPD
  da 126.3 PSI; con 1790 BPD da 130.1 PSI. Por eso, **a partir de ~1771 BPD, la alarma HH
  (130 PSI) queda permanente con la PSV abierta**.

---

## 4. Pruebas controladas

### 4.1 Qué es y por qué se hace así

Una prueba controlada cambia **una sola cosa**, desde el **mismo punto de partida**, y compara:

1. lo que **predice la teoría** (un cálculo a mano) con
2. lo que **mide la simulación**.

Si coinciden, el modelo es coherente. Eso es lo que defiendes: *"no dibujé curvas bonitas;
verifiqué que el simulador cumple las ecuaciones"*.

**Dos formas de hacerlas:**

- **En la HMI (demostración en vivo):** pulsa **Reset** antes de cada una, haz la acción y
  explica lo que se ve.
- **Por script (evidencia):** `python3 pruebas_controladas.py` corre las 8 pruebas,
  compara esperado contra medido, y guarda gráficas en `docs/pruebas/` (úsalas en tus
  láminas) y la tabla en `docs/pruebas/resultados.md`.

### 4.2 Resumen de las 8 pruebas

| # | Qué se prueba | Cómo hacerlo en la HMI (tras **Reset**) | Esperado (cálculo) | Medido |
|---|---|---|---|---|
| **P1** | Punto de partida estable | No tocar nada, 60 s | LCV 50 %, PCV 38.8 % | 50.0 % y 38.8 % |
| **P2** | Más producción | Slider FT-101 a **1500** | LCV = 75.0 %, PCV = 58.3 %, nivel vuelve a 50 % | 75.0 %, 58.3 %, 50.0 % (asienta en 41 s) |
| **P3** | Cambio de consigna | Setpoint de nivel a **70** | Nivel final 70 %, poco sobrepaso | 70.0 %, sobrepaso 1.9 %, 43 s |
| **P4** | Golpe de flujo | Botón **Surge** | Sin alarma HH ni disparo de PSV | Nivel máx. 58 %, presión máx. 88 PSI |
| **P5** | Falla de PCV y PSV | **Bloquear PCV-101**, esperar ~60 s, **Liberar** | PSV abre a los ≈11.1 s; presión estable 126.3 PSI | 11.4 s; 126.3 PSI; PSV cierra 3.6 s tras liberar |
| **P6** | Efecto de la temperatura | Slider TT-101 a **200** | PCV final 44.2 %, presión sigue en 80 | 44.2 % y 80.0 PSI |
| **P7** | Sin control (lazo abierto) | Switch LIC-101 a **MANUAL**, luego FT-101 a **1300** | Sube 0.6 %/s; HH a los ≈58 s; lleno a los ≈83 s | 0.59 %/s; 59 s; 84 s |
| **P8** | Sin acción integral | Solo por script (pone Ki = 0) | Error permanente = 50/Kp = 12.5 % | 12.50 % |

### 4.3 Cómo explicar cada una (plantilla de 4 frases)

> **"Objetivo → acción → lo que calculé → lo que midió."**

- **P1.** *"Parto de un equilibrio verdadero: con 1000 BPD, calculé a mano que la LCV debe
  estar al 50 % y la PCV al 38.8 %. La simulación lo reproduce y no deriva."*
- **P2.** *"Subo la producción a 1500 BPD. Al nuevo equilibrio, la LCV debe abrir 75 % y la
  PCV 58.3 %. Los PI lo encuentran solos y el nivel vuelve exactamente a 50 %: eso es el
  término integral."*
- **P3.** *"Cambio la consigna a 70 %. Evalúo dos cosas: el sobrepaso, 1.9 %, y el tiempo
  de asentamiento, 43 s. La PCV no cambia: los lazos están desacoplados."*
- **P4.** *"El bacheo duplica el caudal por 15 s. El control lo absorbe: el nivel llega a
  58 % y la presión a 88 PSI, sin ninguna alarma crítica."*
- **P5.** *"Simulo la falla de la PCV cerrada. Sin salida de gas, la presión sube unos
  5 PSI/s; calculé que llegaría a 135 PSI en 11.1 s y la simulación da 11.4 s. La PSV abre y
  estabiliza en 121.5 + 0.0048·1000 = 126.3 PSI. Al liberar la PCV, el PIC recupera los 80 PSI."*
- **P6.** *"Subo la temperatura a 200 °F. Por la ley de gases la presión querría subir 13.8 %;
  el PIC abre la PCV de 38.8 % a 44.2 % para compensarlo, tal como calculé."*
- **P7.** *"Es la prueba clave: sin control, un desbalance de apenas 300 BPD hace que el
  nivel suba 0.6 %/s y desborde en 83 s. Demuestra que el nivel es un integrador y por qué
  necesito el PI."*
- **P8.** *"Con solo proporcional, el nivel termina 12.5 % sobre el setpoint para siempre
  (50 % de apertura necesaria ÷ Kp de 4). Con la acción integral ese error desaparece."*

### 4.4 Cómo conviene preparar una prueba en vivo

1. Pulsa **Reset** (todo vuelve al equilibrio).
2. Anuncia qué vas a cambiar **antes** de hacerlo.
3. Haz **un solo** cambio.
4. Señala en la pantalla: la variable, la válvula que reacciona y las alarmas.
5. Compara con el número calculado.

---

## 5. Preguntas probables del jurado

**¿Por qué Python y no un PLC o un SCADA comercial?**
Para entender el proceso y el control a fondo: en un SCADA comercial se configura; aquí
implementé el modelo, el PI y las alarmas. La misma lógica se puede pasar a Texto
Estructurado de un PLC (lo practiqué en OpenPLC).

**¿Qué tan realista es el modelo?**
Es simplificado: balances de masa de primer orden, gas ideal y flujo por orificio. No incluye
equilibrio líquido-vapor real, espuma ni cambios de composición. Sirve para estudiar la
**dinámica del control**. Para precisión termodinámica usaría DWSIM.

**¿Los PSI son manométricos o absolutos?**
Manométricos (psig), como un manómetro de campo. La ley de gases pide presión absoluta
(psig + 14.7); el modelo lo simplifica y el error es ~2 PSI en el caso extremo de 120→200 °F.

**¿Por qué el nivel no se estabiliza solo?**
Es un proceso integrador: el nivel es la integral de (Qin − Qout). *(Prueba P7.)*

**¿Para qué la PSV si ya tengo el PIC-101?**
Control y seguridad deben ser **independientes**. Si fallan el controlador, la válvula o el
transmisor, la PSV (mecánica) sigue protegiendo. *(Prueba P5.)*

**¿Por qué la presión se estabiliza en 126 PSI con la PSV abierta y no en 135?**
La PSV alivia en proporción a cuánto se pasó del reasiento (121.5). Se equilibra cuando
el alivio iguala el gas que entra: P = 121.5 + k_in·Qin. *Con más caudal sube:* con 1790 BPD
da 130.1 PSI y la alarma HH queda activa. Así lo viste en pantalla.

**¿Por qué dejas poner un setpoint de nivel de 87 %, por encima de la alarma HH?**
La HMI deja que el operador elija; las alarmas avisan. En una planta real el rango del
setpoint se limitaría. Es una mejora fácil de añadir.

**¿Qué es el anti-windup y por qué lo necesitas?**
Si el actuador está saturado (p. ej. la PCV bloqueada), el integrador seguiría acumulando.
Al liberarla, la válvula se abriría de más y la presión caería por debajo del setpoint. Se
evita congelando el integrador mientras haya saturación.

**¿Cómo sintonizaste el PI?**
Por ensayo sobre el simulador, buscando que un surge no llegue a alarma crítica, que se
recupere el setpoint y que no oscile. En planta real haría una prueba escalón y un método
formal (Ziegler-Nichols o Lambda).

**¿Por qué Rankine y no °F directamente?**
Las leyes de los gases exigen temperatura absoluta.

**¿Por qué Euler con Δt = 0.2 s?**
Es simple y suficiente: las constantes de tiempo del proceso (segundos a decenas de
segundos) son mucho mayores que 0.2 s.

**¿Cómo sabes que el modelo es correcto?**
Por tres vías: el equilibrio coincide con el cálculo a mano; las pruebas controladas P1–P8
comparan esperado contra medido; y las 8 pruebas automáticas de `prueba_consola.py`,
incluyendo 20 min de estrés aleatorio sin valores fuera de rango.

**¿Qué mejorarías?**
Presión absoluta en la ley de gases, lazo de temperatura, ruido en los transmisores,
acción derivativa, registro histórico y conexión a un PLC real (OPC UA o Modbus).

---

## 6. Guion de demostración (≈ 5 minutos)

| Min | Acción en la HMI | Qué decir |
|---|---|---|
| 0:00 | Reset, régimen nominal | "Nivel 50 %, presión 80 PSI; LCV 50 % y PCV 38.8 %: el equilibrio que calculé." (P1) |
| 0:40 | FT-101 a 1500 | "Más producción: LCV 75 %, PCV 58 %, el nivel vuelve a 50 %." (P2) |
| 1:30 | Reset → setpoint de nivel a 70 | "Cambio de consigna sin sobrepaso importante." (P3) |
| 2:15 | Reset → Surge | "Bacheo: el control lo absorbe sin alarmas críticas." (P4) |
| 3:00 | Reset → Bloquear PCV-101 | "Falla: sube la presión, abre la PSV y limita en 126 PSI." (P5) |
| 3:50 | Liberar PCV-101 | "El PIC recupera el control y la PSV se reasienta." |
| 4:15 | Reset → LIC-101 a MANUAL + FT-101 a 1300 | "Sin control el nivel desborda en 83 s: por eso el PI." (P7) |
| 4:45 | Mostrar `docs/pruebas/` | "Todo esto está verificado por script: esperado contra medido." |

**Antes de entrar:** corre `python3 prueba_consola.py` y `python3 pruebas_controladas.py`
(ambos deben decir *TODAS LAS PRUEBAS OK*), abre la HMI y pulsa Reset. Ensaya con cronómetro tres veces.

**Si algo falla en vivo:** pulsa **Reset**; si la ventana se cierra, vuelve a ejecutar
`python3 main.py` (arranca en 2 s en régimen estable).

---

## 7. Hoja de números para memorizar

| Dato | Valor |
|---|---|
| Presión atmosférica estándar | 14.7 psi = 1.013 bar = 101.3 kPa |
| psia / psig | psia = psig + 14.7 |
| 1 barril | 42 gal = 159 L; 1000 BPD = 159 m³/día |
| Rankine | °R = °F + 459.67 |
| Rangos | FT 0–2000 BPD · TT 60–220 °F · LT 0–100 % · PT 0–150 PSI |
| Alarmas de nivel | LL < 15 · L < 25 · H > 75 · HH > 85 (%) |
| Alarmas de presión | L < 40 · H > 110 · HH > 130 (PSI) |
| PSV-101 | abre 135 PSI · cierra 121.5 PSI |
| Equilibrio nominal | LCV 50 % · PCV 38.8 % |
| PI nivel / presión | Kp 4, Ki 0.2 / Kp 3, Ki 0.3 |
| Paso / ventana | 0.2 s / 60 s |
| PSV abierta | P estable = 121.5 + 0.0048·Qin (HH permanente si Qin > 1771 BPD) |
| PCV bloqueada | 135 PSI en ~11 s |
| Surge | nivel máx. 58 %, presión máx. 88 PSI |
| Sin control (P7) | nivel +0.6 %/s, lleno en ~83 s |