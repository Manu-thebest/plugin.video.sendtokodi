"""
resolver.py v1.1.0
Resuelve URLs a streams reproducibles.

Orden de intento:
  1. yt-dlp con cookies (si están configuradas)
  2. yt-dlp sin cookies
  3. Scraper generico: busca <video src>, .mp4/.m3u8 en el HTML
"""

import re
import xbmc
import xbmcaddon


def _get_settings():
    addon = xbmcaddon.Addon()
    return {
        'cookies_enabled': addon.getSetting('cookies_enabled') == 'true',
        'cookies_path':    addon.getSetting('cookies_path') or '/storage/cookies.txt',
        'ydl_format':      addon.getSetting('ydl_format') or 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
        'generic_scraper': addon.getSetting('generic_scraper') != 'false',
        'user_agent':      addon.getSetting('user_agent') or 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    }


def resolve_url(url):
    _fix_strptime_kodi()
    import yt_dlp
    import os

    DIRECT_EXTS = ('.mp4', '.mkv', '.avi', '.mov', '.m4v',
                   '.webm', '.ts', '.m3u8', '.mpd', '.flv')
    if any(url.split('?')[0].lower().endswith(e) for e in DIRECT_EXTS):
        return url, url.rstrip('/').split('/')[-1], ''

    cfg = _get_settings()

    # ── Opciones base de yt-dlp ───────────────────────────────────────────────
    ydl_opts = {
        'quiet':          True,
        'no_warnings':    True,
        'skip_download':  True,
        'noplaylist':     True,
        'format':         cfg['ydl_format'],
        'socket_timeout': 20,
        'http_headers':   {'User-Agent': cfg['user_agent']},
    }

    # Cookies: archivo Netscape (exportado desde extensión de navegador)
    if cfg['cookies_enabled']:
        cpath = cfg['cookies_path']
        if os.path.isfile(cpath):
            ydl_opts['cookiefile'] = cpath
            xbmc.log('[SendToKodi] Using cookies: ' + cpath, xbmc.LOGINFO)
        else:
            xbmc.log('[SendToKodi] Cookie file not found: ' + cpath, xbmc.LOGWARNING)

    # ── Intento 1: yt-dlp ─────────────────────────────────────────────────────
    try:
        stream, title, thumbnail = _try_ytdlp(url, ydl_opts)
        if stream:
            return stream, title, thumbnail
    except yt_dlp.utils.DownloadError as e:
        err = str(e)
        xbmc.log('[SendToKodi] yt-dlp error: ' + err, xbmc.LOGWARNING)

        # Si pide login y tenemos cookies, ya las usamos — no hay más que hacer con yt-dlp
        # Si NO tenemos cookies, sugerir al usuario que las configure
        if 'authentication' in err.lower() or 'login' in err.lower() or 'cookies' in err.lower():
            if not cfg['cookies_enabled']:
                raise RuntimeError(
                    'Este sitio requiere estar logueado.\n\n'
                    'Exporta las cookies de tu navegador con la extension\n'
                    '"Get cookies.txt LOCALLY" y configura la ruta en\n'
                    'SendToKodi > Ajustes > Cookies.'
                )
            raise RuntimeError('Login requerido. Comprueba que las cookies sean validas.')

        # Si yt-dlp no soporta el sitio, intentar scraper
        if cfg['generic_scraper']:
            xbmc.log('[SendToKodi] yt-dlp unsupported, trying generic scraper', xbmc.LOGINFO)
        else:
            raise

    except Exception as e:
        xbmc.log('[SendToKodi] yt-dlp exception: ' + str(e), xbmc.LOGWARNING)
        if not cfg['generic_scraper']:
            raise

    # ── Intento 2: scraper generico ───────────────────────────────────────────
    if cfg['generic_scraper']:
        xbmc.log('[SendToKodi] Trying generic scraper for: ' + url, xbmc.LOGINFO)
        stream, title, thumbnail = _generic_scraper(url, cfg['user_agent'])
        if stream:
            return stream, title, thumbnail

    raise RuntimeError('No se pudo encontrar un video en: ' + url)


def _try_ytdlp(url, ydl_opts):
    import yt_dlp

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    if info.get('_type') == 'playlist' or 'entries' in info:
        entries = list(info.get('entries') or [])
        info = entries[0] if entries else info

    stream = info.get('url') or info.get('manifest_url')

    if not stream:
        formats = info.get('formats') or []
        for fmt in reversed(formats):
            if fmt.get('url'):
                stream = fmt['url']
                break

    title     = info.get('title') or 'Video'
    thumbnail = info.get('thumbnail') or ''

    xbmc.log('[SendToKodi] yt-dlp resolved: ' + title, xbmc.LOGINFO)
    return stream, title, thumbnail


