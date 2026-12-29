*[README](../README.es.md) · [English](how-it-works.md) · **Español***

# Cómo funciona

Todo el plugin es un único archivo de Python,
[`d200x_plugin.py`](../io.github.kastro5.ulanzi-d200.sdPlugin/d200x_plugin.py). OpenDeck lo
arranca y se comunica con él por websocket usando el protocolo de plugins de
Stream Deck. El plugin habla con el deck por HID USB en bruto.

**Imágenes.** OpenDeck dibuja cada tecla como un JPEG y lo envía con `setImage`.
El firmware del deck no acepta imágenes por tecla: solo acepta un **paquete
ZIP** con un `manifest.json` e iconos, enviado en paquetes de 1024
bytes. Así que el plugin:

1. escala cada imagen a 196×196 y la guarda en caché;
2. junta los cambios de 0,35 s en un solo paquete y envía como mucho un paquete
   cada 0,5 s (`D200X_MIN_INTERVAL` lo cambia). Tras un cambio de página envía la
   nueva en cuanto han llegado sus imágenes;
3. mete en el paquete solo las teclas cuyo icono ha cambiado: una tecla nombrada
   en el paquete se redibuja y una que se queda fuera conserva su imagen, así que
   una tecla en vivo no hace parpadear a las demás;
4. rellena el ZIP hasta que ningún byte `0x00` o `0x7c` caiga en el límite de un
   paquete, para esquivar un fallo de lectura del firmware.

Tras una reconexión o un reinicio del firmware se vuelven a enviar todas las
teclas. Si el deck sigue reiniciándose, esos paquetes completos se espacian, de
10 s hasta 5 min.

Mientras el firmware dibuja él mismo la pantalla ancha (reloj o monitor), esa
celda se deja fuera del paquete para que no parpadee en cada actualización.

**Entrada.** Las pulsaciones de teclas, los giros y las pulsaciones de las
ruletas llegan como reports HID de entrada. El hilo HID las espera con una
lectura bloqueante que expira cada 100 ms, así que un deck en reposo apenas
consume CPU. Se reenvían a OpenDeck como
`keyDown`/`keyUp` y `encoderChange`/`encoderDown`/`encoderUp`.

**Señal de vida.** El firmware vuelve a su logo de arranque si el host pasa
menos de un minuto sin enviar nada. Siempre que el plugin lleva 5 s sin
escribir, reenvía el brillo actual, lo que mantiene el deck activo sin
redibujar nada.

**Reconexiones.** El deck reinicia brevemente su conexión USB mientras
descomprime un paquete grande. El plugin vuelve a abrir el dispositivo sin
avisar y solo le dice a OpenDeck que el deck ha desaparecido tras 30 s de
ausencia. Al reconectar reenvía los iconos que tiene en caché.

## Diferencias en Windows y macOS

- **Byte de report ID.** El descriptor HID del deck no usa report IDs y sus
  reports son de 1024 bytes. En Linux (hidraw) el plugin escribe los 1024 bytes tal
  cual. Windows y macOS exigen un byte inicial de report ID, así que cada escritura
  se envía como `0x00` + 1024 bytes. Sin él, hidapi toma la cabecera `0x7c` como ID
  y los datos se desplazan un byte. Windows quita el ID de las lecturas; macOS puede
  devolverlo, así que lo quita el plugin.
- **Elección de interfaz.** El deck tiene dos interfaces HID: la 0 es el canal
  del fabricante y la 1 es un teclado de arranque que Windows bloquea. El plugin
  abre la interfaz 0. macOS puede no indicar el número de interfaz, así que el
  teclado también se reconoce por su uso HID y se descarta.
- **Estadísticas del sistema.** Sin `/proc`, la CPU y la RAM salen de `psutil`.
- **Empaquetado.** En Windows, OpenDeck ejecuta directamente el `CodePathWin` del
  plugin, así que se distribuye como un `.exe` de consola compilado con
  PyInstaller. En macOS, `launch.sh` ejecuta el script de Python desde su propio
  entorno virtual. En ambos casos, stderr va al log de plugins de OpenDeck.

## Referencia del protocolo

Cada paquete mide 1024 bytes: cabecera `7c 7c`, un comando de 2 bytes en
big-endian, la longitud de los datos en 4 bytes little-endian y después los
datos.

| Comando | Valor | Uso |
|---|---|---|
| `SET_BUTTONS` | `0x0001` | paquete ZIP con iconos y manifest |
| `GETBASE` | `0x0003` | se envía al conectar, como hace Ulanzi Studio; el deck responde con `0x0303` y un JSON que incluye la versión del firmware |
| `SET_SMALL_WINDOW` | `0x0006` | pantalla ancha: `modo\|cpu\|ram\|HH:MM:SS\|gpu`, más una marca de 12/24 h y un sufijo; modo `0` estadísticas, `1` reloj, `2` imagen, `200`–`203` relojes digitales |
| `SET_BRIGHTNESS` | `0x000a` | `0`–`100`, en ASCII |
| `SET_LABEL_STYLE` | `0x000b` | fuente y color de las etiquetas (los títulos se ocultan; OpenDeck los dibuja en la imagen) |
| `IN_BUTTON` | `0x0101` / `0x0102` | entrada desde el deck |

Índices de hardware de la entrada: pantallas `0`–`13`, botones laterales
`15`/`16`, ruletas `17`/`18`/`19`. Byte de evento de ruleta: `0` soltar,
`1` pulsar, `2` girar a la izquierda, `3` girar a la derecha.
