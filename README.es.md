*[English](README.md) · **Español***

<p align="center"><img src="docs/images/banner.svg" alt="Dibujo de la D200X y la D200H con teclas de colores, un reloj e indicadores del sistema" width="820"></p>

<h1 align="center">Plugin de Ulanzi D200X / D200H para OpenDeck</h1>

<p align="center">Usa tu deck de Ulanzi con <a href="https://github.com/nekename/OpenDeck">OpenDeck</a>, el software libre y gratuito para Stream Deck,<br>en <b>Windows</b>, <b>Linux</b> y <b>macOS</b>. No necesitas Ulanzi Studio.</p>

<p align="center">
  <a href="https://github.com/kastro5/opendeck-ulanzi-d200/releases/latest"><img src="https://img.shields.io/github/v/release/kastro5/opendeck-ulanzi-d200?label=versi%C3%B3n" alt="versión"></a>
  <a href="https://github.com/kastro5/opendeck-ulanzi-d200/releases"><img src="https://img.shields.io/github/downloads/kastro5/opendeck-ulanzi-d200/total?label=descargas" alt="descargas"></a>
  <a href="https://github.com/kastro5/opendeck-ulanzi-d200/actions/workflows/checks.yml"><img src="https://github.com/kastro5/opendeck-ulanzi-d200/actions/workflows/checks.yml/badge.svg?branch=main" alt="Checks"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/kastro5/opendeck-ulanzi-d200?label=licencia" alt="licencia"></a>
</p>

<p align="center"><b><a href="https://github.com/kastro5/opendeck-ulanzi-d200/releases/latest">Descargar</a></b> · <a href="#instalación">Instalación</a> · <a href="#usar-el-deck-en-opendeck">Uso</a> · <a href="#resolución-de-problemas">Resolución de problemas</a> · <a href="CHANGELOG.es.md">Novedades</a></p>

## Qué ofrece

- **Cualquier acción de OpenDeck, venga del plugin que venga,** en las teclas y la
  pantalla ancha, además de las ruletas y los botones laterales de la D200X.
- **Una pantalla ancha útil:** un reloj, cuatro relojes digitales con fecha y día
  de la semana, indicadores de CPU/RAM/GPU o una imagen tuya de fondo.
- **Teclas en vivo fluidas:** solo se redibujan las teclas que cambian, hasta dos
  veces por segundo, así que el resto del deck no parpadea.
- **Pequeñas comodidades:** un borde negro alrededor de las teclas y una opción
  para ignorar las pulsaciones dobles accidentales.
- **Nada más que instalar** en Windows y Linux: la descarga es autónoma.

## Decks soportados

| | Windows 10 / 11 | Linux | macOS |
|---|---|---|---|
| **D200X**: 13 teclas, pantalla ancha, 3 ruletas, 2 botones laterales | probado | soportado | soportado |
| **D200H** (deck dock): 13 teclas, pantalla ancha | probado | soportado | probado |

