"""Accès à des équipements explicitement inventoriés, avec empreinte SSH épinglée."""
import re,time,base64,hashlib,os,json,datetime,threading
from pathlib import Path
from engine import evaluate
PROMPT=re.compile(r'(?m)(?:^|\n)\s*(?:<[^<>\r\n]+>|\[[^\[\]\r\n]+\])\s*$')
LINUX_PROMPT=re.compile(r'(?m)(?:^|\n)[^\r\n]{1,120}[$#]\s*$')
BAD=re.compile(r'(?im)^\s*(?:error:|%\s*(?!packet loss)|unrecognized command|incomplete command|ambiguous command|wrong parameter|too many parameters|permission denied|failure:)|\[Y/N\]|\(y/n\)|\[Y/N/C\]|---- More ----|(?:^|\n)\s*\^\s*$')
LOCK=threading.Lock()
def fp(key):return 'SHA256:'+base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')
class Session:
    def __init__(self,d,cred):
        self.d=d;self.linux=d['profile']=='linux';self.client=None;self.channel=None;self.serial=None
        try:
            if d['transport']=='ssh':
                try: import paramiko
                except ImportError: raise RuntimeError('Paramiko absent : lancer Installer.bat.')
                expected=d['fingerprint'].rstrip('=')
                if not expected:raise RuntimeError('Empreinte SSH SHA256 vérifiée obligatoire.')
                class Pin(paramiko.MissingHostKeyPolicy):
                    def missing_host_key(self,c,h,key):
                        if fp(key)!=expected:raise paramiko.SSHException('Empreinte SSH différente : connexion refusée.')
                self.client=paramiko.SSHClient();self.client.set_missing_host_key_policy(Pin())
                kwargs={'hostname':d['host'],'port':int(d['port'] or 22),'username':d['username'],'timeout':8,'banner_timeout':8,'auth_timeout':10,'look_for_keys':False,'allow_agent':False}
                if cred.get('keyfile'):kwargs['key_filename']=cred['keyfile'];kwargs['passphrase']=cred.get('password') or None
                elif cred.get('password'):kwargs['password']=cred['password']
                else:raise RuntimeError('Mot de passe ou chemin de clé privée requis.')
                self.client.connect(**kwargs)
                if fp(self.client.get_transport().get_remote_server_key())!=expected:raise RuntimeError('Empreinte SSH différente.')
                if not self.linux:self.channel=self.client.invoke_shell(width=200,height=1000)
            else:
                try:import serial
                except ImportError:raise RuntimeError('PySerial absent : lancer Installer.bat.')
                self.serial=serial.Serial(d['host'],int(d['port'] or 9600),timeout=.12,write_timeout=3)
            if self.channel or self.serial:
                self._write('\r');out=self._read(10)
                if not self.linux and not re.search(r'(?m)^\s*<[^<>\r\n]+>\s*$',out):raise RuntimeError('Console Huawei : connecter et revenir en vue utilisateur <nom> avant exécution.')
                if not self.linux:self.run('screen-length 0 temporary')
        except Exception:
            self.close();raise
    def _write(self,s):
        if self.serial:self.serial.write(s.encode())
        else:self.channel.sendall(s.encode())
    def _read(self,timeout):
        end=time.monotonic()+timeout;out='';last=time.monotonic()
        while time.monotonic()<end:
            data=self.serial.read(8192) if self.serial else self.channel.recv(65536) if self.channel.recv_ready() else b''
            if data:
                out+=data.decode('utf-8','replace');last=time.monotonic()
                if len(out)>2_000_000:raise RuntimeError('Sortie trop grande, arrêté.')
            elif (LINUX_PROMPT if self.linux else PROMPT).search(out) and time.monotonic()-last>.15:return out
            time.sleep(.05)
        raise RuntimeError('Invite non reconnue ou timeout; opération arrêtée.')
    def run(self,command,timeout=25,strict=True):
        if not command or '\n' in command or '\r' in command:raise ValueError('Une seule commande par envoi.')
        if self.linux and self.client:
            ch=self.client.get_transport().open_session(timeout=8);ch.exec_command(command); end=time.monotonic()+timeout;out=b''
            try:
                while time.monotonic()<end:
                    if ch.recv_ready():out+=ch.recv(65536)
                    if ch.recv_stderr_ready():out+=ch.recv_stderr(65536)
                    if len(out)>2_000_000:raise RuntimeError('Sortie trop grande')
                    if ch.exit_status_ready() and not ch.recv_ready() and not ch.recv_stderr_ready():return out.decode('utf-8','replace'),ch.recv_exit_status()
                    time.sleep(.05)
                raise RuntimeError('Timeout commande Linux')
            finally:ch.close()
        self._write(command+'\r');out=self._read(timeout)
        if strict and BAD.search(out):raise RuntimeError('Commande refusée, erreur CLI ou confirmation interactive : '+command)
        return out,None
    def close(self):
        for obj in [self.channel,self.serial,self.client]:
            if obj:
                try:obj.close()
                except Exception:pass
def session(d,creds):return Session(d,creds.get(d['id'],{}))
def precheck(s,d):
    if s.linux:return
    out,_=s.run('display version',20)
    if not d['model'] or not d['version'] or d['model'].lower() not in out.lower() or d['version'].lower() not in out.lower():raise RuntimeError('Modèle/version non confirmés par display version (vérifier les chaînes exactes).')
