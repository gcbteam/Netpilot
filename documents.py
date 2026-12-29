import io,re,shutil,subprocess,tempfile,os,ipaddress,zipfile,html,json
from pathlib import Path
from engine import SCHEMA
def spreadsheet(raw):
    import openpyxl
    # Défense préalable contre un fichier ZIP disproportionné.
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sum(x.file_size for x in z.infolist())>40_000_000:raise ValueError('Classeur décompressé trop volumineux.')
    w=openpyxl.load_workbook(io.BytesIO(raw),read_only=True,data_only=False,keep_links=False)
    project={}
    try:
        for key,meta in SCHEMA.items():
            if key not in w.sheetnames:raise ValueError(f'Onglet manquant : {key}')
            s=w[key];rows=s.iter_rows(min_row=1,max_row=510,max_col=20,values_only=False);header=None;out=[]
            for row in rows:
                vals=[str(c.value).strip() if c.value is not None else '' for c in row]
                if header is None:
                    if set(meta['fields']).issubset(vals):header={f:vals.index(f) for f in meta['fields']}
                    continue
                if not any(vals):continue
                if any(row[i].data_type=='f' for i in header.values()):raise ValueError(f'{key}: formules interdites; renseigner des valeurs.')
                data={f:row[i].value if row[i].value is not None else '' for f,i in header.items()}
                if any(str(x).strip() for x in data.values()):out.append(data)
            if header is None:raise ValueError(f'{key}: colonnes obligatoires introuvables')
            project[key]=out
    finally:w.close()
    return project
def recognize(raw,name):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS=24_000_000
    path=shutil.which('tesseract') or (r'C:\Program Files\Tesseract-OCR\tesseract.exe' if os.path.isfile(r'C:\Program Files\Tesseract-OCR\tesseract.exe') else None)
    texts=[];notes=[]
    def ocr(img):
        if not path:notes.append('OCR absent : installer Tesseract OCR Windows (anglais).');return ''
        with tempfile.TemporaryDirectory() as t:
            fn=Path(t)/'image.png';img.thumbnail((2500,2500));img.convert('RGB').save(fn)
            proc=subprocess.run([path,str(fn),'stdout','-l','eng','--psm','11'],capture_output=True,timeout=30)
            if proc.returncode:notes.append('OCR : erreur de lecture.');return ''
            return proc.stdout.decode('utf-8','replace')
    ext=Path(name).suffix.lower()
    if ext=='.pdf':
        import fitz
        with fitz.open(stream=raw,filetype='pdf') as doc:
            if doc.page_count>8:notes.append('Analyse limitée aux 8 premières pages.')
            for p in (doc[i] for i in range(min(doc.page_count,8))):
                text=p.get_text()
                if len(text.strip())<40:
                    pix=p.get_pixmap(matrix=fitz.Matrix(1.5,1.5),alpha=False);text+=ocr(Image.open(io.BytesIO(pix.tobytes('png'))))
                texts.append(text)
    elif ext in ('.png','.jpg','.jpeg','.webp','.bmp'):
        texts.append(ocr(Image.open(io.BytesIO(raw))))
    else:raise ValueError('Format : PDF, PNG, JPG, WEBP ou BMP.')
    full='\n'.join(texts)[:60000]
    ips=[]
    for m in re.findall(r'\b(?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?\b',full):
        try:
            ipaddress.ip_interface(m) if '/' in m else ipaddress.ip_address(m)
            if m not in ips:ips.append(m)
        except ValueError:pass
    ports=sorted(set(re.findall(r'(?i)\b(?:GigabitEthernet|GE|XGE|10GE|25GE|Eth-Trunk|Vlanif|LoopBack|Ethernet|eth)\s*\d+(?:/\d+){0,3}\b',full)))
    names=sorted(set(re.findall(r'(?i)\b(?:[A-Z0-9]+[-_])?(?:SW|RTR|ROUTER|FW|R|CORE|ACCESS|USG)[-_]?\d+[A-Z0-9_-]*\b',full)))
    return {'text':full,'ips':ips,'ports':ports,'names':names,'notes':notes+['Suggestions OCR uniquement. Les liaisons et les adresses d’administration doivent être associées et validées par un ingénieur.']}