def _generic_scraper(url, user_agent):
    """
    Descarga la página y busca URLs de video mediante patrones comunes:
    - <video src="...">
    - <source src="...">
    - jwplayer / videojs setup con file: "..."
    - Variables JS con .mp4 / .m3u8
    - og:video meta tag
    - Iframes con reproductores conocidos
    """
    from urllib.request import urlopen, Request
    from urllib.error import URLError
    import html

    headers = {
        'User-Agent':      user_agent,
        'Accept':          'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.5',
        'Referer':         url,
    }

    try:
        req = Request(url, headers=headers)
        with urlopen(req, timeout=20) as r:
            raw = r.read(512 * 1024)  # Leer max 512KB
            # Detectar encoding
            content_type = r.headers.get('Content-Type', '')
            encoding = 'utf-8'
            if 'charset=' in content_type:
                encoding = content_type.split('charset=')[-1].split(';')[0].strip()
            try:
                page = raw.decode(encoding, errors='replace')
            except Exception:
                page = raw.decode('utf-8', errors='replace')
    except URLError as e:
        raise RuntimeError('Error descargando pagina: ' + str(e))

    # Patrones de busqueda ordenados por prioridad
    patterns = [
        # <video src="..."> o <source src="...">
        r'<(?:video|source)[^>]+src=["\']([^"\']+\.(?:mp4|m3u8|webm|mkv|flv)[^"\']*)["\']',
        # og:video
        r'<meta[^>]+property=["\']og:video["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:video["\']',
        # JWPlayer / VideoJS file: "..."
        r'["\']?file["\']?\s*[:=]\s*["\']([^"\']+\.(?:mp4|m3u8|webm|flv)[^"\']*)["\']',
        # Variables JS con URLs de video
        r'["\']?(https?://[^"\']+\.(?:mp4|m3u8|webm|mkv|flv)[^"\'?\s]*)["\']?',
        # data-src con video
        r'data-(?:src|video|file)=["\']([^"\']+\.(?:mp4|m3u8|webm)[^"\']*)["\']',
    ]

    found_urls = []
    for pattern in patterns:
        matches = re.findall(pattern, page, re.IGNORECASE)
        for m in matches:
            m = html.unescape(m).strip()
            if m.startswith('//'):
                m = 'https:' + m
            if m.startswith('http') and len(m) > 10:
                # Filtrar URLs de imágenes y recursos no-video
                if not any(ext in m.lower() for ext in ['.jpg', '.png', '.gif', '.css', '.js', '.ico']):
                    if m not in found_urls:
                        found_urls.append(m)

    if not found_urls:
        # Intentar buscar iframes con reproductores conocidos y resolverlos con yt-dlp
        iframe_pattern = r'<iframe[^>]+src=["\']([^"\']+)["\']'
        iframes = re.findall(iframe_pattern, page, re.IGNORECASE)
        for iframe_url in iframes:
            if iframe_url.startswith('//'):
                iframe_url = 'https:' + iframe_url
            if iframe_url.startswith('http'):
                known_players = ['youtube', 'vimeo', 'dailymotion', 'rumble',
                                 'streamtape', 'doodstream', 'mixdrop']
                if any(p in iframe_url.lower() for p in known_players):
                    xbmc.log('[SendToKodi] Found iframe player: ' + iframe_url, xbmc.LOGINFO)
                    try:
                        import yt_dlp
                        ydl_opts = {
                            'quiet': True, 'no_warnings': True,
                            'skip_download': True, 'noplaylist': True,
                        }
                        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                            info = ydl.extract_info(iframe_url, download=False)
                        stream = info.get('url') or info.get('manifest_url')
                        if stream:
                            title = info.get('title') or 'Video'
                            thumb = info.get('thumbnail') or ''
                            xbmc.log('[SendToKodi] iframe resolved: ' + title, xbmc.LOGINFO)
                            return stream, title, thumb
                    except Exception as e:
                        xbmc.log('[SendToKodi] iframe resolve failed: ' + str(e), xbmc.LOGWARNING)
        return None, None, None

    # Usar la primera URL encontrada
    stream = found_urls[0]
    xbmc.log('[SendToKodi] Generic scraper found: ' + stream[:100], xbmc.LOGINFO)

    # Intentar extraer título del <title> de la página
    title_match = re.search(r'<title[^>]*>([^<]+)</title>', page, re.IGNORECASE)
    title = html.unescape(title_match.group(1).strip()) if title_match else 'Video'

    # Intentar extraer thumbnail de og:image
    thumb_match = re.search(
        r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
        page, re.IGNORECASE)
    thumbnail = thumb_match.group(1) if thumb_match else ''

    return stream, title, thumbnail


def _fix_strptime_kodi():
    """El Python de Kodi puede tener datetime.datetime.strptime roto
    (TypeError: 'NoneType' object is not callable). Se sustituye solo para
    yt-dlp, usando _strptime._strptime_datetime, que si funciona."""
    import datetime as _real
    try:
        _real.datetime.strptime('2026-10-20', '%Y-%m-%d')
        return
    except Exception:
        pass
    import types

    class _DT(_real.datetime):
        @classmethod
        def strptime(cls, date_string, fmt='%a %b %d %H:%M:%S %Y'):
            import _strptime
            return _strptime._strptime_datetime(cls, date_string, fmt)

    shim = types.ModuleType('datetime')
    for k, v in vars(_real).items():
        if not k.startswith('__'):
            setattr(shim, k, v)
    shim.datetime = _DT
    try:
        import yt_dlp.utils._utils as _u
        _u.dt = shim
        xbmc.log('[SendToKodi] strptime de Kodi roto: arreglo aplicado a yt-dlp', xbmc.LOGINFO)
    except Exception as e:
        xbmc.log('[SendToKodi] no se pudo arreglar strptime: ' + str(e), xbmc.LOGWARNING)