def execute(pl,creds,action,data_dir,scope_ack):
    if pl['errors']:raise ValueError('Corriger les erreurs avant exécution')
    if not pl['tests'] and action=='deploy':raise ValueError('Recette obligatoire.')
    if action not in ('deploy','verify'):raise ValueError('Action inconnue')
    if not LOCK.acquire(blocking=False):raise RuntimeError('Un traitement réel est déjà en cours.')
    devs={d['id']:d for d in pl['project']['devices']};configs=pl['configs']
    selected={d:c for d,c in configs.items() if c['automatic']} if action=='deploy' else {}
    if action=='deploy' and not selected:
        LOCK.release();raise ValueError('Aucun profil VRP immédiat déployable.')
    if action=='deploy' and (pl['vpn'] or any(not c['automatic'] for c in configs.values())) and not scope_ack:
        LOCK.release();raise ValueError('Confirmer le périmètre partiel : VPN et profils non supportés exclus.')
    targets=list(dict.fromkeys(list(selected)+[t['device'] for t in pl['tests']]))
    sessions={};events=[];results=[];changed=[];backups={};stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f');root=Path(data_dir)/'backups'/stamp
    def ev(d,m):events.append({'device':d,'message':m})
    try:
        # Toutes les connexions et sauvegardes AVANT la première écriture.
        for d in targets:
            s=session(devs[d],creds);sessions[d]=s;precheck(s,devs[d]);ev(d,'Connexion et identité vérifiées.')
        for d in selected:
            out,_=sessions[d].run('display current-configuration',60)
            if len(out)<80 or not re.search(r'(?m)^\s*return\s*$',out):raise RuntimeError(f'{d}: sauvegarde non reconnue.')
            root.mkdir(parents=True,exist_ok=True)
            f=root/(d+'.cfg');f.write_text(out,encoding='utf-8')
            if os.name!='nt':os.chmod(f,0o600)
            backups[d]=str(f);ev(d,'Configuration avant changement sauvegardée localement.')
        audit={}
        for d,c in selected.items():
            changed.append(d);s=sessions[d]
            for cmd in c['commands']:
                reply,_=s.run(cmd)
                if cmd=='system-view' and not re.search(r'(?m)^\s*\[[^\]]+\]\s*$',reply):raise RuntimeError(f'{d}: vue système non confirmée.')
                if cmd=='return' and not re.search(r'(?m)^\s*<[^<>]+>\s*$',reply):raise RuntimeError(f'{d}: retour en vue utilisateur non confirmé.')
            ev(d,'Commandes appliquées en mémoire ; non sauvegardées au démarrage.')
            out,_=s.run('display current-configuration',60)
            if not re.search(r'(?m)^\s*return\s*$',out):raise RuntimeError(f'{d}: lecture après changement incomplète.')
            f=root/(d+'.after.cfg');f.write_text(out,encoding='utf-8')
            if os.name!='nt':os.chmod(f,0o600)
            actual={' '.join(line.strip().split()) for line in out.splitlines()}
            intended=[cmd for cmd in c['commands'] if cmd not in ('system-view','quit','return','commit','ipv4-family unicast','ipv4-family')]
            missing=[cmd for cmd in intended if ' '.join(cmd.split()) not in actual]
            audit[d]={'snapshot':str(f),'missing_textual':missing,'status':'INCONCLUANT' if missing else 'PRÉSENCE TEXTUELLE'}
            ev(d,'Audit textuel : '+(str(len(missing))+' lignes non retrouvées (normalisation/défauts possibles).' if missing else 'lignes retrouvées ; contexte à confirmer.'))
        for t in pl['tests']:
            try:
                out,code=sessions[t['device']].run(t['command'],40,strict=False);status=evaluate(t,out,code)
            except Exception as ex:
                status='INCONCLUANT';out=str(ex)
            results.append({**t,'status':status,'output':out[:20000],'simulated':False})
        ok=bool(results) and all(t['status']=='OK' for t in results) and not any(a['status']=='INCONCLUANT' for a in audit.values())
        note='Recette déclarée exécutée. Vérifier la couverture de recette et les compteurs/chiffrement IPsec réellement traversés ; sauvegarde de démarrage manuelle après validation.'
        if action=='deploy' and pl['vpn']:note+=' IPsec non configuré automatiquement : contrôle de tunnels existants.'
        return {'mode':'RÉEL','status':'OK' if ok else 'ÉCHEC / INCONCLUANT','events':events,'tests':results,'changed':changed,'backups':backups,'audit':audit,'note':note}
    except Exception as ex:
        ev('ORCHESTRATEUR',f'ARRÊT : {ex}')
        return {'mode':'RÉEL','status':'ARRÊTÉ','events':events,'tests':results,'changed':changed,'backups':backups,'note':'Aucune commande supplémentaire. Les changements déjà appliqués peuvent subsister ; utiliser les sauvegardes et un accès hors bande pour une restauration revue selon le modèle.'}
    finally:
        for s in sessions.values():s.close()
        LOCK.release()
def terminal(d,creds,cmd):
    if not LOCK.acquire(blocking=False):raise RuntimeError('Traitement déjà en cours.')
    try:
        s=session(d,creds)
        try:
            precheck(s,d);out,code=s.run(cmd,40,strict=False);return {'output':out,'code':code}
        finally:s.close()
    finally:LOCK.release()
