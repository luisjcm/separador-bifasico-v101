# Simulador HMI/SCADA de Separador Bifásico (V-101)

Simulador en Python de un separador bifásico horizontal petrolero (V-101) con
dinámica de proceso en tiempo real, lazos de control PI, alarmas y válvula de
seguridad. Proyecto final del Diplomado de Instrumentación Industrial y Petrolera.

## Instrumentación (ISA-5.1)

| Tag | Descripción |
|---|---|
| FT-101 | Transmisor de flujo de entrada (0–2000 BPD) |
| TT-101 | Transmisor de temperatura (60–220 °F) |
| LT-101 / LIC-101 | Transmisor y controlador PI de nivel (0–100 %) |
| LCV-101 | Válvula de control de nivel (descarga de crudo) |
| PT-101 / PIC-101 | Transmisor y controlador PI de presión (0–150 PSI) |
| PCV-101 | Válvula de control de presión (salida de gas) |
| PSV-101 | Válvula de seguridad (abre a 135 PSI) |

## Estado del proyecto

- [x] Configuración y constantes (`config.py`)
- [x] Modelo físico: balances de nivel y presión, efecto térmico, PI con
      anti-windup, PSV con histéresis, perturbaciones y alarmas (`modelo_fisico.py`)
- [x] Pruebas de consola (`prueba_consola.py`)
- [ ] Interfaz HMI con sinóptico animado y tendencias (`interfaz.py`)
- [ ] Punto de entrada (`main.py`)

## Instalación

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

En Ubuntu puede hacer falta: `sudo apt install python3-tk`

## Uso

Validar el modelo sin interfaz gráfica:

```bash
python3 prueba_consola.py
```

## Estructura

```
config.py          Constantes, tags ISA-5.1, límites de alarma, colores
modelo_fisico.py   Motor de simulación (dt = 0.2 s) y controladores PI
prueba_consola.py  Banco de pruebas del modelo
```

## Licencia

MIT. Ver [LICENSE](LICENSE).