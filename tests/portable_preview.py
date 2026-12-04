"""Local UI fixture: simulated data only, no PiKVM or system command access."""
import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import hashlib
import time
import threading
import sys
import tempfile
from types import SimpleNamespace
from pathlib import Path
from urllib.parse import parse_qs, urlsplit, unquote

ROOT = Path(__file__).resolve().parents[1] / 'web'
sys.path.insert(0,str(ROOT.parent/'scripts'))
from pikvm_settings import Settings
from pikvm_config import ConfigError
SETTINGS_TEMP=tempfile.TemporaryDirectory(prefix='portable-settings-fixture-')
SETTINGS=Settings(SimpleNamespace(usb=lambda:{'drives':{}},share_lease=lambda:None),Path(SETTINGS_TEMP.name)/'settings.json')
from pikvm_security import SecurityStore,SecurityError,native_admin
from pikvm_security_admin import SecurityAdmin
from pikvm_security_bridge import Audit
SECURITY=SecurityAdmin(SecurityStore(Path(SETTINGS_TEMP.name)/'identities.json',writer=lambda f:f(),lock_path=Path(SETTINGS_TEMP.name)/'security.lock',strict=False),
    Audit(Path(SETTINGS_TEMP.name)/'audit.jsonl',strict=False),natives=lambda:['admin'])
FILES = {'welcome.txt': b'Portable OS local test fixture'}
MODE = 'detached'
UPLOADS = {}
OLED_PAGE = -1
OLED_HOLDS = {}
OLED_RC12 = None
OLED_RENDER_MODE = 'normal'


class PreviewProbe:
    """Hold real localhost responses while the browser edits or navigates."""

    def __init__(self):
        self.lock = threading.Lock()
        self.gate = threading.Event()
        self.gate.set()
        self.active = self.maximum = 0
        self.pages = []

    def snapshot(self):
        with self.lock:
            return {"active": self.active, "maximum": self.maximum, "pages": self.pages.copy()}

    def render(self, data):
        with self.lock:
            self.active += 1
            self.maximum = max(self.maximum, self.active)
            self.pages.append(data.get("page"))
        try:
            if not self.gate.wait(15):
                raise TimeoutError("The OLED browser test did not release its preview")
            return SETTINGS.preview(data)
        finally:
            with self.lock:
                self.active -= 1


PREVIEW_PROBE = None


def oled_frame():
    if OLED_RC12 is not None:return OLED_RC12.read()
    # Recorded from the real PIL renderers with mocked telemetry, never hardware.
    pixels = json.loads((Path(__file__).parent / 'fixtures/oled-frames.json').read_text())['frames'][OLED_PAGE + 1]
    return {'width': 128, 'height': 64, 'format': '1bpp-msb', 'pixels': pixels, 'pixel_id':hashlib.sha256(pixels.encode()).hexdigest(),
            'id': hashlib.sha256(pixels.encode()).hexdigest(), 'control_id': hashlib.sha256(str(OLED_PAGE).encode()).hexdigest(), 'source': 'status' if OLED_PAGE < 0 else 'menu',
            'physical': 'disconnected', 'button_available': True, 'age': 0, 'context': {'screen':'status' if OLED_PAGE<0 else 'menu','selection': OLED_PAGE}}


