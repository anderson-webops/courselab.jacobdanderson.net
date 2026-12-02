"""Independent static acceptance checks for the deployable tree."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[1]


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.assets = []
        self.ids = []
        self.h1 = 0
        self.csp = None
        self.canonical = []

    def handle_starttag(self, tag, pairs):
        attrs = dict(pairs)
        assert 'style' not in attrs, 'Inline style would violate production CSP'
        assert not any(name.lower().startswith('on') for name in attrs), 'Inline event handler'
        if tag == 'script':
            assert attrs.get('src'), 'Inline script would violate production CSP'
        if tag == 'meta' and attrs.get('http-equiv', '').lower() == 'content-security-policy':
            self.csp = attrs.get('content', '')
        if tag == 'h1':
            self.h1 += 1
        if tag == 'link' and attrs.get('rel') == 'canonical':
            self.canonical.append(attrs.get('href'))
        if attrs.get('id'):
            self.ids.append(attrs['id'])
        for key in ('src', 'href', 'poster'):
            if attrs.get(key):
                self.assets.append((tag, key, attrs[key], attrs.get('rel')))

    handle_startendtag = handle_starttag


def check():
    dist = ROOT / 'dist'
    course = 'courses/gt/ece6390/'
    required = ['index.html', course+'solar/index.html', course+'admin/index.html', course+'lab/index.html', 'assets/course-lab.js', 'assets/course-lab.css', 'assets/site.js', 'assets/site.css', 'assets/orbit.js', 'assets/sun-view.js', 'assets/orbit.css', 'assets/solar.js', 'assets/solar.css', 'assets/orbit-runtime.css', 'assets/favicon.svg', '_headers', 'source-info.json', 'sitemap.xml', 'robots.txt', 'search/index.html', 'progress/index.html', course+'project/index.html', 'assets/georgia-system-model.js', 'assets/georgia-system.js', 'assets/georgia-optimal.js', 'assets/georgia-help.js', 'assets/project-help.js', 'assets/project-help.css', 'assets/status-slots.js', 'assets/status-slots.css']
    for name in required:
        assert (dist / name).is_file(), f'Missing required artifact: {name}'
    allowed_links = {link['url'] for links in json.loads((ROOT / 'src/related-tools.json').read_text()).values() for link in links}
    allowed_links.update(json.loads((ROOT / 'src/provenance.json').read_text()).get('reference_links', []))
    # Study-video segments are provisioned on the host under /media/ (see the segment archive), not inside dist/.
    media = {seg[key].lstrip('/') for book in json.loads((ROOT / 'src/video-segments.json').read_text())['books'].values()
             for segments in book.values() for seg in segments for key in ('video', 'captions')}
    for file in dist.rglob('*.html'):
        text = file.read_text()
        page = Page()
        page.feed(text)
        assert len(page.ids) == len(set(page.ids)), f'Duplicate IDs in {file.name}'
        assert page.csp and "script-src 'self'" in page.csp and "style-src 'self'" in page.csp
        assert 'unsafe-inline' not in page.csp and 'unsafe-eval' not in page.csp
        assert all(f'data-site-view="{name}"' in text for name in ('courses','topics','simulations','search'))
        name=file.relative_to(dist).as_posix()
        canonical='/'+course+'lab/' if name=='simulations/index.html' else '/'+name.removesuffix('index.html')
        assert page.canonical == ['https://courselab.jacobdanderson.net'+canonical]
        walkthrough = ['rk-heading', 'ol-rk-svg', 'ol-stages', 'flow-heading', 'ol-code-detail']
        if file == dist / course / 'admin/index.html':
            assert all(name in page.ids for name in walkthrough), 'Admin walkthrough is incomplete'
        else:
            assert not any(name in page.ids for name in walkthrough), 'Walkthrough leaked onto a public page'
        for tag, key, url, rel in page.assets:
            parsed = urlsplit(url)
            if url.startswith('#'):
                assert url[1:] in page.ids, f'Broken anchor {url}'
                continue
            if parsed.scheme or parsed.netloc:
                if tag == 'link' and rel == 'canonical':
                    assert url == page.canonical[0]
                    continue
                assert tag == 'a' and key == 'href' and url in allowed_links, f'External dependency or unexpected URL: {url}'
                continue
            target = (file.parent / unquote(parsed.path)).resolve()
            assert target.is_relative_to(dist), f'Path escapes dist: {url}'
            if tag in ('video', 'track'):
                path = target.relative_to(dist).as_posix()
                if key == 'poster':  # host-provided thumbnail beside each listed segment
                    assert path.endswith('.jpg') and path[:-4] + '.mp4' in media, f'Poster without a listed segment {url}'
                else:
                    assert path in media, f'Unlisted media {url}'
                continue
            if target.is_dir():
                target /= 'index.html'
            assert target.is_file(), f'Missing linked file {url}'
            if file != dist / course / 'admin/index.html':
                assert target != dist / course / 'admin/index.html', 'Admin must not be linked from public navigation'
    for file in dist.rglob('*'):
        if not file.is_file():
            continue
        def check_payload(name, payload):
            if name.endswith('.png'):
                assert payload.startswith(b'\x89PNG\r\n\x1a\n'), f'Invalid PNG: {name}'
                text = payload.decode('latin1')
            else:
                text = payload.decode('utf-8')
            assert '/Users/' not in text and '/Volumes/' not in text, f'Local path leaked in {name}'
            assert not re.search(r'\b(?:AKIA[A-Z0-9]{16}|gh[pousr]_[A-Za-z0-9]{20,})\b', text), 'Unexpected credential-shaped value'
        if file.suffix == '.zip':
            assert file.relative_to(dist).as_posix() == 'downloads/ece6390-study-sources.zip'
            with ZipFile(file) as bundle:
                for name in bundle.namelist():
                    check_payload(name, bundle.read(name))
        elif file.suffix == '.pdf':
            assert file.parent == dist/'downloads'
            source={'study-narrative-exam-1.pdf':'exam-1.pdf','study-narrative-exam-2.pdf':'exam-2.pdf'}[file.name]
            data=file.read_bytes()
            assert data.startswith(b'%PDF-') and data == (ROOT/'src/narrative-downloads'/source).read_bytes()
            assert not any(marker in data for marker in (b'/Users/', b'/Volumes/', b'file://'))
        else:
            check_payload(file.name, file.read_bytes())
    info = json.loads((dist / 'source-info.json').read_text())
    for name, digest in info['source_sha256'].items():
        assert digest == hashlib.sha256((ROOT / 'src' / name).read_bytes()).hexdigest(), f'Source hash mismatch: {name}'
    assert all("media-src 'self'" in p.read_text() for p in dist.rglob('*.html') if '<video' in p.read_text())
    headers = (dist / '_headers').read_text()
    assert "frame-ancestors 'none'" in headers
    assert 'immutable' not in headers, 'Unhashed assets must not use immutable caching'
    print('Static acceptance passed: pages, navigation, assets, source hashes, CSP and privacy checks.')


if __name__ == '__main__':
    check()
