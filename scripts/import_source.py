#!/usr/bin/env python3
"""Rebuild the MyST edition from the preserved Lardbucket HTML archive (requires pandoc)."""
import argparse
import hashlib
import json
import re
from source_archive import preserve_pages
from web_images import use_web_images
from pathlib import Path
from indexed_html import (
    chapter_question,
    clean_math, convert_tables, discover_pages, label, pandoc, rewrite_links,
)

from figure_replacements import prepare_figures, figure_node, asset_record

from bs4 import BeautifulSoup
import yaml

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = 'https://2012books.lardbucket.org/books/introduction-to-chemistry-general-organic-and-biological/'
REVISION = 'Lardbucket archive, preserved 2012-12-29; retrieved 2026-11-02'


def add_review_links(text, path):
    if path.parent.name != 'chapters':
        return text
    target = f'review-{path.name.split("-")[1]}-practice'
    heading = '### Additional Exercises'
    if text.count('\n' + heading + '\n') != 1:
        raise ValueError(f'Check the chapter-end exercises in {path}')
    text = text.replace('\n' + heading + '\n', f'\n({target})=\n{heading}\n')
    summary = f'review-{path.name.split("-")[1]}-summary'
    text, count = re.subn(r'^## [\d.]+ End-of-Chapter Material$', rf'({summary})=\n\g<0>', text, flags=re.M)
    if count != 1:
        raise ValueError(f'Check the chapter summary in {path}')
    nav = f'[Chapter summary](#{summary}) · [Additional exercises](#{target})'
    # Keep edition-specific activities separate from the archived source.
    guides = json.loads(Path(__file__).with_name('chapter-closings.json').read_text(encoding='utf-8'))
    guide = guides[path.name]
    target = 'check-' + path.name.split('-')[1]
    example = guide.get('example')
    if example:
        anchor = target.replace('check-', 'worked-')
        if not example['markdown'].startswith(f"({anchor})=\n## {example['title']}\n"):
            raise ValueError(f'Check the worked example heading in {path}')
        nav += f" · [{example['title']}](#{anchor})"
        text = text.rstrip() + '\n\n' + example['markdown']
    nav += f' · [Before you move on](#{target})' + chapter_question(path)
    for heading, anchor in guide.get('anchors', {}).items():
        if text.count(f'\n{heading}\n') != 1:
            raise ValueError(f'Check the review destination {heading} in {path}')
        text = text.replace(f'\n{heading}\n', f'\n({anchor})=\n{heading}\n')
    text = text.rstrip() + f"\n\n({target})=\n## Before you move on\n\n{guide['prompt']}\n"
    if 'next' in guide:
        text += f"\nNext · {guide['next']}\n"
    text = re.sub(r'^# .+$', lambda m: f'{m[0]}\n\n{nav}', text, count=1, flags=re.M)
    return (f"---\ndownloads:\n  - file: ../exports/{path.stem}.pdf\n"
            "    title: Download chapter PDF\n    static: true\n---\n\n" + text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Extracted upstream repository')
    args = parser.parse_args()
    source = args.source.resolve()
    index, entries = discover_pages(source)

    replacements_ledger = prepare_figures(source, entries)

    referenced, fallbacks = rewrite_links(index, entries, UPSTREAM)

    manifest = {'upstream': UPSTREAM, 'revision': REVISION,
                'archive_sha256': '47dd229428df6206601a9ebd8fdf0cce789a9d60da0951ad99b94cb3da46c329',
                'index_sha256': hashlib.sha256((source / 'index.html').read_bytes()).hexdigest(),
                'pages': [], 'assets': {}, 'web_assets': {},
                'source_link_fallbacks': fallbacks}
    for entry in entries:
        body = entry['body']
        counts = {name: len(body.select(selector)) for name, selector in
                  [('images', 'img'), ('math', 'math'), ('tables', 'table'),
                   ('questions', '.question'), ('answers', '.answer')]}
        # Two source MathML nodes are empty layout placeholders.
        counts['math'] = sum(bool(node.get_text(strip=True)) for node in body.select('math'))
        # Publisher HTML places introductory paragraphs directly inside lists.
        # Move those outside so pandoc cannot count them as extra problems.
        for listing in list(body.select('ol, ul')):
            for child in list(listing.children):
                if child.name and child.name != 'li':
                    child.extract()
                    listing.insert_before(child)
        replacements = {}

        def token(value, block=False):
            key = f'CHEMISTRYTOKEN{len(replacements):06d}END'
            replacements[key] = value
            tag = BeautifulSoup('<p></p>' if block else '<span></span>', 'html.parser').find()
            tag.string = key
            return tag

        # Keep definitions and source notes out of running sentences.
        footnotes = []
        for note in list(body.select('.glossdef, .footnote')):
            if not note.get_text(strip=True) and not note.find(['img', 'math']):
                note.decompose()
                continue
            key = f'chem-{len(footnotes) + 1}'
            content = BeautifulSoup('<div></div>', 'html.parser').div
            for child in list(note.contents):
                content.append(child.extract())
            footnotes.append((key, content))
            note.replace_with(token(f'[^{key}]'))
        for key, content in footnotes:
            p = BeautifulSoup('<p></p>', 'html.parser').p
            p.string = f'CHEMISTRYFOOTNOTE{key}END'
            body.append(p)
            body.append(content)

        # Render figures as MyST directives, substituting restricted assets
        # before any file copy. Original restricted image bytes never enter the book.
        for figure in list(body.select('.figure, .informalfigure')):
            if figure.find_parent(class_=lambda c: c and ('figure' in c)):
                continue
            figure.replace_with(token(figure_node(figure, source, entry, replacements_ledger, manifest), block=True))
        for image in body.select('img'):
            record = asset_record(image, source, entry, replacements_ledger, manifest)
            image['src'] = '/' + record['path']
            image['alt'] = record['alt']

        # MathML in this edition occasionally uses typographic dashes as minus
        # signs and bullet glyphs as multiplication dots. Use TeX-safe forms.
        for math in body.select('math'):
            for string in list(math.find_all(string=True)):
                value = str(string).replace('–', '-').replace('−', '-').replace('—', '-')
                value = value.replace('•', '·').replace('⋅', '·').replace('¯', '‾')
                string.replace_with(value)

        # Source heading levels flatten nested sections; restore the DOM hierarchy.
        if entry['file'].startswith('appendices/'):
            heading = body.find('h1')
            if heading:
                heading.clear()
                heading.string = entry['title']
        for heading in body.find_all(re.compile(r'^h[1-6]$')):
            sections = len([p for p in heading.parents if 'section' in p.get('class', [])])
            if heading.name in ('h1', 'h2'):
                heading.name = f'h{min(6, max(1, sections + 1))}'

        for tag in list(body.select('[id]')):
            if tag['id'] in referenced:
                anchor = token(f'({label(tag["id"])})=', block=True)
                # Labels attach to block nodes; inline source targets attach to
                # the containing paragraph, keeping prose readable.
                block = tag
                while block.name not in ('div', 'p', 'table', 'h1', 'h2', 'h3', 'h4', 'li') and block.parent != body:
                    block = block.parent
                block.insert_before(anchor)

        convert_tables(body, token)

        for callout in list(body.select('.learning_objectives, .key_takeaways, .callout')):
            heading = callout.find(re.compile(r'^h[1-6]$'), recursive=False)
            title = heading.get_text(' ', strip=True) if heading else ''
            if not title:
                continue
            kind = 'note' if 'learning_objectives' in callout.get('class', []) else 'important'
            if title.startswith('Example'):
                kind = 'admonition'
            depth = len([p for p in callout.parents if set(p.get('class', [])) & {'learning_objectives', 'key_takeaways', 'callout'}])
            fence = '`' * (12 - min(depth, 2))
            callout.insert_before(token(f'{fence}{{{kind}}} {title}', block=True))
            callout.insert_after(token(fence, block=True))
            heading.decompose()

        # Strip publisher layout attributes; math and table geometry stay intact.
        for tag in list(body.find_all()):
            if tag.find_parent('math') or tag.name == 'math':
                continue
            tag.attrs = {k: v for k, v in tag.attrs.items() if k in ('href', 'src', 'alt', 'rowspan', 'colspan', 'start')}
            if tag.name in ('div', 'span', 'a') and not tag.get('href') and not (tag.name == 'span' and tag.string and tag.string.startswith('CHEMISTRYTOKEN')):
                tag.unwrap()
        text = pandoc(body.decode_contents())
        for key, value in replacements.items():
            # A table inside a numbered problem must keep every line of its
            # options at the indentation pandoc assigned to that problem.
            def substitute(m):
                prefix = text[text.rfind('\n', 0, m.start()) + 1:m.start()]
                indentation = ' ' * len(prefix) if re.fullmatch(r'\s*(?:(?:\d+[.)]|[-+*])\s+)*', prefix) else ''
                return value.replace('\n', '\n' + indentation)
            text = re.sub(key, substitute, text)
        # Adjacent block equations must be separate Markdown blocks.
        def separate_equations(m):
            prefix = text[text.rfind('\n', 0, m.start()) + 1:m.start()]
            indentation = re.match(r'[ \t]*', prefix)[0]
            return '$$\n\n' + indentation + '$$'
        text = re.sub(r'\$\$[ \t]+\$\$', separate_equations, text)
        text = re.sub(r'\$\$.*?\$\$|(?<!\\)\$(?!\$)[^$]*(?<!\\)\$', clean_math, text, flags=re.S)
        # A source em dash emitted as --- must not become a thematic break
        # inside a table cell. Nonbreaking spaces keep empty cells explicit.
        text = re.sub(r'(?m)^([ \t]*(?:- )?- )---[ \t]*$', r'\1&mdash;', text)
        for key, _ in footnotes:
            marker = f'CHEMISTRYFOOTNOTE{key}END'
            start = text.index(marker)
            end = text.find('CHEMISTRYFOOTNOTE', start + len(marker))
            if end < 0:
                end = len(text)
            content = text[start + len(marker):end].strip()
            definition = f'[^{key}]: ' + content.replace('\n', '\n    ')
            text = text[:start] + definition + '\n\n' + text[end:]
        text = re.sub(r'\n{3,}', '\n\n', text).strip() + '\n'
        # The license page's source starts at h3; give every document an H1.
        if not re.search(r'^# ', text, re.M):
            text = '# ' + entry['title'] + '\n\n' + text
        if entry['file'].startswith('appendices/'):
            notice = ('```{note} Historical source data\n'
                      'The table below preserves the source edition’s atomic-weight data and provisional '
                      'element names. It is a historical reference, not a current IUPAC data table. '
                      'The replacement diagram uses all 118 official element symbols and CIAAW abridged '
                      '2024 atomic weights. Consult [CIAAW](https://www.ciaaw.org/abridged-atomic-weights.htm) '
                      'for the published weights and uncertainties.\n```\n\n')
            text = re.sub(r'(^# [^\n]+\n\n)', lambda m: m[0] + notice, text, count=1, flags=re.M)
        target = ROOT / entry['file']
        target.parent.mkdir(parents=True, exist_ok=True)
        text = add_review_links(text, target)
        text = use_web_images(ROOT, text, manifest['web_assets'])
        target.write_text(text)
        archive = source / entry['source']
        manifest['pages'].append({k: entry[k] for k in ('source', 'file', 'title')} | counts |
                                 {'source_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
                                  'markdown_sha256': hashlib.sha256(text.encode()).hexdigest()})
        print(f'Converted {entry["file"]}', flush=True)

    preserve_pages(ROOT, source, manifest)
    (ROOT / 'source' / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    config = yaml.safe_load((ROOT / 'myst.yml').read_text())
    config['project']['toc'] = [{'file': 'index.md'}, {'title': 'Front matter', 'children': [{'file': 'front/license.md', 'searchable': False}] + [{'file': e['file']} for e in entries if e['file'].startswith('front/')]},
                                {'title': 'Chapters', 'children': [{'file': e['file']} for e in entries if e['file'].startswith('chapters/')]},
                                {'title': 'Appendices and credits', 'children': [{'file': e['file']} for e in entries if e['file'].startswith('appendices/')]}, {'file': 'SOURCES.md', 'searchable': False}, {'file': 'image-credits.md', 'searchable': False}, {'file': 'FIGURE-AUDIT.md', 'searchable': False}]
    (ROOT / 'myst.yml').write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True))
    # Credits and replacement records are regenerated by prepare_figures().
    print(f'Imported {len(entries)} pages and {len(manifest["assets"])} assets; {len(fallbacks)} upstream link defects recorded.')


if __name__ == '__main__':
    main()
