import base64, json, os, secrets, threading, webbrowser, argparse, traceback
from http.server import HTTPServer,BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from engine import SCHEMA,demo,plan,simulate
from transport import execute,terminal
from documents import spreadsheet,recognize,export_zip,export_lld
ROOT=Path(__file__).resolve().parent
DATA=Path(os.getenv('LOCALAPPDATA',str(Path.home()/'.local/share')))/'NetPilotCampus'
TOKEN=secrets.token_urlsafe(32)
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,body,status=200,mime='application/json',filename=None):
        if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        if filename:self.send_header('Content-Disposition','attachment; filename="'+filename+'"')
        self.end_headers()
        try:self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError):pass
    def valid_host(self):return self.headers.get('Host') in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}')
    def do_GET(self):
        if not self.valid_host():return self.send({'error':'Hôte refusé'},403)
        route=urlparse(self.path).path
        if route=='/':
            html=(ROOT/'web/index.html').read_text(encoding='utf-8').replace('__SESSION_TOKEN__',TOKEN);return self.send(html.encode(),mime='text/html; charset=utf-8')
        assets={'/app.js':('app.js','text/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8')}
        if route in assets:
            f,m=assets[route];return self.send((ROOT/'web'/f).read_bytes(),mime=m)
        if route=='/template':
            return self.send((ROOT/'templates/Prerequis-NetPilot.xlsx').read_bytes(),mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',filename='Prerequis-NetPilot.xlsx')
        if route=='/api/init' and self.headers.get('X-NetPilot-Token')==TOKEN:
            return self.send({'schema':SCHEMA,'project':demo(),'data_dir':str(DATA)})
        return self.send({'error':'Introuvable'},404)
    def do_POST(self):
        if not self.valid_host() or self.headers.get('X-NetPilot-Token')!=TOKEN:return self.send({'error':'Autorisation locale requise'},403)
        origin=self.headers.get('Origin')
        if origin and origin not in (f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'):return self.send({'error':'Origine refusée'},403)
        try:
            n=int(self.headers.get('Content-Length',0))
            if not 0<n<=30_000_000:raise ValueError('Requête vide ou trop volumineuse')
            d=json.loads(self.rfile.read(n));route=urlparse(self.path).path
            if route=='/api/import':return self.send({'project':spreadsheet(base64.b64decode(d['data'],validate=True))})
            if route=='/api/recognize':return self.send(recognize(base64.b64decode(d['data'],validate=True),d['name']))
            p=plan(d.get('project',{}))
            if route=='/api/plan':return self.send(p)
            if route=='/api/lld':return self.send(export_lld(p),mime='text/html; charset=utf-8',filename='NetPilot-LLD.html')
            if route=='/api/export':return self.send(export_zip(p),mime='application/zip',filename='NetPilot-Configurations.zip')
            if route=='/api/simulate':
                if p['errors']:raise ValueError('Corriger les erreurs du projet.')
                return self.send(simulate(p,bool(d.get('fail'))))
            if route=='/api/execute':
                if d.get('hash')!=p['hash']:raise ValueError('Plan modifié : recalculer avant autorisation.')
                action=d.get('action')
                expected='DEPLOYER' if action=='deploy' else 'VERIFIER'
                if d.get('confirmation')!=expected:raise ValueError('Confirmation explicite requise : '+expected)
                return self.send(execute(p,d.get('creds',{}),action,DATA,bool(d.get('scope_ack'))))
            if route=='/api/terminal':
                if d.get('confirmation')!='EXECUTER':raise ValueError('Confirmation EXECUTER requise.')
                dev=next((x for x in p['project']['devices'] if x['id']==d.get('device')),None)
                if not dev or p['errors']:raise ValueError('Inventaire invalide.')
                cmd=d['command']
                if not isinstance(cmd,str) or not 0<len(cmd)<1000 or any(ord(c)<32 for c in cmd):raise ValueError('Commande unique requise.')
                return self.send(terminal(dev,d.get('creds',{}),cmd))
            return self.send({'error':'Introuvable'},404)
        except (ValueError,KeyError,TypeError,ImportError,RuntimeError,OSError) as e:return self.send({'error':str(e)},400)
        except Exception as e:return self.send({'error':type(e).__name__+': '+str(e)[:300]},400)
def main():
    a=argparse.ArgumentParser();a.add_argument('--port',type=int,default=8765);a.add_argument('--no-browser',action='store_true');args=a.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    url=f'http://127.0.0.1:{server.server_port}';print(f'NetPilot Campus : {url}\nGardez cette fenêtre ouverte. Ctrl+C pour fermer.',flush=True)
    if not args.no_browser:threading.Timer(.7,lambda:webbrowser.open(url)).start()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=='__main__':main()
