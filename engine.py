"""Moteur d'intention IPv4. Les modèles non confirmés produisent des brouillons."""
import re, json, hashlib, ipaddress, collections, copy
from pathlib import Path
SCHEMA=json.loads((Path(__file__).parent/'schema.json').read_text(encoding='utf-8'))
def demo():
    return {k:[dict(zip(v['fields'],r)) for r in v['rows']] for k,v in SCHEMA.items()}
def clean(p):
    if not isinstance(p,dict): raise ValueError('Projet invalide')
    out={}
    for k,s in SCHEMA.items():
        rows=p.get(k,[])
        if not isinstance(rows,list) or len(rows)>500: raise ValueError(f'{k}: 500 lignes maximum')
        out[k]=[]
        for row in rows:
            if not isinstance(row,dict): raise ValueError(f'{k}: ligne invalide')
            r={f:str(row.get(f,'') if row.get(f,'') is not None else '').strip() for f in s['fields']}
            if any(len(v)>250 or any(ord(c)<32 for c in v) for v in r.values()): raise ValueError(f'{k}: champ trop long ou caractère de contrôle')
            if any(r.values()): out[k].append(r)
    return out
def token(v, what='valeur', pattern=r'[A-Za-z0-9_.:/-]+'):
    if not v or not re.fullmatch(pattern,v): raise ValueError(f'{what} invalide : {v!r}')
    return v
def ip(v): return str(ipaddress.IPv4Address(v))
def cidr(v): return ipaddress.IPv4Network(v,strict=True)
def addr(v): return ipaddress.IPv4Interface(v)
def num(v,lo,hi):
    if not v.isdigit() or not lo<=int(v)<=hi: raise ValueError(f'Nombre hors plage {lo}–{hi}: {v}')
    return int(v)
