# Simulador HMI/SCADA de Separador Bifásico (V-101)

Simulador en Python de un separador bifásico horizontal petrolero (V-101) con
dinámica de proceso en tiempo real, lazos de control PI, alarmas y válvula de
seguridad. Proyecto final del Diplomado de Instrumentación Industrial y Petrolera.

![HMI del simulador](docs/hmi.png)

## Características

- Dinámica de **nivel** (crudo) y **presión** (gas) con efecto de la temperatura (gases ideales).
- Dos lazos **PI de acción directa** (LIC-101 y PIC-101) con saturación 0–100 %,
  anti-windup y transferencia sin salto entre AUTO y MANUAL.
- Válvula de seguridad **PSV-101** con histéresis (abre a 135 PSI, reasienta a 121.5 PSI).
- Alarmas de nivel (LL, L, H, HH) y presión (L, H, HH) con anunciador parpadeante.
- **Alarmas sonoras** por prioridad (crítica / alta / baja) con reconocimiento (ACK) y silencio general.
- Perturbaciones: **golpe de flujo (surge)** y **bloqueo de PCV-101**.
- Sinóptico animado 2D y curvas de tendencia de los últimos 60 s.
- Interfaz en modo oscuro industrial, con anunciador en cápsulas (NIVEL, PRESIÓN, SEGURIDAD).
- Nomenclatura **ISA-5.1**.

## Instrumentación (ISA-5.1)

| Tag | Descripción |
|---|---|
| FT-101 | Transmisor de flujo de entrada (0–2000 BPD) |
| TT-101 | Transmisor de temperatura (60–220 °F) |
| LT-101 / LIC-101 | Transmisor y controlador PI de nivel (0–100 %) |
| LCV-101 | Válvula de control de nivel (descarga de crudo) |
| PT-101 / PIC-101 | Transmisor y controlador PI de presión (0–150 PSI) |
| PCV-101 | Válvula de control de presión (salida de gas) |
| PSV-101 | Válvula de seguridad por sobrepresión |

## Modelo matemático

Integración discreta con paso Δt = 0.2 s.

**Balance de nivel (crudo):**

$$Q_{out} = Q_{max} \cdot \frac{LCV}{100} \cdot \sqrt{\frac{\max(P,5)}{P_{ref}}} \qquad
L_{n+1} = L_n + \frac{Q_{in} - Q_{out}}{C_{tanque}} \cdot \Delta t$$

**Balance de presión (gas) con efecto térmico:**

$$P^{base}_{n+1} = P^{base}_n + \left(k_{in} Q_{in} - k_{out}\frac{PCV}{100}P^{base}_n - Q_{PSV}\right)\Delta t
\qquad P = P^{base} \cdot \frac{T + 459.67}{T_{ref} + 459.67}$$

**Controlador PI (acción directa, e = PV − SP):**

$$u = K_p \, e + K_i \sum e \, \Delta t \qquad u \in [0, 100]\ \%$$

| Lazo | Kp | Ki |
|---|---|---|
| LIC-101 (nivel) | 4.0 | 0.2 |
| PIC-101 (presión) | 3.0 | 0.3 |

## Alarmas y seguridad

| Variable | LL | L | H | HH |
|---|---|---|---|---|
| Nivel (%) | < 15 | < 25 | > 75 | > 85 |
| Presión (PSI) | — | < 40 | > 110 | > 130 |

PSV-101: abre a ≥ 135 PSI y reasienta a ≤ 121.5 PSI.

### Alarmas sonoras

Siguiendo la práctica de gestión de alarmas ISA-18.2, el sonido depende de la
prioridad y, si hay varias alarmas a la vez, suena solo la más urgente.

| Prioridad | Alarmas | Sonido |
|---|---|---|
| Crítica | LL y HH de nivel, HH de presión, PSV | Sirena de dos tonos, rápida |
| Alta | H de nivel, H de presión | Doble bip agudo |
| Baja | L de nivel, L de presión | Un bip grave y lento |

- **ACK:** calla la bocina aunque la alarma siga activa (la luz permanece encendida).
  Vuelve a sonar solo si aparece una alarma de mayor prioridad. Se borra al normalizarse todo.
- **Sonido ON/OFF:** silencia o reactiva todas las alarmas sonoras.
- **Pausa:** calla la bocina y conserva el ACK.
- Los sonidos se sintetizan con NumPy (sin archivos de audio ni dependencias nuevas)
  y se reproducen sin hilos. Si el equipo no tiene audio, el simulador sigue en silencio sin errores.

## Instalación

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

