import json
import posixpath
import re
import sys
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / 'tools'
SITE_URL = 'https://school50.lviv.ua/'
LIMIT = 100
MONTHS = ('січня', 'лютого', 'березня', 'квітня', 'травня', 'червня', 'липня', 'серпня',
          'вересня', 'жовтня', 'листопада', 'грудня')
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source',
        'track', 'wbr'}
ATTRIBUTE = re.compile(r'[^\s=>]+(?:="[^"]*")?')
LIST_LINK = re.compile(r'^( *)<li>(<a [^>]*>.*</a>)</li>$')
LINK = re.compile(r'^( *)<a ([^>]*)>(.*)</a>$')
OPEN_LINK = re.compile(r'^( *)<a ([^>]*)>$')
CURRENT_AREAS = ('topbar__nav', 'id="mobilenav-', 'mobilenav__utility')
AREAS = CURRENT_AREAS + ('mainnav__list', 'mega__links', 'footer__list', 'mobilenav__direct',
                        'class="mainbar"')


class Node:
    def __init__(self, tag, attrs, parent):
        self.tag = tag
        self.attrs = dict(attrs)
        self.parent = parent
        self.children = []

    def classes(self):
        return (self.attrs.get('class') or '').split()

    def walk(self):
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.walk()

    def find(self, tag=None, class_name=None):
        for node in self.walk():
            if (not tag or node.tag == tag) and (not class_name or class_name in node.classes()):
                yield node

    def text(self):
        parts = []
        for child in self.children:
            if isinstance(child, str):
                parts.append(child)
            elif child.attrs.get('aria-hidden') != 'true' and child.tag not in ('script', 'style'):
                if 'visually-hidden' not in child.classes():
                    parts.append(child.text())
        return ''.join(parts)

    def inside(self, class_name):
        node = self
        while node:
            if class_name in node.classes():
                return True
            node = node.parent
        return False

    def label(self):
        return re.sub(r'[ \t\r\n]+', ' ', self.text()).replace('\xa0', ' ').strip()


class Tree(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.root = Node('', [], None)
        self.current = self.root
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.current)
        self.current.children.append(node)
        if tag not in VOID:
            self.current = node

    def handle_startendtag(self, tag, attrs):
        self.current.children.append(Node(tag, attrs, self.current))

    def handle_endtag(self, tag):
        node = self.current
        while node.parent and node.tag != tag:
            node = node.parent
        if node.parent:
            self.current = node.parent

    def handle_data(self, data):
        self.current.children.append(data)


def read(path):
    return path.read_text(encoding='utf-8').replace('\r\n', '\n')


def write(path, text, changed, check):
    data = text.encode('utf-8')
    if path.exists() and path.read_bytes() == data:
        return
    changed.append(path.relative_to(ROOT).as_posix())
    if not check:
        path.write_bytes(data)


def page_paths():
    skip = {'tools'}
    found = []
    for path in ROOT.rglob('*.html'):
        parts = path.relative_to(ROOT).parts
        if parts[0] not in skip and not any(part.startswith('.') for part in parts):
            found.append(path.relative_to(ROOT).as_posix())
    return sorted(found)


def relative(page, target):
    path, mark, anchor = target.partition('#')
    if page == '404.html':
        if path == 'index.html':
            path = ''
        elif path.endswith('.html'):
            path = path[:-5]
        return '/' + path + mark + anchor
    return posixpath.relpath(path, posixpath.dirname(page) or '.') + mark + anchor


def split_tag(indent, attributes, end):
    lines = [f'{indent}<a']
    lines += [f'{indent}  {item}' for item in ATTRIBUTE.findall(attributes)]
    lines.append(f'{indent}{end}')
    return lines


def wrap(line):
    if len(line) <= LIMIT:
        return [line]
    match = LIST_LINK.match(line)
    if match:
        indent = match[1]
        return [f'{indent}<li>', *wrap(f'{indent}  {match[2]}'), f'{indent}</li>']
    match = LINK.match(line)
    if match:
        return split_tag(match[1], match[2], f'>{match[3]}</a>')
    match = OPEN_LINK.match(line)
    if match:
        return split_tag(match[1], match[2], '>')
    return [line]