def export_lld(pl):
    e=html.escape
    parts=['<!doctype html><html lang="fr"><meta charset="utf-8"><title>NetPilot Campus — LLD</title><style>body{font:15px Arial;color:#173246;margin:40px}h1{color:#103e63}h2{border-bottom:2px solid #1ca69a;padding-bottom:6px}table{border-collapse:collapse;width:100%;font-size:12px}td,th{border:1px solid #cbd5e1;padding:7px;text-align:left;overflow-wrap:anywhere}th{background:#e8f0f4}pre{background:#f0f5f7;padding:14px;white-space:pre-wrap}small{color:#456} @media print{body{margin:15mm}h2{break-after:avoid}tr{break-inside:avoid}}</style><h1>Low Level Design — Campus Huawei</h1><p>Plan d’intention, non as-built. Empreinte du projet : <small>'+e(pl['hash'])+'</small></p>']
    ds=pl['project']['devices'];sites=list(dict.fromkeys(x['site'] for x in ds));coords={}
    if sites:
        width=max(640,300*len(sites));height=max(150,75+80*max(sum(d['site']==site for d in ds) for site in sites))
        boxes=[];nodes=[];edges=[]
        for i,site in enumerate(sites):
            x=(i+.5)*width/len(sites);site_w=width/len(sites)-20
            boxes.append(f'<rect x="{x-site_w/2}" y="5" width="{site_w}" height="{height-10}" rx="12" fill="#f2f6f8" stroke="#abc1cc"/><text x="{x}" y="24" text-anchor="middle" font-weight="bold" fill="#244a65">{e(site)}</text>')
            for j,d in enumerate(xd for xd in ds if xd['site']==site):
                y=59+j*80;coords[d['id']]=(x,y)
                nodes.append(f'<rect x="{x-92}" y="{y-23}" width="184" height="48" rx="7" fill="#fff" stroke="#6f9ba9"/><text x="{x}" y="{y-3}" text-anchor="middle" font-weight="bold" fill="#173246">{e(d['id'])}</text><text x="{x}" y="{y+14}" text-anchor="middle" font-size="11" fill="#466a7a">{e(d['role'])}</text>')
        for l in pl['project']['links']:
            if l['a'] in coords and l['b'] in coords:
                x,y=coords[l['a']];xx,yy=coords[l['b']]
                edges.append(f'<line x1="{x}" y1="{y}" x2="{xx}" y2="{yy}" stroke="#377b96" stroke-width="2.5"><title>{e(l['port_a'])} — {e(l['port_b'])}</title></line>')
        parts.append(f'<h2>Topologie logique déclarée</h2><svg role="img" aria-label="Topologie" viewBox="0 0 {width} {height}" width="100%" xmlns="http://www.w3.org/2000/svg">'+''.join(boxes+edges+nodes)+'</svg>')
    for k,s in SCHEMA.items():
        rows=pl['project'][k]
        if not rows:continue
        fields=[f for f in s['fields'] if f not in ('fingerprint','username')]
        parts.append('<h2>'+e(s['label'])+'</h2><table><thead><tr>'+''.join('<th>'+e(f)+'</th>' for f in fields)+'</tr></thead><tbody>')
        for row in rows:parts.append('<tr>'+''.join('<td>'+e(row[f])+'</td>' for f in fields)+'</tr>')
        parts.append('</tbody></table>')
    parts.append('<h2>Contraintes et validations</h2><ul>'+''.join('<li>'+e(x)+'</li>' for x in pl['errors']+pl['warnings'])+'</ul>')
    parts.append('<h2>Configurations proposées</h2>')
    for d,c in pl['configs'].items():parts.append('<h3>'+e(d)+(' — VRP immédiat' if c['automatic'] else ' — Brouillon, non déployable')+'</h3><pre>'+e('\n'.join(c['commands']))+'</pre>')
    parts.append('<h2>Plan de recette (non exécuté)</h2><ul>'+''.join('<li>'+e(t['id']+' — '+t['device']+' — '+t['command']+' — attendu : '+t['expect'])+'</li>' for t in pl['tests'])+'</ul></html>')
    return ''.join(parts).encode()
def export_zip(pl):
    if pl['errors']:raise ValueError('Corriger les erreurs du projet.')
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        for d,c in pl['configs'].items():z.writestr(d+('.cfg' if c['automatic'] else '-BROUILLON.txt'),'\n'.join(c['commands'])+'\n')
        z.writestr('LLD.html',export_lld(pl))
        z.writestr('recette.json',json.dumps(pl['tests'],indent=2,ensure_ascii=False))
        z.writestr('AVERTISSEMENTS.txt','\n'.join(pl['warnings']))
    return b.getvalue()
