# Guía de estudio y defensa — Simulador del Separador Bifásico V-101

Objetivo: poder explicar **cada pieza del proyecto, en orden, y responder el "¿por qué?"**

---

## 1. La idea en 30 segundos

> "Simulé en Python un separador bifásico horizontal de una batería petrolera. Entra
> una mezcla de crudo y gas. El gas se acumula arriba y genera **presión**; el crudo
> se acumula abajo y genera **nivel**. Dos controladores PI mantienen ambas variables
> en su setpoint abriendo la válvula de gas (PCV-101) y la de crudo (LCV-101). Si todo
> falla, una válvula de seguridad mecánica (PSV-101) protege el recipiente. Además
> mido flujo y temperatura, así que cubro las cuatro variables fundamentales de la
> instrumentación: flujo, temperatura, nivel y presión."

**Por qué importa un separador:** si el nivel sube demasiado, el crudo se arrastra a la
línea de gas (daña compresores). Si baja demasiado, el gas se escapa por la línea de
crudo (riesgo y pérdida de producto). Si la presión sube demasiado, hay riesgo de
ruptura. Por eso hay alarmas y una PSV.

---

## 2. Mapa de la arquitectura

```
          órdenes del operador                estado (dict)
 InterfazHMI ───────────────────► ModeloSeparador ───────────────► InterfazHMI
 (interfaz.py)   sliders, switches  (modelo_fisico.py)  paso()      dibuja todo
                                         ▲
                                         │ constantes
                                     config.py
```

| Archivo | Responsabilidad | Regla clave |
|---|---|---|
| `config.py` | Todos los números: rangos, física, sintonía, alarmas, colores | Cambiar un valor aquí no exige tocar lógica |
| `modelo_fisico.py` | Física + control + alarmas | No sabe nada de ventanas |
| `interfaz.py` | Dibujo y operador | Nunca calcula física |
| `main.py` | Conecta modelo e interfaz | Sin lógica propia |
| `prueba_consola.py` | Verifica el modelo sin GUI | Se corre antes de cualquier demo |

**Por qué separar modelo e interfaz:** (1) pude validar la física por consola antes de
dibujar nada; (2) si mañana quieres cambiar la GUI, el modelo no se toca; (3) es la
misma idea de un sistema real: el proceso y la pantalla del operador son cosas distintas.

---

## 3. El modelo físico, ecuación por ecuación

Se integra con **método de Euler** a paso fijo **Δt = 0.2 s** (5 Hz): en cada paso,
"valor nuevo = valor actual + velocidad de cambio × Δt".

### 3.1 Nivel (crudo)

$$Q_{out} = Q_{max}\cdot\frac{LCV}{100}\cdot\sqrt{\frac{\max(P,5)}{P_{ref}}}
\qquad
L_{n+1}=L_n+\frac{Q_{in}-Q_{out}}{C_{tanque}}\,\Delta t$$

- **Qin − Qout** es el balance de masa: lo que entra menos lo que sale se acumula.
- **LCV/100** es la fracción de apertura de la válvula (0 a 1).
- **√P**: el caudal por una restricción es proporcional a la raíz de la presión
  diferencial (ecuación de orificio / Bernoulli). Más presión en el recipiente empuja
  más líquido hacia afuera. `max(P,5)` evita que la raíz tienda a 0 si la presión colapsa.
- **C_tanque = 500** es la "capacidad": un desbalance de 1000 BPD mueve el nivel
  2 %/s. Es un **integrador**: por eso el nivel nunca se estabiliza solo si Qin ≠ Qout.
- El nivel se limita a [0, 100] %.

### 3.2 Presión (gas) con efecto térmico

$$P^{base}_{n+1}=P^{base}_n+\Big(k_{in}Q_{in}-k_{out}\tfrac{PCV}{100}P^{base}_n-Q_{PSV}\Big)\Delta t
\qquad
P=P^{base}\cdot\frac{T+459.67}{T_{ref}+459.67}$$

- **k_in·Qin:** el gas llega con el crudo, proporcional al caudal (relación gas-petróleo, GOR).
- **k_out·(PCV/100)·P:** el gas sale por la PCV-101; sale más cuanto más abierta está
  y cuanto mayor es la presión.