class Preview(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, *args):
        pass

    def reply(self, data, status=200):
        payload = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path.startswith('/extras/portable-os/api/security/'):
            try:return self.reply({'ok':True,'result':SECURITY.dispatch(native_admin(),url.path.split('/api/',1)[1])})
            except SecurityError as error:return self.reply({'ok':False,'error':str(error)},error.status)
        if url.path=='/__test/oled-rc12' and OLED_RC12 is not None:
            with OLED_RC12.lock:return self.reply({'screen':OLED_RC12.navigation.screen,'calls':OLED_RC12.backend.calls,'error':OLED_RC12.last_error})
        if url.path == '/__test/oled-preview' and self.headers.get('X-Portable-Test') == '1' and PREVIEW_PROBE:
            return self.reply(PREVIEW_PROBE.snapshot())
        settings_reads={'settings':SETTINGS.describe,'settings/current':SETTINGS.configuration.read,
                        'settings/export':SETTINGS.export,'idle':SETTINGS.diagnostic,
                        'report':lambda:{'fixture':True,'settings':SETTINGS.export()},
                        'integrity':lambda:{'valid':True,'scope':'Simulation uniquement'}}
        route=url.path.removeprefix('/extras/portable-os/api/')
        if route in settings_reads:
            return self.reply({'ok':True,'result':settings_reads[route]()})
        if url.path == '/__test/remote-desktop.svg':
            payload=(Path(__file__).parent/'fixtures/remote-desktop.svg').read_bytes()
            self.send_response(200);self.send_header('Content-Type','image/svg+xml');self.send_header('Content-Length',str(len(payload)));self.end_headers();self.wfile.write(payload);return
        if url.path in ('/', '/legacy'):
            self.send_response(302); self.send_header('Location', '/extras/portable-os/' if url.path == '/' else '/legacy/'); self.end_headers(); return
        if url.path == '/api/info':
            return self.reply({'ok': True, 'result': {'auth': {'enabled': True}, 'extras': {
                'webterm': {'name': 'Web Terminal', 'path': 'extras/webterm', 'place': 1, 'enabled': True},
                'portable': {'name': 'Portable OS', 'path': 'extras/portable-os/', 'place': 5, 'enabled': True},
                'wifi': {'name': 'Wi-Fi Wizard', 'path': 'extras/wifi-wizard', 'place': 10, 'enabled': True},
                'images': {'name': 'Image Manager', 'path': 'extras/image-manager', 'place': 20, 'started': True},
                'share': {'name': 'PIKVM-SHARE', 'path': 'extras/pikvm-share', 'place': 30, 'enabled': True},
                'future': {'name': 'Future extension', 'path': 'extras/future', 'place': 40, 'enabled': True}}}})
        if url.path == '/api/auth/check':
            return self.reply({'ok': True, 'result': {}})
        if url.path == '/extras/portable-os/api/oled':
            mode = OLED_RENDER_MODE
            if mode in ('missing', 'offline'):
                message = 'Frame absente ou périmée' if mode == 'missing' else 'Service OLED indisponible.'
                return self.reply({'ok': False, 'error': message}, 503)
            frame = oled_frame()
            if mode == 'unstable':
                frame.update(button_available=False, source='menu', controller={'ready': True, 'poll_age_ms': 3000})
            elif mode == 'connected':
                frame['physical'] = 'connected'
            if parse_qs(url.query).get('pixels_id',[None])[0]==frame['pixel_id']:
                frame.pop('pixels');frame['pixels_unchanged']=True
            return self.reply({'ok': True, 'result': frame})
        if url.path == '/api/msd':
            return self.reply({'ok': True, 'result': {'drive': {'connected': False, 'image': None},
                'storage': {'images': {'rescue.iso': {'size': 734003200}}, 'parts': {'': {'size': 32000000000, 'free': 21800000000}}}}})
        if url.path == '/extras/image-manager/api/image-manager/folders':
            return self.reply({'ok': True, 'result': {'folders': []}})
        if '/api/battery' in url.path:
            return self.reply({'ok': True, 'battery': {'percent': 82, 'voltage': 3.94, 'charging': False, 'state': 'battery'}})
        if url.path == '/extras/wifi-wizard/api/status':
            return self.reply({'ok': True, 'status': {'connected': True, 'ssid': 'Atelier', 'ip': '192.168.168.99', 'signal': '-48 dBm'}})
        if url.path in ('/extras/wifi-wizard/api/networks', '/extras/wifi-wizard/api/scan'):
            return self.reply({'ok': True, 'networks': [{'id': 1, 'ssid': 'Atelier', 'priority': 10, 'signal': '-48 dBm', 'security': 'secured'}]})
        if url.path == '/extras/portable-os/api/status':
            return self.reply({'ok': True, 'result': {'test_mode': True, 'system': {'hostname': 'pikvm-portable', 'temperature': 42.8},
                'hotspot': False, 'services': {'available': True, 'items': {name: {'ActiveState': 'inactive' if 'auto-shutdown' in name else 'active',
                'UnitFileState': 'disabled' if 'auto-shutdown' in name else 'enabled'} for name in
                ('kvmd.service', 'kvmd-nginx.service', 'pikvm-share-api.service', 'pikvm-portable-api.service', 'pikvm-auto-shutdown.service')}}}})
        if url.path == '/extras/portable-os/api/usb':
            return self.reply({'ok': True, 'result': {'udc': '20980000.usb', 'state': 'configured', 'host_configured': True,
                'drives': {'1': {'present': True, 'configurations': ['c.1'], 'attached': MODE == 'usb',
                    'attributes': {'file': '/var/lib/kvmd/msd/.PIKVM-SHARE.img' if MODE == 'usb' else '', 'ro': '0', 'cdrom': '0', 'removable': '1'}}}}})
        if url.path == '/extras/pikvm-share/api/status':
            return self.reply({'ok': True, 'result': {'mode': MODE, 'attached': MODE == 'usb', 'uploads': len(UPLOADS)}})
        if url.path == '/extras/pikvm-share/api/files':
            return self.reply({'ok': True, 'result': {'items': [{'name': name, 'directory': value is None,
                'size': len(value or b'')} for name, value in FILES.items()], 'space': {'total': 4294967296, 'used': 1048576, 'free': 4293918720}}})
        if url.path in ('/kvm/', '/extras/webterm/ttyd/'):
            payload = (Path(__file__).parent / 'fixtures/native-kvm.html').read_bytes()
            self.send_response(200); self.send_header('Content-Type', 'text/html'); self.send_header('Content-Length', str(len(payload)))
            self.end_headers(); self.wfile.write(payload); return
        if url.path == '/extras/portable-os/api/logs':
            return self.reply({'ok': True, 'result': {'entries': [{'message': 'Local fixture: no remote journal accessed.'}]}})
        if url.path == '/api/streamer/snapshot':
            self.send_error(404); return
        return super().do_GET()

    def do_POST(self):
        global MODE, OLED_PAGE, OLED_RC12, OLED_RENDER_MODE, PREVIEW_PROBE
        url = urlsplit(self.path)
        config_action=url.path.removeprefix('/extras/portable-os/api/')
        if config_action.startswith('security/'):
            if self.headers.get('X-Pikvm-Share')!='1':return self.reply({'ok':False,'error':'CSRF'},403)
            try:
                data=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))))
                return self.reply({'ok':True,'result':SECURITY.dispatch(native_admin(),config_action,data)})
            except SecurityError as error:return self.reply({'ok':False,'error':str(error)},error.status)
        if config_action in ('settings/apply','settings/reset','settings/import','settings/preview','activity','idle/simulate'):
            try:
                data=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))))
                if self.headers.get('X-Pikvm-Share')!='1':return self.reply({'ok':False,'error':'CSRF'},403)
                if config_action=='settings/apply':result=SETTINGS.apply(data)
                elif config_action=='settings/reset':result=SETTINGS.apply(data,reset=True)
                elif config_action=='settings/import':result=SETTINGS.import_config(data)
                elif config_action == 'settings/preview':
                    result = PREVIEW_PROBE.render(data) if PREVIEW_PROBE else SETTINGS.preview(data)
                    try:
                        return self.reply({'ok': True, 'result': result})
                    except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                        # A real page reload or close may abandon this HTTP response.
                        return
                elif config_action=='activity':result=SETTINGS.activity(data)
                else:result=SETTINGS.diagnostic(data)
                return self.reply({'ok':True,'result':result})
            except ConfigError as e:return self.reply({'ok':False,'error':str(e)},e.status)
        raw = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        if url.path == '/__test/reset' and self.headers.get('X-Portable-Test') == '1':
            if OLED_RC12 is not None:OLED_RC12.close();OLED_RC12=None
            if PREVIEW_PROBE:
                PREVIEW_PROBE.gate.set()
                PREVIEW_PROBE = None
            MODE = 'detached'
            OLED_PAGE = -1
            OLED_RENDER_MODE = 'normal'
            OLED_HOLDS.clear()
            FILES.clear(); FILES['welcome.txt'] = b'Portable OS local test fixture'; UPLOADS.clear()
            return self.reply({'ok': True})
        data = json.loads(raw or b'{}') if self.headers.get('Content-Type') != 'application/octet-stream' else {}
        if url.path == '/__test/oled-render' and self.headers.get('X-Portable-Test') == '1':
            mode = data.get('mode')
            if mode not in ('normal', 'unstable', 'missing', 'connected', 'offline'):
                return self.reply({'ok': False}, 400)
            OLED_RENDER_MODE = mode
            return self.reply({'ok': True})
        if url.path == '/__test/oled-preview' and self.headers.get('X-Portable-Test') == '1':
            action = data.get('action')
            if action == 'hold':
                if PREVIEW_PROBE is None:
                    PREVIEW_PROBE = PreviewProbe()
                PREVIEW_PROBE.gate.clear()
            elif action == 'release' and PREVIEW_PROBE:
                PREVIEW_PROBE.gate.set()
            else:
                return self.reply({'ok': False}, 400)
            return self.reply({'ok': True})
        if url.path=='/__test/oled-rc12' and self.headers.get('X-Portable-Test')=='1':
            from oled_browser_fixture import Fixture
            if OLED_RC12 is not None:OLED_RC12.close()
            OLED_RC12=Fixture();return self.reply({'ok':True})
        if url.path == '/extras/portable-os/api/oled/button':
            if OLED_RC12 is not None:
                from pikvm_oled import OledError
                if self.headers.get('X-Pikvm-Share')!='1':return self.reply({'ok':False,'error':'CSRF'},403)
                try:return self.reply({'ok':True,'result':OLED_RC12.event(data)})
                except OledError as error:return self.reply({'ok':False,'error':str(error)},error.status)
            ident=data.get('gesture_id'); action=data.get('action')
            if action=='start':
                OLED_HOLDS.setdefault(ident, {'started':time.monotonic(),'ended':False})
            elif action in ('stop','cancel'):
                hold=OLED_HOLDS.setdefault(ident,{'started':time.monotonic(),'ended':False})
                duration=time.monotonic()-hold['started']
                if not hold['ended'] and action=='stop' and duration<.8:
                    OLED_PAGE=(OLED_PAGE+1)%4
                hold['ended']=True
                return self.reply({'ok':True,'result':{'accepted':True,'duration':duration}})
            return self.reply({'ok':True,'result':{'accepted':True}})
        if url.path == '/extras/portable-os/api/oled/short':
            if data != {'action': 'short', 'frame_id': oled_frame()['id']}:
                return self.reply({'ok': False, 'error': 'Appui court invalide.'}, 409)
            OLED_PAGE = (OLED_PAGE + 1) % 4
            return self.reply({'ok': True, 'result': {'accepted': True, 'action': 'short'}})
        action = url.path.removeprefix('/extras/pikvm-share/api/')
        if action == 'mode/web':
            if data.get('ejected') is not True or MODE == 'usb':
                return self.reply({'ok': False, 'error': 'Éjection PC requise (simulation).'}, 409)
            MODE = 'web'
        elif action == 'mode/usb':
            MODE = 'usb'
        elif action == 'recover':
            if MODE == 'usb':
                return self.reply({'ok': False, 'error': 'Lecteur attaché.'}, 409)
            MODE = 'detached'
        elif action in ('create-file', 'mkdir'):
            FILES[data['name']] = b'' if action == 'create-file' else None
        elif action == 'rename':
            FILES[data['name']] = FILES.pop(data['path'])
        elif action == 'delete':
            FILES.pop(data['path'], None)
        elif action == 'upload/begin':
            ident = str(len(UPLOADS) + 1)
            UPLOADS[ident] = {'name': data['name'], 'data': b''}
            return self.reply({'ok': True, 'result': {'id': ident}})
        elif action == 'upload/chunk':
            entry = UPLOADS[parse_qs(url.query)['id'][0]]
            entry['data'] += raw
            return self.reply({'ok': True, 'result': {'offset': len(entry['data'])}})
        elif action == 'upload/finish':
            entry = UPLOADS.pop(data['id']); FILES[entry['name']] = entry['data']
        elif action == 'upload/cancel':
            UPLOADS.pop(data['id'], None)
        else:
            return self.reply({'ok': False, 'error': 'Action non prise en charge par la fixture locale.'}, 404)
        self.reply({'ok': True, 'result': {}})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    print(f'Local fixture: http://127.0.0.1:{args.port}/extras/portable-os/ (SIMULATED DATA)', flush=True)
    ThreadingHTTPServer(('127.0.0.1', args.port), Preview).serve_forever()