*Probado* significa que alguien ha usado una versión reciente en ese deck y
sistema. *Soportado* significa que debería funcionar, pero no tenemos noticias
recientes; si usas uno, [cuéntanos qué tal](https://github.com/kastro5/opendeck-ulanzi-d200/issues).

Los dos modelos usan el mismo ID USB (`2207:0019`), así que el plugin no puede
distinguirlos y tienes que elegir el tuyo: con la descarga adecuada o después, en
OpenDeck (ver [Elegir el modelo](#elegir-el-modelo)).

## Instalación

### Windows

No necesitas Python.

1. **Cierra Ulanzi Studio** (`UlanziDeck.exe`, en la bandeja del sistema) y
   desactiva su arranque automático. Controla el mismo dispositivo y se pelearía
   con OpenDeck por él.
2. Instala [OpenDeck](https://github.com/nekename/OpenDeck/releases) y ábrelo
   una vez.
3. Desde la [última versión](https://github.com/kastro5/opendeck-ulanzi-d200/releases/latest),
   descarga el zip de tu modelo: `opendeck-ulanzi-d200h-…zip` o
   `opendeck-ulanzi-d200x-…zip`.
4. Descomprímelo en `%APPDATA%\opendeck\plugins\` (pega esa ruta en la barra de
   direcciones del Explorador). Debe quedar
   `%APPDATA%\opendeck\plugins\io.github.kastro5.ulanzi-d200.sdPlugin\d200x_plugin.exe`.
5. Cierra OpenDeck desde la bandeja y vuelve a abrirlo.

Si Windows SmartScreen o tu antivirus marcan `d200x_plugin.exe`, es porque se
trata de una compilación de PyInstaller sin firmar. Si prefieres no fiarte de un
exe descargado, compílalo tú mismo como se explica abajo.

<details>
<summary><b>Compilarlo desde el código</b></summary>

**Requisitos**

- **OpenDeck** para Windows ([descargas](https://github.com/nekename/OpenDeck/releases)).
  Ábrelo una vez para que cree su carpeta de configuración.
- **Python 3.10 o posterior**, que solo se usa para *compilar* el plugin.
  Descárgalo de [python.org](https://www.python.org/downloads/) o ejecuta
  `winget install Python.Python.3.13`. El plugin compilado es un `.exe`
  autónomo, así que OpenDeck no necesita Python para ejecutarlo.
- **Cierra Ulanzi Studio** (`UlanziDeck.exe`, en la bandeja del sistema) y
  desactiva su arranque automático. Controla el mismo dispositivo y se pelearía
  con OpenDeck por él.

No hace falta ningún driver: Windows deja que cualquier usuario abra el deck.

**Compilar e instalar**

Clona o descarga este repositorio, abre PowerShell en su carpeta y ejecuta:

```powershell
# Si tienes una D200H:
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Model d200h

# Si tienes una D200X:
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Model d200x
```

El script:

1. Crea un entorno de Python privado en `.venv` e instala en él `hidapi`,
   `pillow`, `websockets`, `psutil` y `pyinstaller`. No toca el Python de tu
   sistema.
2. Compila `dist\d200x_plugin.exe`.
3. Copia el plugin a `%APPDATA%\opendeck\plugins\io.github.kastro5.ulanzi-d200.sdPlugin`.
4. Te avisa si Ulanzi Studio u otro plugin de D200 está en marcha.

**Reinicia OpenDeck**

Cierra OpenDeck desde el icono de la bandeja y vuelve a abrirlo. El deck aparece
en el selector de dispositivos de arriba a la izquierda como **Ulanzi D200H** o
**Ulanzi D200X**.

**Otras opciones del instalador**

```powershell
.\install.ps1 -SkipBuild    # reinstala la última compilación sin recompilar
.\install.ps1 -Uninstall    # quita el plugin de OpenDeck
```

`-Model` se recuerda, así que las reinstalaciones lo mantienen salvo que lo
vuelvas a indicar.

</details>

### Linux

No necesitas Python: el zip lleva una compilación de Linux autónoma.

1. De la [última versión](https://github.com/kastro5/opendeck-ulanzi-d200/releases/latest),
   descarga el zip de tu modelo y descomprímelo en la carpeta de plugins de
   OpenDeck: `~/.config/opendeck/plugins/`, o
   `~/.var/app/me.amankhanna.opendeck/config/opendeck/plugins/` si usas el
   Flatpak.
2. **Añade la regla udev.** Por defecto `/dev/hidraw*` solo es accesible para
   root, así que el plugin no ve el deck hasta que la regla le da acceso. La
   regla está en la carpeta del plugin:

   ```sh
   sudo cp ~/.config/opendeck/plugins/io.github.kastro5.ulanzi-d200.sdPlugin/60-ulanzi-d200x.rules /etc/udev/rules.d/
   sudo udevadm control --reload-rules && sudo udevadm trigger
   # después desenchufa y vuelve a enchufar el deck
   ```

3. Reinicia OpenDeck.

<details>
<summary><b>Ejecutarlo desde el código fuente</b></summary>

Python 3 con tres paquetes:

```sh
# Arch / CachyOS
sudo pacman -S python-hidapi python-pillow python-websockets
# Debian / Ubuntu
sudo apt install python3-hid python3-pil python3-websockets
```

Si OpenDeck es la versión Flatpak, instálalos **en el sistema anfitrión**. El
plugin se relanza allí con `flatpak-spawn --host`.

Después añade la regla udev e instala:

```sh
sudo cp 60-ulanzi-d200x.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger
# después desenchufa y vuelve a enchufar el deck

./install.sh             # copia al directorio de plugins de OpenDeck
./install.sh --link      # enlace simbólico, para desarrollo
./install.sh --uninstall
```

Después reinicia OpenDeck.

</details>

La regla usa `TAG+="uaccess"`, que da acceso al usuario con sesión iniciada, en
vez del `MODE="0666"` que sugieren muchas guías y que deja el dispositivo
escribible por todos. Sin systemd-logind, añade `GROUP="input"` a la regla y
únete a ese grupo. `install.sh` comprueba que el nodo del dispositivo sea
escribible y te avisa si no lo es.

El zip de la versión ya trae el modelo elegido. Con `install.sh`, elígelo desde OpenDeck,
como se explica a continuación.

### macOS

En macOS el plugin de Python se ejecuta mediante `launch.sh` (todavía no hay un
binario autónomo para macOS).

1. **Cierra Ulanzi Studio** y desactiva su arranque automático para que no
   compita con OpenDeck por el deck.
2. Instala [OpenDeck](https://github.com/nekename/OpenDeck/releases) y ábrelo
   una vez.
3. Crea un entorno virtual de Python 3 para el plugin e instala sus
   dependencias:

   ```sh
   python3 -m venv "$HOME/.local/share/opendeck-ulanzi-d200/venv"
   "$HOME/.local/share/opendeck-ulanzi-d200/venv/bin/pip" install hidapi pillow websockets psutil
   ```

   OpenDeck arranca los plugins gráficos con un `PATH` mínimo, así que
   `launch.sh` busca automáticamente
   `$HOME/.local/share/opendeck-ulanzi-d200/venv/bin/python3` (puedes cambiarlo
   con la variable de entorno `D200X_PYTHON`).
4. De la [última versión](https://github.com/kastro5/opendeck-ulanzi-d200/releases/latest),
   descarga el zip de tu modelo (o clona este repositorio) y coloca
   `io.github.kastro5.ulanzi-d200.sdPlugin` en
   `~/Library/Application Support/opendeck/plugins/`.
5. Cierra OpenDeck y vuelve a abrirlo.

No hace falta ningún driver. Si instalaste desde el código fuente en vez de un
zip de versión específico de tu modelo, elige el modelo en OpenDeck (ver
[Elegir el modelo](#elegir-el-modelo)).

### Actualizar

1. Cierra OpenDeck.
2. Sustituye la carpeta `io.github.kastro5.ulanzi-d200.sdPlugin` por la del zip
   nuevo. Si usas un `wide_background.png`, cópialo antes.
3. Abre OpenDeck.

OpenDeck guarda tus teclas y ajustes fuera de esa carpeta, así que se conservan.

**Desde una versión anterior a la 1.4.0:** la carpeta del plugin
pasó a ser `io.github.kastro5.ulanzi-d200.sdPlugin` (era
`dev.kastro5.ulanzi-d200.sdPlugin` en la 1.3.x y `com.ulanzi.d200x.sdPlugin`
antes). Borra la carpeta antigua (o quita el plugin antiguo en la pestaña Plugins
de OpenDeck), porque los dos reclamarían el deck. Los ajustes de modelo y de
pantalla ancha se recuperan solos, y tus teclas se quedan como estaban; solo la
acción **Wide screen**, si la tenías puesta, hay que volver a ponerla.

## Elegir el modelo

El plugin necesita saber si controla una D200X (con ruletas y botones laterales)
o una D200H (solo teclas). Hay dos formas de indicarlo:

- **Al instalar (Windows):** `install.ps1 -Model d200h` o `-Model d200x`. Esto
  escribe `defaults.json` junto al plugin. Sin él, el plugin supone que es una
  D200X.
- **Desde OpenDeck:**
  1. Busca **Wide screen** en la categoría *Ulanzi D200* de la lista de acciones
     de la derecha.
  2. **Arrástrala** a una tecla. Hacer clic en la lista no hace nada.
  3. Haz clic en esa tecla de la cuadrícula. Sus ajustes aparecen debajo de la
     cuadrícula.
  4. Elige el modelo en **Modelo**.
  5. **Reinicia OpenDeck.** El plugin cambia al momento, pero el editor de
     OpenDeck se queda en el dispositivo anterior y muestra una cuadrícula vacía
     hasta que lo reinicias.

El modelo elegido en OpenDeck tiene prioridad sobre el del instalador. Cada
modelo es un dispositivo distinto en OpenDeck (`ulanzi-d200x` / `ulanzi-d200h`)
con sus propios perfiles, así que al cambiar no se conserva la configuración de
las teclas.

## Usar el deck en OpenDeck

<p align="center"><img src="docs/images/layout.svg" alt="Números de las teclas: 0 a 12 en las pantallas cuadradas, 13 en la ancha y, en la D200X, los botones laterales 1 y 2 y las ruletas 1 a 3" width="360"></p>

El deck aparece como una cuadrícula de 5 × 3, numerada desde 0. La fila inferior
del dibujo solo existe en la D200X.

| En el deck | En OpenDeck | Notas |
|---|---|---|
| 13 pantallas cuadradas | teclas 0–12 | iconos escalados a la pantalla de 196×196 |
| la pantalla ancha (abajo a la derecha) | **tecla 13** | pon aquí su acción, no en la 14 |
| — | tecla 14 | sin uso, es la mitad derecha de la pantalla ancha |
| 3 ruletas (D200X) | encoders 1–3 | giro y pulsación |
| 2 botones laterales (D200X) | touchpoints 1–2 | solo botones, sin pantalla |

### La pantalla ancha

Por defecto la pantalla ancha muestra el **reloj** del propio deck. Para
cambiarlo, arrastra la acción **Wide screen** sobre ella, haz clic y elige un
modo:

| Modo | Qué muestra la pantalla |
|---|---|
| **Reloj** (por defecto) | el reloj integrado en el dispositivo |
| **Reloj digital** | un reloj digital grande, como el que ofrece Ulanzi Studio |
| **Reloj digital con fecha** / **con día de la semana** / **con fecha y día de la semana** | lo mismo, con la fecha y/o el día de la semana debajo |
| **Monitor del sistema** | indicadores de CPU, RAM y GPU que el plugin actualiza cada 2 s |
| **Apagada** | negro |

<p align="center"><img src="docs/images/settings.png" alt="Los ajustes de la acción Wide screen: modo, modelo, borde de las teclas y pulsaciones dobles (en inglés)" width="480"></p>

El ajuste es global: se aplica aunque la acción no esté en la pantalla ancha. Si
pones **cualquier otra** acción en la tecla 13, la pantalla ancha muestra su
icono, con bandas negras para que no se deforme. En ambos casos, pulsar la
pantalla ancha dispara la tecla 13.

Los relojes digitales escriben la fecha y el día de la semana en el idioma de
OpenDeck (inglés, alemán o español; si no, en inglés).

El monitor del sistema obtiene CPU y RAM del sistema operativo. La carga de la
GPU sale de `nvidia-smi` en tarjetas NVIDIA, o de `gpu_busy_percent` en tarjetas
AMD con Linux. Con otras GPU el indicador marca 0.

**Imagen de fondo.** Pon una imagen llamada `wide_background.png` en la carpeta
del plugin y reinicia OpenDeck: los relojes y los indicadores se dibujan encima.
Sirve cualquier tamaño; se escala y recorta para cubrir la pantalla (458×196).
Guarda una copia en otro sitio, porque reinstalar el plugin reemplaza su carpeta.

### Borde de las teclas

Las imágenes que llenan todo su cuadrado llegan justo hasta el borde de la
pantalla de la tecla. Los ajustes de la acción **Wide screen** tienen también
**Borde de las teclas** (ninguno, fino, medio, ancho): un borde negro de 0, 4, 8
o 12 píxeles alrededor de la imagen de cada tecla, salvo la pantalla ancha. Es
global, como el modo.

### Ignorar pulsaciones dobles

Es fácil pulsar dos veces una tecla que abre otra página, porque el deck muestra
la página nueva solo tras un momento; la segunda pulsación dispara lo que la
página nueva tiene en el mismo sitio. **Ignorar pulsaciones dobles**, en los
ajustes de la acción **Wide screen**, descarta una segunda pulsación de la misma
tecla en menos de 0,4, 0,8 o 1,2 s. Está desactivado por defecto, porque también
descarta pulsaciones rápidas intencionadas, como volumen o deshacer, y es global,
como el modo.

### Brillo

El ajuste de brillo de OpenDeck y la acción **Device Brightness** se pasan
directamente al deck.

## Limitaciones conocidas

- **La pantalla ancha no puede ser una sola tecla grande en el editor de
  OpenDeck.** OpenDeck dibuja todos los dispositivos como una cuadrícula
  uniforme de teclas cuadradas, y un plugin no puede fusionar celdas. Así que la
  pantalla ancha es la tecla 13, con una tecla 14 vacía al lado. En el deck es
  una sola pantalla. Arreglarlo requiere cambiar OpenDeck.
  [El PR #359 de OpenDeck](https://github.com/nekename/OpenDeck/pull/359)
  propone que los plugins describan su distribución exacta, y este plugin ya la
  envía: la tecla 13 como una sola tecla doble y los botones laterales a media
  altura. OpenDeck sin modificar la ignora. Una versión con #359 debería dibujar
  el deck correctamente sin actualizar el plugin.
- **Los botones laterales de la D200X tienen su propia fila** en el editor, a
  tamaño completo, en vez de ir junto a las ruletas. Es la misma limitación de
  diseño de OpenDeck.
- **Los iconos se envían en paquetes.** El firmware solo acepta iconos en un
  paquete ZIP (ver [Cómo funciona](docs/how-it-works.es.md)), así que el deck se
  actualiza como mucho cada 0,5 s, por rápido que cambie una tecla.
- **Solo un programa puede controlar el deck.** Cierra Ulanzi Studio y no
  instales un segundo plugin de D200, como `com.glmagalhaes.ulanzi.d200.sdPlugin`.

## Resolución de problemas

**El deck no aparece en OpenDeck**

- *Windows:* asegúrate de que Ulanzi Studio esté cerrado del todo (mira la
  bandeja) y reinicia OpenDeck. Busca `Deck connected` en el log del plugin (ver
  abajo).
- *Linux:* casi siempre es la regla udev. Instálala y después desenchufa y
  vuelve a enchufar el deck.
- Comprueba que el plugin esté en la carpeta de plugins de OpenDeck
  (`%APPDATA%\opendeck\plugins` en Windows, `~/.config/opendeck/plugins` en
  Linux, `~/Library/Application Support/opendeck/plugins` en macOS) y que hayas
  reiniciado OpenDeck tras instalarlo.

**La cuadrícula está vacía tras cambiar el modelo.** Reinicia OpenDeck. Su
editor no sigue a un dispositivo que se cambia mientras está abierto.

**Distribución equivocada (ruletas en una D200H o ninguna en una D200X).**
Indica el modelo: ver [Elegir el modelo](#elegir-el-modelo).

**Las pantallas no cambian.** Busca `Pushed icon bundle` en el log. Si aparece
pero el deck no se actualiza, otro programa está hablando con el deck.

**El indicador de GPU se queda en 0.** Tu GPU no es NVIDIA (ni AMD en Linux).
Ver [La pantalla ancha](#la-pantalla-ancha).

### Logs

| Plataforma | Log del plugin |
|---|---|
| Windows | `%LOCALAPPDATA%\opendeck\logs\plugins\io.github.kastro5.ulanzi-d200.sdPlugin.log` |
| Linux (nativo) | `~/.local/share/opendeck/logs/plugins/io.github.kastro5.ulanzi-d200.sdPlugin.log` |
| Linux (Flatpak) | `~/.var/app/me.amankhanna.opendeck/data/opendeck/logs/plugins/io.github.kastro5.ulanzi-d200.sdPlugin.log` |
| macOS | `~/Library/Logs/opendeck/plugins/io.github.kastro5.ulanzi-d200.sdPlugin.log` |

Define la variable de entorno `D200X_DEBUG=1` antes de abrir OpenDeck para
obtener logs detallados.

¿Sigue sin funcionar? [Abre una incidencia](https://github.com/kastro5/opendeck-ulanzi-d200/issues/new/choose) con el modelo
de tu deck, tu sistema y el log del plugin.

## Desarrollo y contribuciones

- [Cómo funciona](docs/how-it-works.es.md): cómo habla el plugin con el deck, y el
  protocolo.
- [MAINTAINING.md](MAINTAINING.md) (en inglés): la estructura del repositorio y
  cómo probar, revisar y publicar.

Los pull requests son bienvenidos. Indica en qué deck y sistema has probado el
cambio.

## Créditos y licencia

- Plugin original y trabajo sobre el protocolo, para la D200X en Linux:
  [edubox/opendeck-ulanzi-d200x](https://github.com/edubox/opendeck-ulanzi-d200x),
  del que este es un fork.
- Soporte para Windows y la D200H: este fork.
- Relojes digitales, borde de las teclas, redibujado solo de lo que cambia,
  pulsaciones dobles e imagen de fondo:
  [TheBigS1981](https://github.com/TheBigS1981).
- Soporte para macOS: [comicchang](https://github.com/comicchang).
- [OpenDeck](https://github.com/nekename/OpenDeck), de nekename.

Licencia **GNU GPL v3.0**, la misma que el original. Ver [LICENSE](LICENSE). Sin
relación con Ulanzi.