- **Q_PSV:** gas aliviado por la válvula de seguridad (0 si está cerrada).
- **Corrección térmica:** ley de gases ideales a volumen constante, **P₁/T₁ = P₂/T₂**,
  con la temperatura en **escala absoluta** (°F + 459.67 = °Rankine). Es obligatorio usar
  absoluta: con °F directos la proporción sería físicamente falsa (y dividiría por
  cero a −0 °F).
- `P_base` es la "presión a temperatura de referencia" (100 °F); la presión real es esa
  presión corregida por el factor de temperatura.

### 3.3 Temperatura (TT-101)

$$T_{n+1}=T_n+\frac{T_{deseada}-T_n}{\tau}\Delta t \quad (\tau = 8\ s)$$

Un fluido real no cambia de temperatura al instante: tiene **inercia térmica** (primer
orden). Sin esto, mover el slider produciría un salto instantáneo y poco realista.

### 3.4 Válvula de seguridad PSV-101

- **Abre** al llegar a **135 PSI**; **no cierra** hasta bajar a **121.5 PSI** (10 % menos).
- Esa diferencia se llama **histéresis / blowdown**. Sin ella, la válvula abriría y
  cerraría cientos de veces por segundo ("chattering"), que es lo que destruye una PSV real.
- Es **mecánica**: no la gobierna ningún controlador. Es la última barrera de seguridad.

### 3.5 Punto de equilibrio (úsalo como ejemplo de cálculo)

Con Qin = 1000 BPD, T = 120 °F, P = 80 PSI:

- Factor térmico = (120+459.67)/(100+459.67) = **1.0357** → P_base = 80/1.0357 = **77.24**.
- Nivel estable: Qout = Qin → LCV·√(80/80) = 50 % → **LCV = 50 %**.
- Presión estable: k_in·Qin = k_out·(PCV/100)·P_base → 4.8 = 0.16·(PCV/100)·77.24
  → **PCV = 38.8 %**.

Estos son los valores que verás en pantalla en régimen nominal. Que coincidan con la
cuenta a mano demuestra que el modelo es coherente.

---

## 4. El control PI

$$u = K_p\,e + K_i\sum e\,\Delta t \qquad e = PV - SP \qquad u\in[0,100]\%$$

- **P (proporcional):** reacciona proporcional al error actual. Rápido, pero deja un
  error residual.
- **I (integral):** acumula el error en el tiempo. Mientras haya error, sigue moviendo
  la válvula. **Elimina el error en estado estacionario.** Es lo que hace que el nivel
  llegue *exactamente* al setpoint.
- **Por qué "acción directa" (e = PV − SP):** las válvulas están en la **salida**. Si el
  nivel sube por encima del setpoint, hay que **abrir más** para desalojar. Con acción
  inversa el sistema sería inestable.
- **Sintonía:** LIC-101 Kp = 4, Ki = 0.2; PIC-101 Kp = 3, Ki = 0.3. Se eligieron por
  ensayo y error sobre el simulador buscando respuesta rápida sin oscilar; con los
  parámetros de la planta real habría que hacerlo con una prueba escalón (p. ej.
  Ziegler-Nichols o Lambda).

### Las tres protecciones del PI (puntos fuertes para defender)

1. **Saturación (clamping) 0–100 %:** una válvula no puede abrir 130 %.
2. **Anti-windup por integración condicional:** si la válvula ya está en el tope y el
   error sigue empujando hacia el mismo lado, se **congela el integrador**. Sin esto, el
   término integral crece "en el vacío" y, al normalizarse la situación, la válvula
   tarda mucho en reaccionar (windup).
3. **Transferencia sin salto (bumpless):** al pasar de MANUAL a AUTO, el integrador se
   recalcula para que la salida arranque **igual** a la apertura que tenía la válvula
   (I = (u − Kp·e)/Ki). Sin esto, la válvula pegaría un brinco.

**Anécdota real del desarrollo (cuéntala, demuestra criterio):** al principio acoté
el aporte integral a [0, 100] %. La prueba automática detectó que al volver de MANUAL a
AUTO la PCV saltaba de 60 % a 18 %. Lo corregí ampliando la cota a ±200 %; ahora el
salto es de 60 % a 58 %. Las pruebas existen para eso.

---

## 5. La interfaz, por partes

**Bucle de simulación (el punto más técnico):**

```
_ciclo():  modelo.paso() → registrar tendencias → redibujar → after(200 ms, _ciclo)
```

- Uso `app.after(...)` y **no `threading`**: Tkinter no es seguro entre hilos. Con un
  solo hilo no hay condiciones de carrera entre el cálculo y el dibujo.