def render(template, page, section):
    lines = []
    area = ''
    for line in template.splitlines():
        for marker in AREAS:
            if marker in line:
                area = marker
        target = re.search(r'href="\{root\}([^"#]*)"', line)
        current = ''
        if target and 'mainnav__link' in line and target[1] == section:
            current = 'true'
        elif target and target[1] == page and area in CURRENT_AREAS:
            current = 'page'
        if current:
            line = re.sub(
                r'(<a [^>]*)>',
                lambda match: f'{match[1]} aria-current="{current}">', line, count=1)
        lines.append(re.sub(
            r'\b(href|src|action)="\{root\}([^"]*)"',
            lambda match: f'{match[1]}="{relative(page, match[2])}"', line))
    html = '\n'.join(lines)
    if section in SECTIONS:
        html = open_submenu(html, SECTIONS[section])
    return '\n'.join(part for line in html.splitlines() for part in wrap(line))


def open_submenu(html, name):
    html = re.sub(
        rf'aria-expanded="false"(\s+aria-controls="mobilenav-{name}")',
        lambda match: f'aria-expanded="true"{match[1]}', html)
    return html.replace(f'<ul id="mobilenav-{name}" hidden>', f'<ul id="mobilenav-{name}">')


SECTIONS = {}


def json_blocks(page, source):
    blocks = []
    for match in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', source, re.S):
        try:
            blocks.append(json.loads(match[1]))
        except ValueError as error:
            sys.exit(f'{page}: помилка в JSON-LD: {error}')
    return blocks


def breadcrumbs(blocks):
    for block in blocks:
        if block.get('@type') == 'BreadcrumbList':
            return block['itemListElement']
    return []


def page_of(url):
    path = url.replace(SITE_URL, '').split('#')[0]
    return f'{path}.html' if path else 'index.html'


def updated_date(source):
    match = re.search(r'<p class="updated">[^<]*<time datetime="([\d-]+)"', source)
    return match[1] if match else ''


def long_date(iso):
    year, month, day = iso.split('-')
    return f'{int(day)} {MONTHS[int(month) - 1]} {year}'


def short_date(iso):
    year, month, day = iso.split('-')
    return f'{day}.{month}.{year}'


def active_alert(template):
    alert = template.strip('\n')
    until = re.search(r'data-until="([\d-]+)"', alert)
    return '' if until and until[1] < date.today().isoformat() else alert


def apply_shared(page, source, partials, latest):
    crumbs = breadcrumbs(json_blocks(page, source))
    section = page_of(crumbs[1]['item']) if len(crumbs) > 1 else ''
    if section not in SECTIONS and section != 'kontakty.html':
        section = ''
    source = re.sub(
        r'(<p class="updated">[^<]*<time datetime="([\d-]+)">)[^<]*',
        lambda match: match[1] + long_date(match[2]), source)
    alert = active_alert(partials['alertbar'])
    until = re.search(r'data-alert="[^"]*"(?:\s+data-until="[^"]*")?', alert)
    source = re.sub(r'<html\s[^>]*>', lambda match: html_tag(until), source, count=1)
    if until:
        alert = re.sub(r'\n\s+data-alert="[^"]*"', '', alert)
        alert = re.sub(r'\n\s+data-until="[^"]*"', '', alert)
    blocks = [part for part in (alert, partials['header'].strip('\n')) if part]
    top = render('\n'.join(blocks), page, section)
    start = source.index('Перейти до змісту</a>\n') + len('Перейти до змісту</a>\n')
    end = source.index('</header>\n', start) + len('</header>\n')
    source = source[:start] + top + '\n' + source[end:]
    footer = partials['footer'].strip('\n').replace('{updated}', latest)
    footer = footer.replace('{updated_short}', short_date(latest))
    start = source.rindex('    <footer')
    end = source.index('</footer>\n', start) + len('</footer>\n')
    return source[:start] + render(footer, page, '') + '\n' + source[end:]


def html_tag(alert):
    if not alert:
        return '<html lang="uk">'
    attributes = ''.join(f'\n  {item}' for item in ATTRIBUTE.findall(alert[0]))
    return f'<html\n  lang="uk"{attributes}\n>'


