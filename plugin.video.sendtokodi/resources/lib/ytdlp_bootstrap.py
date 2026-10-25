import os
import sys


def ensure_ytdlp(addon_path):
    lib_path = os.path.join(addon_path, 'resources', 'lib')

    if _try_import():
        return
    _add(lib_path)
    if _try_import():
        return

    for p in [
        '/usr/lib/python3/dist-packages',
        '/usr/lib/python3.12/dist-packages',
        '/usr/lib/python3.11/dist-packages',
        '/usr/local/lib/python3.12/site-packages',
        '/usr/local/lib/python3.11/site-packages',
    ]:
        if os.path.isdir(p):
            _add(p)
            if _try_import():
                return

    _download_wheel(lib_path)
    _add(lib_path)

    if not _try_import():
        raise RuntimeError(
            'yt-dlp no disponible tras la instalacion.\n'
            'Reinicia Kodi e intentalo de nuevo.'
        )


def _try_import():
    try:
        import yt_dlp  # noqa
        return True
    except ImportError:
        return False


def _add(p):
    if p not in sys.path:
        sys.path.insert(0, p)


def _get_pypi_wheel_url():
    """Obtiene la URL del wheel desde PyPI (siempre tiene .whl, GitHub no)."""
    import json
    from urllib.request import urlopen, Request

    req = Request(
        'https://pypi.org/pypi/yt-dlp/json',
        headers={'User-Agent': 'Mozilla/5.0'}
    )
    with urlopen(req, timeout=20) as r:
        data = json.loads(r.read().decode())

    version = data['info']['version']
    for u in data['urls']:
        if u['filename'].endswith('.whl') and 'py3-none-any' in u['filename']:
            return version, u['url']

    raise RuntimeError('No se encontro el wheel de yt-dlp en PyPI')


def _download_wheel(lib_path):
    import zipfile
    import shutil
    import xbmc
    import xbmcgui
    from urllib.request import urlopen, Request
    from urllib.error import URLError

    dlg = xbmcgui.DialogProgress()
    dlg.create('SendToKodi', 'Instalando yt-dlp...')

    try:
        dlg.update(5, 'Consultando version en PyPI...')
        xbmc.log('[SendToKodi] Fetching yt-dlp from PyPI...', xbmc.LOGINFO)

        try:
            version, wheel_url = _get_pypi_wheel_url()
            xbmc.log('[SendToKodi] yt-dlp ' + version + ': ' + wheel_url, xbmc.LOGINFO)
        except Exception as e:
            xbmc.log('[SendToKodi] PyPI lookup failed: ' + str(e), xbmc.LOGERROR)
            raise RuntimeError(
                'No se pudo obtener yt-dlp de PyPI.\n'
                'Comprueba la conexion a internet.\n\n'
                'Error: ' + str(e)
            )

        dlg.update(15, 'Descargando yt-dlp ' + version + '...')

        os.makedirs(lib_path, exist_ok=True)
        whl = os.path.join(lib_path, '_tmp.whl')

        try:
            req = Request(wheel_url, headers={'User-Agent': 'Mozilla/5.0'})
            with urlopen(req, timeout=120) as r:
                total = int(r.headers.get('Content-Length', 0))
                done  = 0
                with open(whl, 'wb') as f:
                    while True:
                        if dlg.iscanceled():
                            dlg.close()
                            if os.path.exists(whl):
                                os.remove(whl)
                            return
                        chunk = r.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
                        done += len(chunk)
                        if total:
                            dlg.update(
                                int(done / total * 70) + 15,
                                'Descargando... ' + str(round(done / 1048576, 1)) + ' MB'
                            )
        except URLError as e:
            raise RuntimeError(
                'Error de red descargando yt-dlp.\n\n'
                'Si usas Kodi Flatpak ejecuta en terminal:\n'
                'flatpak override --user --share=network tv.kodi.Kodi\n\n'
                'Error: ' + str(e)
            )

        dlg.update(88, 'Extrayendo...')
        dest = os.path.join(lib_path, 'yt_dlp')
        if os.path.isdir(dest):
            shutil.rmtree(dest)
        with zipfile.ZipFile(whl) as z:
            for m in z.namelist():
                if m.startswith('yt_dlp/'):
                    z.extract(m, lib_path)
        os.remove(whl)

        dlg.update(100, 'Listo!')
        xbmc.sleep(700)
        dlg.close()
        xbmc.log('[SendToKodi] yt-dlp ' + version + ' installed OK', xbmc.LOGINFO)

    except Exception as exc:
        try:
            dlg.close()
        except Exception:
            pass
        xbmc.log('[SendToKodi] install failed: ' + str(exc), xbmc.LOGERROR)
        xbmcgui.Dialog().ok('SendToKodi', str(exc))
        raise
