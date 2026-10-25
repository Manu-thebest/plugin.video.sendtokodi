"""
service.py - Servicio en segundo plano.
Arranca el servidor HTTP automaticamente cuando Kodi inicia.
Declarado en addon.xml como xbmc.service para que Kodi lo lance solo.
"""
import sys
import os
import xbmc
import xbmcaddon

ADDON      = xbmcaddon.Addon()
ADDON_PATH = ADDON.getAddonInfo('path')
LIB_PATH   = os.path.join(ADDON_PATH, 'resources', 'lib')

if LIB_PATH not in sys.path:
    sys.path.insert(0, LIB_PATH)


class SendToKodiService(xbmc.Monitor):

    def __init__(self):
        super().__init__()
        self._server = None
        self._start_server()

    def _start_server(self):
        try:
            from server import ensure_server_running
            ensure_server_running(force=True)
            xbmc.log('[SendToKodi] Service started', xbmc.LOGINFO)
        except Exception as exc:
            xbmc.log('[SendToKodi] Service start error: ' + str(exc), xbmc.LOGERROR)

    def onSettingsChanged(self):
        xbmc.log('[SendToKodi] Settings changed, restarting server', xbmc.LOGINFO)
        self._start_server()


if __name__ == '__main__':
    monitor = SendToKodiService()
    # Mantener el servicio vivo hasta que Kodi cierre
    while not monitor.abortRequested():
        monitor.waitForAbort(60)
    xbmc.log('[SendToKodi] Service stopped', xbmc.LOGINFO)
