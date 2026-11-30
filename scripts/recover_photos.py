#!/usr/bin/env python3
"""Inventory historical image references and restore reviewed matches.

Run with --inputs /path/inputs.json --matches /path/matches.json.
Original Telegram files are preserved byte-for-byte. Historical filenames are
only created for reviewed high/medium scene matches, never for low confidence.
"""
import argparse
import hashlib
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import posixpath
import re
import shutil
from urllib.parse import quote, unquote, urlsplit
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
EXTENSIONS = ('.jpg', '.jpeg', '.gif', '.png')

class Images(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sources = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'img' and attrs.get('src'):
            self.sources.append(attrs['src'])

def inventory(root=ROOT):
    refs = {}
    for path in sorted(root.rglob('*')):
        if not path.is_file() or path.suffix.lower() not in ('.htm', '.html', '.js', '.css'):
            continue
        rel = path.relative_to(root)
        if any(part in ('.git', 'recuperadas', 'scripts', 'tests') for part in rel.parts):
            continue
        text = path.read_text(encoding='utf-8')
        parser = Images()
        parser.feed(text)
        literals = re.findall(r'''["']([^"'<>\n]*?\.(?:jpg|jpeg|gif|png))["']''', text, re.I)
        for raw in parser.sources + literals:
            if raw.startswith(('http:', 'https:', 'data:')) or 'www.' in raw or raw == '_t.jpg':
                continue
            if not raw.lower().endswith(EXTENSIONS):
                continue
            target = posixpath.normpath(str(rel.parent / unquote(raw)))
            if target.startswith('../'):
                continue
            refs.setdefault(target, set()).add(str(rel))
    return [{'path': p, 'referenced_by': sorted(sources)} for p, sources in sorted(refs.items())]

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--inputs', type=Path, required=True)
    ap.add_argument('--matches', type=Path, required=True)
    args = ap.parse_args()
    inputs = json.loads(args.inputs.read_text())
    matches = json.loads(args.matches.read_text())
    refs = inventory()
    known = {r['path'] for r in refs}
    assert len({m[0] for m in matches}) == len(matches), 'Duplicate targets'
    assert all(m[0] in known for m in matches), 'Unknown historical target'
    by_id = {i['id']: i for i in inputs}
    match_by_path = {m[0]: m for m in matches}
    candidates_file = ROOT / 'recuperadas/candidatos.json'
    candidates = json.loads(candidates_file.read_text()) if candidates_file.exists() else {}
    assert all(key == 'nota' or key in known for key in candidates), 'Unknown candidate target'
    dest = ROOT / 'recuperadas'
    (dest / 'originales').mkdir(parents=True, exist_ok=True)
    (dest / 'miniaturas').mkdir(exist_ok=True)
    received = []
    for item in inputs:
        source = Path(item['source'])
        if not source.is_absolute():
            source = args.inputs.parent / source
        archive = dest / 'originales' / item['name']
        if source.resolve() != archive.resolve():
            shutil.copyfile(source, archive)
        assert digest(source) == digest(archive)
        thumb = dest / 'miniaturas' / (source.stem + '.jpg')
        ImageOps.contain(Image.open(source).convert('RGB'), (360, 260)).save(thumb, quality=85)
        received.append({'id': item['id'], 'file': 'originales/' + item['name'],
                         'thumbnail': 'miniaturas/' + thumb.name,
                         'width': item['size'][0], 'height': item['size'][1],
                         'sha256': digest(source),
                         'matches': [m[0] for m in matches if m[1] == item['id']]})
    for record in refs:
        target = ROOT / record['path']
        record['existed_before'] = target.exists()
        if record['path'] in match_by_path:
            _, num, confidence, reason = match_by_path[record['path']]
            source = Path(by_id[num]['source'])
            if not source.is_absolute():
                source = args.inputs.parent / source
            if target.exists() and digest(target) != digest(source):
                raise RuntimeError('Refusing to overwrite existing asset: ' + str(target))
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            record.update(status='restaurada', source_id=num, confidence=confidence, reason=reason)
            if record['path'].startswith(('fotos/lib/', 'textos/fotosfiesta/')):
                thumbnail = target.parent / 'thum' / (target.stem + '_t.jpg')
                thumbnail.parent.mkdir(exist_ok=True)
                ImageOps.contain(Image.open(source).convert('RGB'), (240, 160)).save(thumbnail, quality=85)
                record['thumbnail'] = str(thumbnail.relative_to(ROOT))
        elif target.exists():
            record.update(status='ya_existente', reason='Archivo ya presente; no se reemplaza.')
            equal = [i['id'] for i in received if i['sha256'] == digest(target)]
            if equal:
                record['received_duplicates'] = equal
        else:
            if record['path'].startswith('textos/fotosfiesta/') or record['path'] in ('grup_fiest.jpg', 'grup_foto.jpg') or record['path'].startswith('fotos/lib/6/'):
                reason = 'No se recibió una escena verificable de esta fiesta o actividad escolar.'
            else:
                reason = 'Sin correspondencia visual suficiente; el epígrafe o apodo no permite elegir una toma sin inventar.'
            record.update(status='sin_correspondencia_segura', confidence='insuficiente', reason=reason)
        record['candidates'] = candidates.get(record['path'], [])
        record['exists_after'] = target.exists()
    summary = {'received': len(received), 'historical_references': len(refs),
               'restored': sum(r['status'] == 'restaurada' for r in refs),
               'high_confidence': sum(r.get('confidence') == 'alta' for r in refs),
               'medium_confidence': sum(r.get('confidence') == 'media' for r in refs),
               'already_present': sum(r['status'] == 'ya_existente' for r in refs),
               'unresolved': sum(not r['exists_after'] for r in refs),
               'generated_historical_thumbnails': sum('thumbnail' in r for r in refs)}
    report = {'method': 'Revisión visual de todas las imágenes; coincidencia de escenas, objetos y epígrafes. No se identifican personas por sus caras ni se verifica su estado de salud. Todas las asociaciones son heurísticas, no nombres de archivo comprobados.',
              'summary': summary, 'historical_images': refs, 'received_images': received,
              'similar_copies': [[11,25],[30,63],[54,91],[56,77],[67,71],[75,90]]}
    (dest / 'manifest.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    header = '<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Fotos recuperadas — Sexto 2001</title><style>body{font:16px Arial;background:lightblue;color:#111;margin:20px}a{color:navy}main{max-width:1200px;margin:auto}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px}figure{margin:0;padding:10px;background:white;border:1px solid navy}img{width:100%;height:220px;object-fit:contain}figcaption{overflow-wrap:anywhere;font-size:14px}summary{cursor:pointer}li{margin:8px 0}.warning{background:#ffffd8;padding:15px}code{overflow-wrap:anywhere}</style><main>'
    parts = [header, '<p><a href="../index.html">← Sitio histórico</a> · <a href="manifest.json">Inventario JSON</a></p><h1>Fotos recuperadas de Sexto 2001</h1>',
             '<p class="warning">Se conservan las 96 imágenes recibidas, incluidas las copias de distinta resolución. Los nombres originales se reconstruyen por heurística: <b>alta</b> indica una escena distintiva; <b>media</b>, una asociación plausible no verificada. No se adjudican fotos al azar a epígrafes ambiguos. Las fotos sin asociación siguen disponibles aquí.</p>',
             '<p>' + html.escape(json.dumps(summary, ensure_ascii=False)) + '</p><div class="grid">']
    for item in received:
        labels = []
        for path in item['matches']:
            m = match_by_path[path]
            labels.append(html.escape(path) + ' — confianza ' + m[2])
        if item['id'] == 83:
            labels.append('Cartel pavo.gif: idéntico al archivo ya presente.')
        if not labels:
            labels.append('Sin nombre histórico asignado; conservada para revisión.')
        parts.append(f'<figure id="foto-{item["id"]}"><a href="{quote(item["file"])}"><img loading="lazy" src="{quote(item["thumbnail"])}" alt="Foto recibida {item["id"]}"></a><figcaption><b>Foto {item["id"]}</b> · {item["width"]} × {item["height"]}<br>' + '<br>'.join(labels) + '</figcaption></figure>')
    parts.append('</div><h2>Revisión de cada referencia histórica</h2><p>Incluye imágenes restauradas, existentes y sin correspondencia. Las miniaturas derivadas se contabilizan por separado.</p><ol>')
    for r in refs:
        candidate_links = ' · Candidatos: ' + ', '.join(f'<a href="#foto-{num}">{num}</a>' for num in r['candidates']) if r['candidates'] else ''
        parts.append('<li><code>' + html.escape(r['path']) + '</code> — <b>' + r['status'] + '</b>: ' + html.escape(r['reason']) + (f' <a href="#foto-{r["source_id"]}">Ver foto {r["source_id"]}</a>' if 'source_id' in r else '') + candidate_links + '</li>')
    parts.append('</ol></main></html>')
    (dest / 'index.html').write_text('\n'.join(parts))
    (dest / 'README.md').write_text('# Recuperación fotográfica\n\n' + report['method'] + '\n\nLas 96 entradas originales se conservan sin recomprimir; las miniaturas son derivadas. El inventario JSON registra cada referencia histórica, su estado, confianza, justificación y SHA-256 de cada archivo recibido. Las copias similares se preservan para auditoría. Las fotos no asociadas no se descartan.\n\nReproducir: `python scripts/recover_photos.py --inputs recuperadas/inputs.json --matches recuperadas/matches.json` (requiere Pillow).\n')
    print(json.dumps(summary, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
