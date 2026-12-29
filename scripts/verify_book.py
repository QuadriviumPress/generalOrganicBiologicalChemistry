#!/usr/bin/env python3
"""Verify complete source coverage and rights records."""
import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class SourceIndex(HTMLParser):
    def __init__(self):
        super().__init__()
        self.heading = False
        self.pages = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'h3':
            self.heading = True
        if tag == 'a' and self.heading and attrs.get('href', '').endswith('.html'):
            self.pages.add(attrs['href'])

    def handle_endtag(self, tag):
        if tag == 'h3':
            self.heading = False


def image_paths(text):
    return set(re.findall(r'!\[[^\n]*?\]\(([^\s)]+)', text) +
               re.findall(r'\{figure\}\s+([^\s]+)', text))


def main():
    manifest = json.loads((ROOT / 'source/manifest.json').read_text())
    plans = json.loads((ROOT / 'figure-replacements.json').read_text())['entries']
    errors = []
    index = SourceIndex()
    index.feed((ROOT / 'source/index.html').read_text())
    if sha(ROOT / 'source/index.html') != manifest['index_sha256']:
        errors.append('Source table of contents checksum mismatch.')
    pages = manifest['pages']
    source_pages = {p['source'] for p in pages}
    if source_pages != index.pages or len(pages) != 24:
        errors.append('Import must cover all 24 top-level source pages exactly once.')
    chapters = [p for p in pages if p['file'].startswith('chapters/')]
    numbers = {int(re.match(r'Chapter (\d+):', p['title'])[1]) for p in chapters}
    if numbers != set(range(1, 21)) or len(chapters) != 20:
        errors.append('All 20 chapters must be present, in order.')
    documents = {}
    for p in pages:
        source = ROOT / 'source' / p['source']
        if not source.is_file() or sha(source) != p['source_sha256']:
            errors.append(f'Source missing or modified: {source}')
        path = ROOT / p['file']
        if not path.is_file():
            errors.append(f'Missing imported page: {path}')
            continue
        text = path.read_text()
        documents[p['file']] = text
        if not re.search(r'^# ', text, re.M):
            errors.append(f'Missing H1: {p["file"]}')
        if 'CHEMISTRYTOKEN' in text or 'CHEMISTRYFOOTNOTE' in text:
            errors.append(f'Unexpanded conversion marker: {p["file"]}')
        original_images = re.findall(r'<img\b[^>]*src="([^"]+)"', source.read_text())
        active = image_paths(text)
        for image in original_images:
            if image.startswith('shared/'):
                continue
            plan = plans.get(Path(image).stem[:8])
            expected = ['/' + a['path'] for a in plan['assets']] if plan else ['/images/' + image]
            if not all(path in active for path in expected):
                errors.append(f'Lost source image or replacement: {p["file"]}: {image}')
    for name in ('index.md', 'SOURCES.md', 'front/license.md', 'image-credits.md', 'FIGURE-AUDIT.md'):
        documents[name] = (ROOT / name).read_text()
    restricted_hashes = {p['original_sha256'] for p in plans.values()}
    for key, plan in plans.items():
        text = documents[plan['page']]
        if '/images/' + plan['original_asset'] in text:
            errors.append(f'Replaced original is still referenced: {key}')
        if (ROOT / 'images' / plan['original_asset']).exists():
            errors.append(f'Replaced original bytes are still shipped: {key}')
        for a in plan['assets']:
            for field in ('path', 'title', 'alt', 'credit', 'license', 'license_url', 'source', 'sha256'):
                if not a.get(field):
                    errors.append(f'Incomplete replacement provenance: {key}: {field}')
            if a['license_url'] not in text or a['credit'] not in text:
                errors.append(f'Replacement credit not visible: {key}')
            if not (ROOT / a['path']).is_file() or sha(ROOT / a['path']) != a['sha256']:
                errors.append(f'Replacement missing or modified: {a["path"]}')
    for name, asset in manifest['assets'].items():
        path = ROOT / name
        if not path.is_file() or sha(path) != asset['sha256']:
            errors.append(f'Missing or modified book asset: {name}')
        for field in ('credit', 'license', 'source', 'alt'):
            if not asset.get(field):
                errors.append(f'Missing asset {field}: {name}')
    for path in (ROOT / 'images').rglob('*'):
        if path.is_file() and sha(path) in restricted_hashes:
            errors.append(f'Restricted/replaced source bytes found: {path}')
    toc = (ROOT / 'myst.yml').read_text()
    for name in documents:
        if name not in toc:
            errors.append(f'Page missing from TOC: {name}')
    if errors:
        raise SystemExit('\n'.join(errors))
    print(f'Verified all {len(pages)} source pages (20 chapters, three front pages, appendix), '
          f'{len(manifest["assets"])} assets, {len(plans)} replacements; '
          'no restricted originals shipped.')


if __name__ == '__main__':
    main()