def vlanlist(v): return sorted(set(num(x.strip(),1,4094) for x in v.split(',') if x.strip()))
def plan(project):
    p=clean(project); errors=[]; warnings=[]; devices={}; commands={}; stages={}
    def error(k,i,e): errors.append(f'{SCHEMA[k]["label"]} ligne {i+1}: {e}')
    def add(d,lines): commands[d].extend(lines)
    def ref(d):
        if d not in devices: raise ValueError(f'Équipement inconnu : {d}')
        return devices[d]
    def hw(d):
        x=ref(d)
        if x['profile']=='linux': raise ValueError('Configuration Huawei sur équipement Linux')
        return x
    for i,d in enumerate(p['devices']):
        try:
            n=token(d['id'],'ID',r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}'); token(d['site'],'site',r'[\w .-]+')
            if n in devices: raise ValueError('ID dupliqué')
            if d['role'] not in ('Switch','Router','Firewall','Linux','WLAN','Other'): raise ValueError('Rôle inconnu')
            if d['profile'] not in ('vrp_immediate','vrp_commit','manual','linux'): raise ValueError('Profil inconnu')
            if (d['role']=='Linux')!=(d['profile']=='linux'): raise ValueError('Rôle et profil incohérents')
            if d['transport'] not in ('ssh','console'): raise ValueError('Transport ssh ou console requis')
            if d['transport']=='ssh':
                token(d['host'],'Hôte',r'[A-Za-z0-9.:-]+'); num(d['port'] or '22',1,65535); token(d['username'],'Utilisateur',r'[A-Za-z0-9_.@-]+')
                if d['fingerprint'] and not re.fullmatch(r'SHA256:[A-Za-z0-9+/]{43}=?',d['fingerprint']): raise ValueError('Empreinte SSH SHA256 invalide')
            else:
                token(d['host'],'Port console',r'COM[1-9][0-9]*|/dev/tty[A-Za-z0-9]+'); num(d['port'] or '9600',1200,115200)
            devices[n]=d; commands[n]=[]
            if d['profile']!='linux' and (not d['model'] or not d['version']): warnings.append(f'{n}: modèle et version nécessaires avant connexion réelle.')
            if d['transport']=='ssh' and not d['fingerprint']: warnings.append(f'{n}: empreinte SSH à renseigner avant exécution réelle.')
            if d['profile'] in ('manual','vrp_commit'): warnings.append(f'{n}: profil {d["profile"]}, exécution automatique désactivée.')
        except ValueError as e: error('devices',i,e)
    if not devices: errors.append('Inventaire vide.')
    vlans=collections.defaultdict(set); interfaces={}; addresses={}; vrfs=collections.defaultdict(set); bgps={}
    for i,r in enumerate(p['vlans']):
        try:
            d=r['device']; hw(d); v=num(r['vlan'],1,4094)
            if v in vlans[d]: raise ValueError(f'VLAN {v} dupliqué')
            if r['name']: token(r['name'],'Nom VLAN')
            vlans[d].add(v); add(d,[f'vlan {v}']+([f'name {r["name"]}'] if r['name'] else [])+['quit'])
        except ValueError as e: error('vlans',i,e)
    for i,r in enumerate(p['vrfs']):
        try:
            d=r['device']; hw(d); n=token(r['name'],'VRF')
            if n in vrfs[d]: raise ValueError('VRF dupliquée')
            c=[f'ip vpn-instance {n}','ipv4-family']
            for key,prefix in [('rd','route-distinguisher '),('rt_import','vpn-target '),('rt_export','vpn-target ')]:
                if r[key]:
                    token(r[key],key,r'[0-9.]+:[0-9]+')
                    c.append(prefix+r[key]+(' import-extcommunity' if key=='rt_import' else ' export-extcommunity' if key=='rt_export' else ''))
            vrfs[d].add(n); add(d,c+['quit','quit'])
        except ValueError as e: error('vrfs',i,e)
    for i,r in enumerate(p['interfaces']):
        try:
            d=r['device']; hw(d); n=token(r['name'],'Interface',r'[A-Za-z][A-Za-z0-9/.-]*'); mode=r['mode']; key=(d,n.lower())
            if key in interfaces: raise ValueError('Interface dupliquée')
            if mode not in ('access','trunk','routed','vlanif','loopback'): raise ValueError('Mode non pris en charge')
            if r['switch_to_l3'] not in ('','yes','no'): raise ValueError('switch_to_l3=yes/no')
            if mode=='vlanif':
                m=re.fullmatch(r'Vlanif([0-9]+)',n,re.I)
                if not m or int(m[1]) not in vlans[d]: raise ValueError('Vlanif doit référencer un VLAN déclaré')
            if mode=='loopback' and not re.fullmatch(r'LoopBack[0-9]+',n,re.I): raise ValueError('Nom LoopBack invalide')
            if r['description']: token(r['description'],'Description',r'[\w .:/-]+')
            c=[f'interface {n}']
            if r['description']: c.append('description '+r['description'])
            if mode in ('access','trunk'):
                vs=vlanlist(r['vlans'])
                if not vs or any(v not in vlans[d] for v in vs): raise ValueError('VLAN absent de la feuille VLAN')
                if mode=='access' and len(vs)!=1: raise ValueError('Access exige exactement un VLAN')
                if r['ip_cidr'] or r['vrf'] or r['switch_to_l3']=='yes': raise ValueError('IP/VRF ou L3 incompatibles avec L2')
                c += [f'port link-type {mode}',('port default vlan ' if mode=='access' else 'port trunk allow-pass vlan ')+' '.join(map(str,vs))]
            else:
                if mode=='routed' and r['switch_to_l3']=='yes': c.append('undo portswitch')
                if mode!='routed' and r['switch_to_l3']=='yes': raise ValueError('Conversion L3 uniquement sur port routed')
                if r['vrf']:
                    if r['vrf'] not in vrfs[d]: raise ValueError('VRF absente')
                    c.append('ip binding vpn-instance '+r['vrf'])
                a=addr(r['ip_cidr']); ak=(r['vrf'],str(a.ip))
                if a.network.prefixlen<31 and a.ip in (a.network.network_address,a.network.broadcast_address): raise ValueError('Adresse réseau/broadcast')
                if ak in addresses: raise ValueError('Adresse IP dupliquée : '+str(a.ip))
                addresses[ak]=(d,n); c.append(f'ip address {a.ip} {a.netmask}')
            interfaces[key]=r; add(d,c+['quit'])
        except ValueError as e: error('interfaces',i,e)
    used=set()
    for i,r in enumerate(p['links']):
        try:
            a,b=r['a'],r['b']; ref(a);ref(b)
            if a==b: raise ValueError('Liaison sur le même équipement')
            pa=token(r['port_a'],'Port A');pb=token(r['port_b'],'Port B')
            if (a,pa.lower()) in used or (b,pb.lower()) in used: raise ValueError('Port utilisé par plusieurs liaisons')
            used.update(((a,pa.lower()),(b,pb.lower())))
            x=interfaces.get((a,pa.lower())); y=interfaces.get((b,pb.lower()))
            if x and y:
                if x['mode']==y['mode']=='trunk' and vlanlist(x['vlans'])!=vlanlist(y['vlans']): errors.append(f'{a} ↔ {b}: VLAN trunk incompatibles')
                if x['mode']==y['mode']=='routed' and addr(x['ip_cidr']).network!=addr(y['ip_cidr']).network: errors.append(f'{a} ↔ {b}: sous-réseaux L3 différents')
            else: warnings.append(f'{a} ↔ {b}: au moins une interface de liaison sans configuration déclarée.')
        except ValueError as e: error('links',i,e)
    for i,r in enumerate(p['routes']):
        try:
            d=r['device']; hw(d); n=cidr(r['prefix']); nh=ip(r['next_hop']); v=r['vrf']
            if v and v not in vrfs[d]: raise ValueError('VRF absente')
            add(d,[f'ip route-static '+(f'vpn-instance {v} ' if v else '')+f'{n.network_address} {n.netmask} {nh}'])
        except ValueError as e: error('routes',i,e)
    for i,r in enumerate(p['bgp']):
        try:
            d=r['device'];hw(d); a=num(r['local_as'],1,4294967294); rid=ip(r['router_id']); peer=ip(r['peer_ip']); pa=num(r['peer_as'],1,4294967294)
            nets=[cidr(n.strip()) for n in r['networks'].split(',') if n.strip()]
            g=bgps.setdefault(d,{'as':a,'rid':rid,'peers':{},'nets':set()})
            if (a,rid)!=(g['as'],g['rid']): raise ValueError('AS local ou router-id contradictoire')
            if peer in g['peers']: raise ValueError('Voisin BGP dupliqué')
            g['peers'][peer]=pa;g['nets'].update(nets)
            if not any(xx['device']==d and xx['ip_cidr'] and addr(xx['ip_cidr']).ip==ipaddress.IPv4Address(rid) for xx in interfaces.values()): warnings.append(f'{d}: router-id {rid} non associé à une interface déclarée.')
        except ValueError as e: error('bgp',i,e)
    for d,g in bgps.items():
        if not g['peers']:continue
        add(d,[f'bgp {g["as"]}',f'router-id {g["rid"]}']+[f'peer {x} as-number {a}' for x,a in g['peers'].items()]+['ipv4-family unicast']+[f'peer {x} enable' for x in g['peers']]+[f'network {n.network_address} {n.netmask}' for n in sorted(g['nets'])]+['quit','quit'])
    vpns=[]; vpnids=set()
    for i,r in enumerate(p['vpn']):
        try:
            n=token(r['id'],'VPN');hw(r['device_a']);hw(r['device_b'])
            if n in vpnids or r['device_a']==r['device_b']: raise ValueError('Tunnel dupliqué ou extrémités identiques')
            vpnids.add(n); ip(r['peer_a']);ip(r['peer_b']);aa=cidr(r['local_net']);bb=cidr(r['remote_net'])
            if aa.overlaps(bb): raise ValueError('Réseaux VPN chevauchants')
            if r['ike_version']!='IKEv2': raise ValueError('Profil de référence IKEv2 requis')
            if not r['proposal']: raise ValueError('Proposition IKE/IPsec requise')
            if ipaddress.IPv4Address(ip(r['test_a'])) not in aa or ipaddress.IPv4Address(ip(r['test_b'])) not in bb: raise ValueError('Hôtes de recette hors réseaux protégés')
            vpns.append(r); warnings.append(f'{n}: conception IPsec à valider (interfaces, zones, politiques/NAT, authentification, propositions et sélecteurs) ; pas de génération universelle USG/AR.')
        except ValueError as e: error('vpn',i,e)
    tests=[]; tids=set()
    for i,r in enumerate(p['tests']):
        try:
            t=make_test(r,ref(r['device']))
            if t['id'] in tids: raise ValueError('ID dupliqué')
            tids.add(t['id']);tests.append(t)
        except ValueError as e: error('tests',i,e)
    # Contrôles automatiques dérivés du plan, en plus de la recette contractuelle.
    seen={(t['device'],t['type'],t['target'],t.get('source'),t.get('vrf')) for t in tests}
    def auto(d,typ,target,source='',vrf=''):
        key=(d,typ,target,source,vrf)
        if key in seen:return
        seen.add(key)
        test={'id':f'AUTO-{len(tests)+1}','device':d,'type':typ,'target':target,'source':source,'vrf':vrf,'port':'','expect':{'bgp':'established','ping':'reachable','route':'present','ike':'up','ipsec':'up','interface':'up'}[typ]}
        tests.append(make_test(test,devices[d]))
    for d,g in bgps.items():
        for peer in g['peers']: auto(d,'bgp',peer)
    for v in vpns:
        for d,peer in [(v['device_a'],v['peer_b']),(v['device_b'],v['peer_a'])]:
            auto(d,'ike',peer);auto(d,'ipsec',peer)
        for src,dst in [(v['test_a'],v['test_b']),(v['test_b'],v['test_a'])]:
            if not any(t['type']=='ping' and t['source']==src and t['target']==dst and t['expect']=='reachable' for t in tests): warnings.append(f'{v["id"]}: recette de trafic {src} → {dst} à déclarer depuis un hôte source.')
    for d in devices:
        if commands[d]:
            profile=devices[d]['profile']; cmds=['system-view']+commands[d]+(['commit'] if profile=='vrp_commit' else [])+['return']
            stages[d]={'commands':cmds,'automatic':profile=='vrp_immediate' and devices[d]['role']!='Firewall'}
    if not tests: warnings.append('Aucune recette définie : déploiement réel interdit.')
    digest=hashlib.sha256(json.dumps(p,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return {'project':p,'errors':errors,'warnings':warnings,'configs':stages,'tests':tests,'vpn':vpns,'hash':digest}
def make_test(r,d):
    t=dict(r);token(t['id'],'ID test');k=t['type'];target=t['target'];src=t['source'];vrf=t['vrf'];linux=d['profile']=='linux'
    allowed={'ping':('reachable','blocked'),'bgp':('established',),'route':('present',),'ike':('up',),'ipsec':('up',),'tcp':('reachable','blocked'),'lldp':('present',),'interface':('up',)}
    if k not in allowed or t['expect'] not in allowed[k]:raise ValueError('Type ou attente non supportés')
    if k in ('ping','bgp','route','ike','ipsec','tcp'): target=ip(target)
    if vrf:token(vrf,'VRF')
    if src:ip(src)
    if k=='ping':
        if linux:
            if vrf:raise ValueError('VRF Linux non supportée')
            cmd='ping -n -c 3 -W 2 '+(f'-I {src} ' if src else '')+target
        else:cmd='ping '+(f'-vpn-instance {vrf} ' if vrf else '')+(f'-a {src} ' if src else '')+'-c 3 '+target
    elif k=='tcp':
        if not linux or src or vrf:raise ValueError('TCP exige Linux sans source/VRF explicite')
        port=num(t['port'],1,65535);cmd=f'python3 -c "import socket; s=socket.create_connection((\'{target}\',{port}),4); s.close(); print(\'TCP_OK\')"'
    else:
        if linux:raise ValueError('Test VRP uniquement')
        if src or (vrf and k!='route'):raise ValueError('Source/VRF non applicable')
        if k=='bgp':cmd='display bgp peer'
        elif k=='route':cmd='display ip routing-table '+(f'vpn-instance {vrf} ' if vrf else '')+target
        elif k=='ike':cmd='display ike sa'
        elif k=='ipsec':cmd='display ipsec sa'
        elif k=='lldp':cmd='display lldp neighbor brief';token(target,'Voisin LLDP')
        else:cmd='display interface '+token(target,'Interface')
    t['command']=cmd;return t
def evaluate(t,out,code=None):
    k=t['type'];target=t['target'];expect=t['expect'];lo=out.lower(); lines=out.splitlines()
    if re.search(r'(?im)^\s*(error:|%\s*(?:error|unrecognized|invalid|incomplete)|unrecognized command|permission denied|traceback)',out): return 'INCONCLUANT'
    if k=='ping':
        m=re.search(r'(\d+(?:\.\d+)?)\s*%\s*packet loss',out,re.I)
        if not m:return 'INCONCLUANT'
        loss=float(m[1])
        return 'OK' if (loss==0 and expect=='reachable') or (loss==100 and expect=='blocked') else 'ÉCHEC'
    if k=='tcp':
        if 'TCP_OK' in out and code==0:return 'OK' if expect=='reachable' else 'ÉCHEC'
        if code not in (None,0) and re.search(r'(ConnectionRefusedError|TimeoutError|timed out)',out): return 'OK' if expect=='blocked' else 'ÉCHEC'
        return 'INCONCLUANT'
    if k=='bgp':
        matched=[l for l in lines if re.search(r'^\s*'+re.escape(target)+r'\s+',l)]
        if not matched:return 'INCONCLUANT'
        return 'OK' if any(re.search(r'\bEstablished\b',l,re.I) for l in matched) else 'ÉCHEC'
    if k=='ike':
        matched=[l for l in lines if re.search(r'(?<![\d.])'+re.escape(target)+r'(?=[:\s]|$)',l)]
        if not matched:return 'INCONCLUANT'
        return 'OK' if any(re.search(r'\bRD\b',l) and re.search(r'\bv2:2\b|\bv1:2\b|\bv2:1\b',l) for l in matched) else 'ÉCHEC'
    if k=='ipsec':
        # Une SA doit décrire le pair ET les deux sens ; pas de réussite sur simple existence de texte.
        blocks=re.split(r'(?im)^\s*(?:IPSec policy name|IPSec policy group)\s*:',out)
        for b in blocks:
            if re.search(r'(?im)^\s*Tunnel remote\s*:\s*'+re.escape(target)+r'\s*$',b) and re.search(r'(?i)Outbound ESP SAs',b) and re.search(r'(?i)Inbound ESP SAs',b) and len(re.findall(r'(?im)^\s*SPI\s*:\s*(?:0x)?[0-9a-f]+',b))>=2:return 'OK'
        return 'INCONCLUANT'
    if k=='route':
        try:
            for l in lines:
                m=re.match(r'\s*(\d+\.\d+\.\d+\.\d+/\d+)\s+\S+\s+\d+',l)
                if m and ipaddress.IPv4Address(target) in ipaddress.IPv4Network(m[1],strict=False):return 'OK'
        except ValueError: pass
        return 'INCONCLUANT'
    if k=='interface':
        m=re.search(r'(?im)^\s*'+re.escape(target)+r'\s+current state\s*:\s*(UP|DOWN)',out)
        if m:return 'OK' if m[1]=='UP' and re.search(r'(?i)Line protocol current state\s*:\s*UP',out) else 'ÉCHEC'
        return 'INCONCLUANT'
    if k=='lldp':return 'OK' if any(target in l.split() for l in lines if not l.lower().startswith('display')) else 'INCONCLUANT'
    return 'INCONCLUANT'
def simulate(pl, fail=False):
    res=[]
    for i,t in enumerate(pl['tests']):
        status='ÉCHEC' if fail and i==min(2,len(pl['tests'])-1) else 'OK'
        res.append({**t,'status':status,'output':f'SIMULATION — {t["expect"]} {"non obtenu" if status=="ÉCHEC" else "obtenu"}','simulated':True})
    return {'mode':'SIMULATION','status':'ÉCHEC' if any(r['status']!='OK' for r in res) else ('OK' if res else 'INCONCLUANT'),'tests':res,'events':[{'device':d,'message':f'Simulation de {len(x["commands"])} commandes; aucun envoi.'} for d,x in pl['configs'].items()],'note':'Résultats fictifs de laboratoire, pas de preuve de fonctionnement réseau.'}