- **Compensación de tiempo:** se mide cuánto tardó el ciclo y se descuenta de la
  espera, así 60 s simulados duran ~60 s reales aunque dibujar sea lento.
- Si el dibujo lanza una excepción, se imprime y **el ciclo sigue**: la HMI no se
  congela en plena demostración.

**Sinóptico:** los elementos se **crean una sola vez**; en cada ciclo solo se cambian
sus coordenadas, colores y textos. Borrar y redibujar todo cada 200 ms sería lento y
parpadearía. El nivel de crudo es un polígono cuyos puntos del contorno se "aplastan"
a la altura de la superficie.

**Tendencias (Matplotlib):** los ejes y las líneas se crean una vez y solo se actualizan
los datos (`set_ydata`) con `draw_idle()`. Los datos viven en buffers de NumPy de
300 muestras (60 s ÷ 0.2 s), que se desplazan una posición por ciclo.

**Código de colores:** válvula verde = abierta, gris = cerrada, roja = bloqueada o en
alarma. Luces: gris = normal, amarillo fijo = aviso (L, H), rojo parpadeante = crítica
(LL, HH, PSV).

---

## 6. Preguntas probables del jurado (con respuesta)

**¿Por qué Python y no un PLC o un SCADA comercial?**
El objetivo era entender el proceso y el control a fondo. En un SCADA comercial
configuras; aquí implementé el modelo, el PI y las alarmas. Además es abierto y
reproducible en Linux. La misma lógica de control se puede trasladar a un PLC en Texto
Estructurado (de hecho practiqué ST en OpenPLC en la fase anterior).

**¿Qué tan realista es el modelo?**
Es un modelo **simplificado**, de parámetros concentrados: balances de masa de primer
orden, ley de gases ideales y flujo por orificio. No modela equilibrio líquido-vapor
real (flash), espuma, ni variación de composición. Es suficiente para estudiar el
**comportamiento dinámico del control**, que es el objetivo. Para precisión de proceso
usaría un simulador termodinámico como DWSIM.

**¿Por qué el nivel no se estabiliza solo?**
Porque es un proceso integrador: el nivel es la integral de (Qin − Qout). Sin control,
cualquier desbalance lo lleva a vaciarse o desbordarse. Por eso necesita un PI.

**¿Por qué una PSV si ya tengo el PIC-101?**
El control de proceso y la protección de seguridad deben ser **independientes**.
Si el controlador, la PCV o el transmisor fallan, la PSV (mecánica, sin electrónica)
sigue protegiendo. Lo demuestro con el botón de bloqueo de PCV-101.

**¿Qué pasa si falla la PCV-101 cerrada?**
La presión sube ~5 PSI/s; a los ~11 s llega a 135 PSI y abre la PSV, que la estabiliza
en ~126 PSI. Aparecen las alarmas H (110) y HH (130), esta última solo en el pico.
Al liberar la válvula, PIC-101 recupera los 80 PSI.

**¿Por qué la presión se estabiliza en 126 PSI con la PSV abierta y no en 135?**
Porque la PSV es proporcional a cuánto se pasó del reasiento (121.5). Se alcanza el
equilibrio donde el alivio iguala el gas que entra. Por eso la alarma HH (>130) no
queda activa permanentemente: es coherente con una PSV bien dimensionada.

**¿Qué es el anti-windup y por qué lo necesitas?**
Ver sección 4. Ejemplo: en el bloqueo de PCV, el PI pide 100 % pero la válvula no
responde; sin anti-windup el integrador se dispara y, al liberar, la válvula se abriría
al máximo y la presión caería por debajo del setpoint.

**¿Cómo sintonizaste el PI?**
Por ensayo sobre el simulador con criterios: sin sobrepasar la alarma HH en un surge
(el nivel llega a 58 % y la presión a 88 PSI), con recuperación al setpoint y sin
oscilación. En una planta real usaría una prueba escalón y un método formal.

**¿Por qué las temperaturas en Rankine?**
La ley de gases ideales exige temperatura absoluta. Usar °F daría resultados falsos.

**¿Por qué Euler y Δt = 0.2 s?**
Es simple y suficientemente exacto: las constantes de tiempo del proceso (segundos a
decenas de segundos) son mucho mayores que 0.2 s. Además 5 Hz es fluido para la GUI.

