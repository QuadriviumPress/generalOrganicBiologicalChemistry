#!/usr/bin/env python3
"""Verify complete source coverage and rights records."""
import json
import re
from source_checks import image_paths, sha, verify_index, verify_assets
from pathlib import Path
from source_archive import original_pages
from web_images import displayed_sources, web_image_errors

ROOT = Path(__file__).resolve().parents[1]
originals = original_pages(ROOT)


def main():
    manifest = json.loads((ROOT / 'source/manifest.json').read_text())
    plans = json.loads((ROOT / 'figure-replacements.json').read_text())['entries']
    errors = []
    verify_index(ROOT, manifest, errors, 24, 20)
    errors += web_image_errors(ROOT, manifest['web_assets'])
    pages = manifest['pages']
    documents = {}
    for p in pages:
        source = originals / p['source']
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
        active = displayed_sources(image_paths(text), manifest['web_assets'])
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
    verify_assets(ROOT, manifest, errors, restricted_hashes, documents)
    if errors:
        raise SystemExit('\n'.join(errors))
    print(f'Verified all {len(pages)} source pages (20 chapters, three front pages, appendix), '
          f'{len(manifest["assets"])} assets, {len(plans)} replacements; '
          'no restricted originals shipped.')


if __name__ == '__main__':
    main()