def meta(tree, name):
    for node in tree.find('meta'):
        if node.attrs.get('name') == name:
            return node.attrs.get('content') or ''
    return ''


def resolve(page, url):
    if re.match(r'[a-z]+:', url):
        return url
    path, mark, anchor = url.partition('#')
    path = posixpath.normpath(posixpath.join(posixpath.dirname(page), path)) if path else page
    return path + mark + anchor


def headings(main):
    found = []
    for node in main.walk():
        if node.tag in ('h2', 'h3') and not node.inside('featured'):
            if 'visually-hidden' in node.classes():
                continue
            label = node.label()
            if label and label not in found:
                found.append(label)
    return found


def search_entries(sources, settings):
    pages, documents, seen = [], [], set()
    for page in ordered(sources, settings):
        source = sources[page]
        if 'noindex' in source.split('</head>')[0]:
            continue
        tree = Tree(source).root
        main = next(tree.find('main'))
        extra = settings['search'].get(page, {})
        title = extra.get('title') or next(main.find('h1')).label()
        crumbs = breadcrumbs(json_blocks(page, source))
        entry = {'title': title, 'url': page}
        if len(crumbs) > 2:
            entry['section'] = crumbs[1]['name']
        entry['description'] = meta(tree, 'description')
        words = [extra['synonyms']] if extra.get('synonyms') else []
        entry['keywords'] = ' · '.join(words + headings(main))
        pages.append(entry)
        place = crumbs[-1]['name'] if crumbs else title
        for row in main.find('li', 'doc'):
            link = next(row.find('a', 'doc__link'), None)
            if not link or row.inside('featured'):
                continue
            name = next(link.find(class_name='doc__title'), link).label()
            url = resolve(page, link.attrs['href'])
            if (name, url) in seen:
                continue
            seen.add((name, url))
            documents.append({'title': name, 'url': url, 'section': place, 'isDocument': True})
    return pages + documents


def ordered(sources, settings):
    known = [page for page in settings['order'] if page in sources]
    return known + sorted(page for page in sources if page not in known)


def quote(value):
    if value is True:
        return 'true'
    mark = '"' if "'" in value else "'"
    escaped = value.replace('\\', '\\\\').replace(mark, '\\' + mark)
    return mark + escaped + mark


def search_script(entries):
    lines = ['window.SEARCH_INDEX = [']
    for entry in entries:
        lines.append('  {')
        for key, value in entry.items():
            line = f'    {key}: {quote(value)},'
            if len(line) > LIMIT:
                lines += [f'    {key}:', f'      {quote(value)},']
            else:
                lines.append(line)
        lines.append('  },')
    lines.append('];')
    return '\n'.join(lines) + '\n'


def sitemap(sources, settings, latest):
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for page in ordered(sources, settings):
        source = sources[page]
        if 'noindex' in source.split('</head>')[0]:
            continue
        address = '' if page == 'index.html' else page[:-5]
        lines += ['  <url>', f'    <loc>{SITE_URL}{address}</loc>',
                  f'    <lastmod>{updated_date(source) or latest}</lastmod>', '  </url>']
    lines.append('</urlset>')
    return '\n'.join(lines) + '\n'


def main():
    check = '--check' in sys.argv
    settings = json.loads(read(TOOLS / 'site.json'))
    SECTIONS.update(settings['sections'])
    partials = {name: read(TOOLS / 'partials' / f'{name}.html')
                for name in ('alertbar', 'header', 'footer')}
    sources = {page: read(ROOT / page) for page in page_paths()}
    latest = max(filter(None, map(updated_date, sources.values())))
    changed = []
    for page in sources:
        sources[page] = apply_shared(page, sources[page], partials, latest)
        write(ROOT / page, sources[page], changed, check)
    index = search_script(search_entries(sources, settings))
    write(ROOT / 'assets/js/search-index.js', index, changed, check)
    write(ROOT / 'sitemap.xml', sitemap(sources, settings, latest), changed, check)
    for name in changed:
        print(name)
    print(f'{"Застаріли" if check else "Оновлено"} файлів: {len(changed)}')
    if check and changed:
        sys.exit(1)


if __name__ == '__main__':
    main()
