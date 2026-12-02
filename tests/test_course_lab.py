"""Publication-boundary regressions for the standalone course lab."""
import hashlib
from html.parser import HTMLParser
from pathlib import Path
import re
import unittest
from zipfile import ZipFile
from urllib.parse import unquote, urljoin, urlsplit


ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / 'dist'
COURSE = DIST / 'courses/gt/ece6390'
ORIGIN = 'https://example.test'


class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, pairs):
        self.tags.append((tag, dict(pairs)))

    handle_startendtag = handle_starttag


def document(relative):
    parsed = Document()
    parsed.feed((COURSE / ('orbit/index.html' if relative == 'index.html' else relative)).read_text())
    return parsed


class CourseLabTests(unittest.TestCase):
    def test_imported_learning_source_is_preserved(self):
        """CSP/site adaptations must not overwrite the supplied original."""
        source = ROOT / 'src/course-lab.html'
        self.assertEqual(
            hashlib.sha256(source.read_bytes()).hexdigest(),
            'cbbd184f816b1ad9a84e51b536e5b515eb0ccab23c0db1a55b4230c75318c1a8',
        )

    def test_course_lab_runs_under_the_existing_strict_csp(self):
        page = document('lab/index.html')
        policies = [attrs['content'] for tag, attrs in page.tags
                    if tag == 'meta' and attrs.get('http-equiv', '').lower()
                    == 'content-security-policy']
        self.assertEqual(len(policies), 1)
        for required in ["default-src 'none'", "script-src 'self'",
                         "style-src 'self'", "connect-src 'self' https://analytics.jacobdanderson.net/api/send"]:
            self.assertIn(required, policies[0])
        self.assertNotIn('unsafe-inline', policies[0])
        self.assertNotIn('unsafe-eval', policies[0])
        scripts = [attrs for tag, attrs in page.tags if tag == 'script']
        stylesheets = [attrs for tag, attrs in page.tags
                       if tag == 'link' and attrs.get('rel') == 'stylesheet']
        self.assertTrue(scripts)
        self.assertTrue(stylesheets)
        for tag, attrs in page.tags:
            self.assertNotEqual(tag, 'style')
            self.assertNotIn('style', attrs)
            self.assertFalse(any(key.lower().startswith('on') for key in attrs))
        self.assertTrue(all(script.get('src') for script in scripts))
        self.assertTrue(any(urlsplit(x['src']).path.endswith('/course-lab.js')
                            for x in scripts))
        self.assertTrue(any(urlsplit(x['href']).path.endswith('/course-lab.css')
                            for x in stylesheets))

    def test_lab_relative_assets_and_native_navigation_resolve(self):
        """The nested route must work without a root rewrite or external origin."""
        page = document('lab/index.html')
        location = ORIGIN + '/courses/gt/ece6390/lab/'
        for tag, attrs in page.tags:
            for key in ('src', 'href'):
                link = attrs.get(key)
                if not link or link.startswith('#') or attrs.get('rel') == 'canonical':
                    continue
                target = urlsplit(urljoin(location, link))
                self.assertEqual(target.netloc, 'example.test', link)
                artifact = DIST / unquote(target.path.lstrip('/'))
                if artifact.is_dir():
                    artifact /= 'index.html'
                self.assertTrue(artifact.is_file(), link)
                self.assertTrue(artifact.resolve().is_relative_to(DIST.resolve()))
        for relative, route in [('index.html', '/courses/gt/ece6390/orbit/'), ('solar/index.html', '/courses/gt/ece6390/solar/'),
                                ('admin/index.html', '/courses/gt/ece6390/admin/')]:
            links = [urlsplit(urljoin(ORIGIN + route, attrs['href'])).path
                     for tag, attrs in document(relative).tags
                     if tag == 'a' and attrs.get('href')]
            self.assertIn('/topics/', links, f'{route} must expose the unified topic index')
        lab_links = [urlsplit(urljoin(location, attrs['href'])).path
                     for tag, attrs in page.tags if tag == 'a' and attrs.get('href')]
        self.assertIn('/courses/', lab_links)
        self.assertIn('/topics/', lab_links)
        self.assertIn('/courses/gt/ece6390/', lab_links)
        self.assertNotIn('/courses/gt/ece6390/admin/', lab_links)

    def test_generated_graphics_do_not_reintroduce_inline_styles(self):
        """A template-string style attribute would be rejected only at runtime."""
        script = (DIST / 'assets/course-lab.js').read_text()
        self.assertNotRegex(script, r'\bstyle\s*=\s*[\"\']')
        self.assertNotRegex(script, r'<(?:script|style)\b')
        self.assertNotRegex(script, r'\b(?:fetch|XMLHttpRequest|WebSocket)\s*\(')
        self.assertIn('window.CourseLab', script)

    def test_deployable_tree_contains_no_private_paths_or_course_documents(self):
        for artifact in DIST.rglob('*'):
            if not artifact.is_file():
                continue
            with self.subTest(artifact=str(artifact.relative_to(DIST))):
                self.assertNotIn(artifact.suffix.lower(),
                                 {'.plist', '.py', '.docx', '.note', '.mp3', '.m4a'})
                payload = artifact.read_bytes()
                if artifact.suffix == '.pdf':
                    self.assertIn(artifact.relative_to(DIST).as_posix(), {
                        'downloads/study-narrative-exam-1.pdf', 'downloads/study-narrative-exam-2.pdf'})
                    self.assertTrue(payload.startswith(b'%PDF-'))
                    self.assertNotRegex(payload, rb'file://|/Users/|/Volumes/')
                elif artifact.suffix == '.zip':
                    self.assertEqual(artifact, DIST / 'downloads/ece6390-study-sources.zip')
                    with ZipFile(artifact) as bundle:
                        self.assertIsNone(bundle.testzip())
                        self.assertEqual(len(bundle.namelist()), len(set(bundle.namelist())))
                        self.assertIn('public-references.txt', bundle.namelist())
                        for name in bundle.namelist():
                            path = Path(name)
                            self.assertFalse(path.is_absolute() or '..' in path.parts)
                            self.assertIn(path.suffix, {'.html', '.png', '.txt'})
                            self.check_public_payload(path, bundle.read(name))
                else:
                    self.check_public_payload(artifact, payload)

    def check_public_payload(self, path, payload):
        if path.suffix == '.png':
            self.assertTrue(payload.startswith(b'\x89PNG\r\n\x1a\n'))
            text = payload.decode('latin1')
        else:
            text = payload.decode('utf-8')
        self.assertNotIn('/Users/', text)
        self.assertNotIn('/Volumes/', text)
        self.assertNotRegex(text, r'file://|libgen\.(?:li|rs)|solutions-manual')


if __name__ == '__main__':
    unittest.main()
