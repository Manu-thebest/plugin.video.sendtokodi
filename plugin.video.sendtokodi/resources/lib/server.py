import threading
import json
import time
import xbmc
import xbmcgui
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs, unquote_plus, quote

_server_instance = None
_lock            = threading.Lock()
_ultimo_envio    = 0.0

_HTML = (
    '<!DOCTYPE html><html><head>'
    '<meta charset="UTF-8">'
    '<meta name="viewport" content="width=device-width,initial-scale=1">'
    '<title>SendToKodi</title>'
    '<style>'
    'body{font-family:sans-serif;max-width:520px;margin:48px auto;padding:0 20px;background:#111;color:#eee}'
    'h2{margin-bottom:4px}p{color:#aaa;font-size:14px;margin-top:0}'
    'input{width:100%;padding:10px;font-size:14px;box-sizing:border-box;'
    'background:#222;color:#eee;border:1px solid #444;border-radius:4px}'
    'button{margin-top:10px;padding:10px 28px;font-size:14px;cursor:pointer;'
    'background:#e5a00d;color:#000;border:none;border-radius:4px;font-weight:bold}'
    '#r{margin-top:14px;font-size:14px}.ok{color:#4caf50}.err{color:#f44}'
    '</style></head><body>'
    '<h2>&#9654; SendToKodi</h2>'
    '<p>Pega una URL y pulsa Play para reproducir en Kodi</p>'
    '<input id="u" placeholder="https://www.youtube.com/watch?v=..." autofocus>'
    '<br><button onclick="send()">&#9654;&nbsp;Play</button>'
    '<div id="r"></div>'
    '<script>'
    'async function send(){'
    'const url=document.getElementById("u").value.trim();'
    'if(!url){document.getElementById("r").innerHTML=\'<span class="err">Introduce una URL</span>\';return;}'
    'document.getElementById("r").textContent="Enviando...";'
    'try{'
    'const d=await(await fetch("/play",{method:"POST",'
    'headers:{"Content-Type":"application/json"},body:JSON.stringify({url})})).json();'
    'document.getElementById("r").innerHTML=d.status==="ok"'
    '?\'<span class="ok">&#10003; Enviado a Kodi!</span>\''
    ':\'<span class="err">Error: \'+d.message+\'</span>\';'
    '}catch(e){document.getElementById("r").innerHTML=\'<span class="err">Sin conexion con Kodi</span>\';}}'
    'document.getElementById("u").addEventListener("keydown",function(e){if(e.key==="Enter")send();});'
    '</script></body></html>'
)


class _Handler(BaseHTTPRequestHandler):

    def log_message(self, fmt, *args):
        xbmc.log('[SendToKodi] HTTP ' + (fmt % args), xbmc.LOGDEBUG)

    def do_GET(self):
        parsed = urlparse(self.path)
        path   = parsed.path.rstrip('/')
        if path == '/ping':
            self._text(200, 'pong')
        elif path == '/play':
            url = parse_qs(parsed.query).get('url', [None])[0]
            if url:
                self._trigger(unquote_plus(url))
                self._json(200, {'status': 'ok'})
            else:
                self._json(400, {'status': 'error', 'message': 'Missing url'})
        else:
            self._text(200, _HTML, 'text/html')

    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        raw    = self.rfile.read(length).decode('utf-8', errors='replace')
        ct     = self.headers.get('Content-Type', '')
        url    = None
        try:
            if 'json' in ct:
                url = json.loads(raw).get('url')
            else:
                url = parse_qs(raw).get('url', [None])[0]
        except Exception:
            pass
        if url:
            self._trigger(unquote_plus(url))
            self._json(200, {'status': 'ok'})
        else:
            self._json(400, {'status': 'error', 'message': 'Missing url'})

    def _trigger(self, url):
        # Si llega otro enlace mientras se esta resolviendo el anterior, se ignora:
        # dos resoluciones a la vez abren dos dialogos ocupados y Kodi se cierra
        global _ultimo_envio
        ahora = time.time()
        if ahora - _ultimo_envio < 4:
            xbmc.log('[SendToKodi] ignorado (llego otro enlace hace nada): ' + url[:80],
                     xbmc.LOGINFO)
            return
        _ultimo_envio = ahora

        # CLAVE: encodear la URL del video para que no rompa los parametros del plugin
        # Las URLs con ?key=val dentro del parametro url= deben ir encoded
        encoded_url = quote(url, safe='')
        plugin_url  = 'plugin://plugin.video.sendtokodi/?url=' + encoded_url

        # Si ya hay algo reproduciendo, pararlo antes de abrir el nuevo enlace:
        # si no, Kodi arranca el nuevo con el reloj del anterior (duracion 0 y
        # sin poder adelantar)
        try:
            activos = json.loads(xbmc.executeJSONRPC(json.dumps({
                'jsonrpc': '2.0', 'id': 1, 'method': 'Player.GetActivePlayers'})))
            for player in activos.get('result') or []:
                xbmc.executeJSONRPC(json.dumps({
                    'jsonrpc': '2.0', 'id': 1, 'method': 'Player.Stop',
                    'params': {'playerid': player['playerid']}}))
                xbmc.sleep(800)
        except Exception:
            pass

        xbmc.executeJSONRPC(json.dumps({
            'jsonrpc': '2.0', 'id': 1,
            'method':  'Player.Open',
            'params':  {'item': {'file': plugin_url}}
        }))
        xbmc.log('[SendToKodi] triggered: ' + url[:100], xbmc.LOGINFO)

    def _json(self, code, data):
        b = json.dumps(data).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', len(b))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(b)

    def _text(self, code, text, ct='text/plain'):
        b = text.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ct + '; charset=utf-8')
        self.send_header('Content-Length', len(b))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(b)


def ensure_server_running(force=False):
    global _server_instance
    with _lock:
        if _server_instance is not None:
            if force:
                xbmcgui.Dialog().notification(
                    'SendToKodi',
                    'Servidor activo en puerto ' + str(_server_instance.server_address[1]),
                    xbmcgui.NOTIFICATION_INFO, 3000)
            return

        try:
            import xbmcaddon
            addon = xbmcaddon.Addon()
            try:
                port = int(addon.getSetting('server_port') or 8765)
            except Exception:
                port = 8765

            httpd = HTTPServer(('0.0.0.0', port), _Handler)
            threading.Thread(
                target=httpd.serve_forever,
                name='SendToKodi-HTTP',
                daemon=True
            ).start()
            _server_instance = httpd
            xbmc.log('[SendToKodi] HTTP server started on port ' + str(port), xbmc.LOGINFO)

            if force:
                xbmcgui.Dialog().notification(
                    'SendToKodi',
                    'Servidor HTTP activo en puerto ' + str(port),
                    xbmcgui.NOTIFICATION_INFO, 3000)

        except OSError as exc:
            xbmc.log('[SendToKodi] Port error: ' + str(exc), xbmc.LOGERROR)
        except Exception as exc:
            xbmc.log('[SendToKodi] Server error: ' + str(exc), xbmc.LOGERROR)
