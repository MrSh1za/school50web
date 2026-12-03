import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENT = 'Mozilla/5.0 (compatible; school-site-link-check)'
SKIP = ('https://school50.lviv.ua',)
LOGIN = 'потрібен вхід у Google'


def collect():
    links = {}
    for path in sorted(ROOT.rglob('*.html')):
        name = path.relative_to(ROOT).as_posix()
        if name.startswith(('tools/', '.')):
            continue
        source = path.read_text(encoding='utf-8')
        for match in re.finditer(r'<a\s[^>]*?href="(https?://[^"]+)"', source):
            url = unescape(match[1])
            if not url.startswith(SKIP):
                line = source.count('\n', 0, match.start(1)) + 1
                links.setdefault(url, f'{name}:{line}')
    return links


def check(url):
    request = urllib.request.Request(url, headers={'User-Agent': AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            if response.url.startswith('https://accounts.google.com'):
                return LOGIN
            return ''
    except urllib.error.HTTPError as error:
        return f'HTTP {error.code}'
    except Exception as error:
        return str(getattr(error, 'reason', error))


def is_broken(problem):
    return problem in ('HTTP 401', 'HTTP 404', 'HTTP 410', LOGIN)


def report(title, items, links):
    if not items:
        return
    print(f'{title}:')
    for url, problem in items:
        print(f'  {links[url]}: {problem}')
        print(f'    {url}')


def main():
    links = collect()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(zip(links, pool.map(check, links)))
    unsure = [item for item in results if item[1] and not is_broken(item[1])]
    broken = [item for item in results if is_broken(item[1])]
    report('Не вдалося перевірити автоматично (відкрийте вручну)', unsure, links)
    report('Не відкриваються', broken, links)
    print(f'Перевірено посилань: {len(links)}, не відкриваються: {len(broken)}')
    sys.exit(1 if broken else 0)


if __name__ == '__main__':
    main()