**¿Cómo sabes que el modelo es correcto?**
Tres comprobaciones: (1) el equilibrio coincide con el cálculo a mano (LCV 50 %, PCV
38.8 %); (2) 8 pruebas automáticas (nominal, cambio de caudal, setpoint, surge,
bloqueo/PSV, temperatura, bumpless y 20 minutos de estrés aleatorio sin NaN ni valores
fuera de rango); (3) el comportamiento cualitativo coincide con lo esperado de un
separador real.

**¿Qué mejorarías?**
Lazo de temperatura controlado, ruido y deriva en los transmisores, acción derivativa,
registro histórico a archivo, modelo de dos fases más riguroso y comunicación con un
PLC real (OPC UA / Modbus).

---

## 7. Guion de demostración (≈ 5 minutos)

| Min | Acción | Qué decir |
|---|---|---|
| 0:00 | Ventana en régimen nominal | "Todo estable: nivel 50 %, presión 80 PSI. La PCV está al 38.8 % y la LCV al 50 %, que es el equilibrio calculado." |
| 0:45 | Subir **FT-101** a 1800 BPD | "Entra más crudo y gas. Los PI abren las válvulas y las variables vuelven al setpoint: eso es el término integral." |
| 1:45 | Cambiar **setpoint de nivel** a 65 % | "Cambio de consigna: el LIC-101 reacciona y se estabiliza sin oscilar." |
| 2:30 | **Golpe de flujo (Surge)** | "Bacheo típico de un pozo. El nivel sube pero no llega a alarma HH: el control lo absorbe." |
| 3:15 | **Bloquear PCV-101** | "Simulo una falla del actuador. La presión sube, suenan las alarmas, abre la PSV (roja, con flecha) y limita en ~126 PSI." |
| 4:00 | **Liberar PCV-101** | "El PIC-101 recupera el control y la PSV se reasienta con su histéresis." |
| 4:30 | **PIC-101 a MANUAL** y volver a AUTO | "Transferencia sin salto: la válvula no pega un brinco al volver a automático." |
| 5:00 | Mostrar `prueba_consola.py` | "Todo lo anterior está verificado también con pruebas automáticas." |

**Antes de entrar a la sala:** corre `python3 prueba_consola.py` (debe decir *TODAS LAS
PRUEBAS OK*), pulsa **Reset**, ten la ventana a tamaño completo y el volumen de la
presentación listo. Ensaya el guion **tres veces** con cronómetro.

**Si algo falla en vivo:** pulsa **Reset**. Si la ventana se cierra, vuelve a ejecutar
`python3 main.py`: arranca en régimen estable en 2 segundos.

---

## 8. Hoja de números para memorizar

| Dato | Valor |
|---|---|
| Paso de simulación | 0.2 s (5 Hz) |
| Ventana de tendencias | 60 s (300 muestras) |
| Rangos | FT 0–2000 BPD · TT 60–220 °F · LT 0–100 % · PT 0–150 PSI |
| Alarmas de nivel | LL < 15 · L < 25 · H > 75 · HH > 85 (%) |
| Alarmas de presión | L < 40 · H > 110 · HH > 130 (PSI) |
| PSV-101 | abre 135 PSI · cierra 121.5 PSI |
| PI nivel / presión | Kp 4, Ki 0.2 / Kp 3, Ki 0.3 |
| Inercia térmica | τ = 8 s |
| Surge | caudal al máximo 15 s |
| Equilibrio nominal | LCV 50 % · PCV 38.8 % |
| Con PCV bloqueada | 135 PSI en ~11 s; PSV estabiliza en ~126 PSI |
| Surge con PI activos | nivel máx. 58 %, presión máx. 88 PSI |

---

## 9. Glosario rápido

- **BPD:** barriles por día. **GOR:** relación gas-petróleo.
- **PV / SP:** variable de proceso / setpoint (valor deseado).
- **PI:** controlador proporcional-integral. **Acción directa:** si PV sube, la salida sube.
- **Windup:** acumulación excesiva del integrador con el actuador saturado.
- **Bumpless:** transferencia de modo sin cambio brusco de la salida.
- **PSV:** válvula de seguridad; **blowdown:** diferencia entre presión de apertura y de cierre.
- **ISA-5.1:** norma de identificación de instrumentos (letra de variable + función + número de lazo).
- **LL / L / H / HH:** alarmas bajo-bajo, bajo, alto, alto-alto.
