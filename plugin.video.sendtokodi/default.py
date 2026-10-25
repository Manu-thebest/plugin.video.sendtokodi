import sys
import os
import xbmc
import xbmcgui
import xbmcplugin
import xbmcaddon
from urllib.parse import parse_qs, urlencode, unquote

ADDON      = xbmcaddon.Addon()
ADDON_PATH = ADDON.getAddonInfo('path')
LIB_PATH   = os.path.join(ADDON_PATH, 'resources', 'lib')
HANDLE     = int(sys.argv[1]) if len(sys.argv) > 1 else -1

if LIB_PATH not in sys.path:
    sys.path.insert(0, LIB_PATH)


def build_url(**kwargs):
    return sys.argv[0] + '?' + urlencode(kwargs)


def play_url(url):
    from resolver import resolve_url

    dialog = xbmcgui.DialogProgress()
    dialog.create('SendToKodi', 'Resolviendo URL...')
    try:
        stream_url, title, thumbnail = resolve_url(url)
    except Exception as exc:
        dialog.close()
        xbmc.log('[SendToKodi] resolve error: ' + str(exc), xbmc.LOGERROR)
        xbmcgui.Dialog().notification(
            'SendToKodi', str(exc)[:120], xbmcgui.NOTIFICATION_ERROR, 6000)
        if HANDLE >= 0:
            xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    dialog.close()

    li = xbmcgui.ListItem(title, path=stream_url)
    li.setArt({'thumb': thumbnail, 'icon': thumbnail})
    li.setInfo('video', {'title': title})
    li.setProperty('IsPlayable', 'true')
    if HANDLE >= 0:
        xbmcplugin.setResolvedUrl(HANDLE, True, li)
    else:
        xbmc.Player().play(stream_url, li)


def show_menu():
    items = [
        ('Pegar URL',        build_url(action='paste')),
        ('Pagina web',       build_url(action='webui')),
        ('Ajustes',          build_url(action='settings')),
    ]
    for label, url in items:
        li = xbmcgui.ListItem(label)
        li.setProperty('IsPlayable', 'false')
        xbmcplugin.addDirectoryItem(HANDLE, url, li, isFolder=False)
    xbmcplugin.endOfDirectory(HANDLE)


def main():
    # Asegurar yt-dlp instalado
    try:
        from ytdlp_bootstrap import ensure_ytdlp
        ensure_ytdlp(ADDON_PATH)
    except Exception as exc:
        xbmc.log('[SendToKodi] bootstrap error: ' + str(exc), xbmc.LOGERROR)
        if HANDLE >= 0:
            xbmcplugin.endOfDirectory(HANDLE, False)
        return

    # Arrancar servidor HTTP
    try:
        from server import ensure_server_running
        ensure_server_running()
    except Exception as exc:
        xbmc.log('[SendToKodi] server error: ' + str(exc), xbmc.LOGERROR)

    # Parsear parametros — parse_qs decodifica %xx automaticamente
    raw_params = sys.argv[2][1:] if len(sys.argv) > 2 else ''
    params     = parse_qs(raw_params)
    url        = params.get('url',    [None])[0]
    action     = params.get('action', [None])[0]

    # Decodificar por si viene doblemente encoded
    if url:
        url = unquote(url)

    if url:
        play_url(url)
    elif action == 'paste':
        kb = xbmc.Keyboard('', 'Introduce la URL del video')
        kb.doModal()
        if kb.isConfirmed() and kb.getText().strip():
            play_url(kb.getText().strip())
    elif action == 'webui':
        try:
            port = int(ADDON.getSetting('server_port') or 8765)
        except Exception:
            port = 8765
        xbmcgui.Dialog().ok('SendToKodi',
            'Abre en tu navegador:\nhttp://IP_KODI:' + str(port))
    elif action == 'settings':
        ADDON.openSettings()
    else:
        show_menu()


if __name__ == '__main__':
    main()