En Ubuntu hace falta además Tkinter: `sudo apt install python3-tk`
Para las alarmas sonoras en Linux se necesita un reproductor de línea de comandos
(`paplay`, `pw-play` o `aplay`); en Ubuntu normalmente ya vienen instalados, y si no:
`sudo apt install alsa-utils`. En Windows no hace falta nada adicional.

En Windows (PowerShell) se usa `python` en lugar de `python3`, y el entorno se activa con
`venv\Scripts\activate`.

## Uso

```bash
python3 main.py
```

**Manual del operador**

- **FT-101 / TT-101:** sliders de caudal de entrada y temperatura del proceso.
- **Switch AUTO/MANUAL:** en AUTO se ajusta el *setpoint*; en MANUAL se ajusta la apertura de la válvula.
- **Golpe de flujo:** lleva el caudal al máximo durante 15 s.
- **Bloquear PCV-101:** traba la válvula de gas en 0 % y provoca el disparo de PSV-101.
- **Pausa / Reset:** detienen o reinician la simulación.
- **ACK:** reconoce la alarma actual y calla la bocina.
- **Sonido ON/OFF:** activa o silencia las alarmas sonoras.

## Pruebas

Banco de pruebas del modelo sin interfaz gráfica (8 escenarios: régimen nominal,
cambio de caudal, cambio de setpoint, surge, bloqueo de PCV/PSV, temperatura,
transferencia sin salto y estrés aleatorio):

```bash
python3 prueba_consola.py
```
Pruebas controladas (compara el cálculo a mano con lo simulado y genera gráficas
en `docs/pruebas/`):

```bash
python3 pruebas_controladas.py
```
Pruebas de las alarmas sonoras (no necesitan altavoces: verifican los archivos de
audio generados y la lógica de prioridad, ACK, silencio y pausa, incluida una falla
real de PCV-101):

```bash
python3 prueba_sonidos.py
```

## Estructura

```
docs/                    Guía de defensa, presentación y capturas
main.py                  Punto de entrada
config.py                Constantes, tags ISA-5.1, límites de alarma, colores y sonido
modelo_fisico.py         Motor de simulación y controladores PI (sin dependencia de la GUI)
interfaz.py              HMI: anunciador, sinóptico, consola de operación y tendencias
sonidos.py               Alarmas sonoras: síntesis, prioridades, ACK y reproducción
prueba_consola.py        Banco de pruebas del modelo
pruebas_controladas.py   Pruebas controladas con gráficas
prueba_sonidos.py        Pruebas de la lógica de alarmas sonoras
```

El modelo y la interfaz están desacoplados: la interfaz solo escribe órdenes del
operador en el modelo y lee el estado que devuelve `paso()` para dibujar.

## Estado del proyecto

- [x] Modelo físico, lazos PI, PSV y alarmas
- [x] Pruebas de consola
- [x] Interfaz HMI completa
- [x] Pruebas controladas (esperado vs. medido)
- [x] Guía de defensa y presentación
- [x] Alarmas sonoras con prioridad, ACK y silencio
- [x] Rediseño visual de la HMI
- [ ] Sintonía fina y pruebas de estrés de la HMI

## Bitácora de versiones

| Versión | Contenido |
|---|---|
| v0.1-modelo | Modelo físico, controladores PI y pruebas de consola |
| v0.2-interfaz | Interfaz HMI: sinóptico animado, consola de operación y tendencias |
| v0.3-guia-defensa | Guía de estudio y defensa (docs/GUIA_DEFENSA.md) |
| v0.4-pruebas | Pruebas controladas P1–P8 con gráficas, glosario y conversiones |
| v0.5-presentacion | Presentación de defensa (PDF) |
| v0.6-sonido-ui | Alarmas sonoras por prioridad ISA-18.2 (ACK y silencio), `prueba_sonidos.py` y rediseño visual de la HMI |
| v1.0-defensa | Versión final defendida: modelo, HMI rediseñada, alarmas sonoras, pruebas y documentación |

## Documentación

- [Guía de estudio y defensa](docs/GUIA_DEFENSA.md): arquitectura, ecuaciones,
  control PI, preguntas frecuentes y guion de demostración.
- [Resultados de las pruebas controladas](docs/pruebas/resultados.md)
- [Presentación de defensa](docs/Presentacion_Defensa_V101.pdf): arquitectura, modelo,
  pruebas controladas y demostración en vivo.
- [Láminas de novedades](docs/Laminas_Nuevas_V101.pptx): alarmas sonoras, ACK y HMI rediseñada
  (se añaden a la presentación principal).

## Licencia

MIT. Ver [LICENSE](LICENSE).