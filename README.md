# plugin.video.sendtokodi (v1.1.3)

Add-on de Kodi que reproduce en el televisor cualquier enlace de vídeo que se le mande por HTTP.
Resuelve la URL con **yt-dlp** embebido y la abre en el reproductor de Kodi.

Pensado para mandar enlaces desde el móvil (HTTP Shortcuts, Yatse, un navegador, `curl`…) a Kodi:
YouTube, X/Twitter, Reddit, Twitch, TikTok, webs de vídeo en general y enlaces directos `.mp4`/`.m3u8`.

## Funciones

- Servidor HTTP propio en el puerto **8765** (configurable), arranca con Kodi.
- Resolución por yt-dlp, con **soporte de cookies** para contenido que exige sesión
  (vídeos restringidos por edad, bloqueados o protegidos).
- Si yt-dlp falla, scraper genérico que busca `<video src>`, `.mp4`, `.m3u8`, `.mpd` en el HTML.
- Enlaces directos a ficheros de vídeo se abren tal cual, sin resolver.
- Ajuste de formato y de *User-Agent*.

## Instalación

1. Descarga el ZIP de la última *release*.
2. Kodi → Ajustes → Add-ons → Instalar desde archivo ZIP.
3. Reinicia Kodi (o al menos el servicio) para que arranque el servidor.

yt-dlp no viene incluido en el repositorio. Al primer uso, si no está instalado en el sistema,
el add-on descarga el *wheel* oficial de PyPI dentro de `resources/lib` y lo usa desde ahí.

## Uso

Con el add-on activo, desde cualquier equipo de la red:

```bash
curl "http://IP_DE_KODI:8765/play?url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3DXXXX"
```

También admite `POST /play` con `{"url": "..."}` en JSON o `url=...` en formulario.
`GET /ping` responde `pong` para comprobar que el servidor está vivo.
En el propio Kodi, el add-on tiene un menú para pegar la URL a mano.

## Ajustes

- **Puerto servidor HTTP**: por defecto 8765.
- **Iniciar servidor al arrancar Kodi**: por defecto sí.
- **Usar archivo de cookies** + **ruta del archivo**: fichero en formato Netscape
  (`cookies.txt` exportado con una extensión del navegador, por ejemplo).
  Ejemplo de ruta en LibreELEC: `/storage/cookies.txt`; en un Kodi flatpak, dentro de
  `~/.var/app/tv.kodi.Kodi/data/`.
- **Formato yt-dlp**: por defecto
  `bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best`.
- **Scraper genérico**: activado por defecto.
- **User-Agent**: navegador simulado por defecto.

El fichero de cookies **nunca** se sube a este repositorio: es un dato de sesión personal.
Cópialo tú en el equipo donde corre Kodi y dale permisos `600`.

## Nota: `datetime.strptime` roto en el Python de Kodi

En algunas instalaciones de Kodi (LibreELEC, según la versión de Python embebida) el
intérprete tiene `datetime.datetime.strptime` roto: el puntero cacheado a
`_strptime._strptime_datetime` queda en `None` y la llamada lanza
`TypeError: 'NoneType' object is not callable`. yt-dlp lo usa al leer fechas
(por ejemplo `created_at` de un tuit), así que fallaba solo dentro de Kodi y no desde la shell.

El add-on incluye `_fix_strptime_kodi()` en `resources/lib/resolver.py`: comprueba si
`strptime` funciona y, solo si está roto, sustituye el módulo `datetime` que ve yt-dlp por
un envoltorio que delega en `_strptime._strptime_datetime` (que sí funciona).
Si el intérprete está bien, no hace nada.

## Seguridad

El servidor escucha en `0.0.0.0`: cualquier equipo de la red local puede pedirle que abra
un enlace. No lo expongas a Internet.

## Licencia

GPL-2.0-only.

## Cambios

### 1.1.3
- Con `.m3u8` se usa `inputstream.adaptive` (ruta limpia y cabeceras en
  `manifest_headers` / `stream_headers`): si el HLS trae trozos con tiempos que
  no empiezan en cero, el reproductor normal abria el video "ya empezado" y sin
  poder adelantar.
- Parar lo que se este reproduciendo antes de abrir el enlace nuevo: si no,
  Kodi arrancaba el nuevo con el reloj del anterior (duracion 0:00).
- Sin cuadro de progreso al resolver: dos enlaces seguidos abrian dos dialogos
  ocupados y Kodi se cerraba ("Logic error due to two concurrent busydialogs").
- El servicio ignora un envio que llegue mientras se resuelve el anterior.

### 1.1.2
- Scraper generico: lee hasta 4 MB de la pagina (antes 512 KB), entiende las URLs con
  barras escapadas de los reproductores JS y se queda con la URL completa, con su firma.
- Elige la mejor calidad que anuncie la URL (1080p/720p/480p) y descarta gifs.
- Devuelve el enlace con `|Referer=<origen>&User-Agent=<ua>`, que muchos CDN exigen
  (sin eso dan 404/412).
- Si el m3u8 es un playlist maestro, baja a la playlist de media (la de mas BANDWIDTH):
  con el maestro Kodi calcula mal la duracion y se le va el reloj.
