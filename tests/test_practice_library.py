"""Check the question-first study route and the navigable offline source pack."""
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT/'dist'
STUDY = DIST/'courses/gt/ece6390/study'


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            self.ids.add(attrs['id'])
        if tag == 'a' and attrs.get('href'):
            self.targets.append(attrs['href'])
        if tag == 'img':
            self.targets.append(attrs['src'])
            assert attrs.get('alt')


class PracticeLibrary(unittest.TestCase):
    def test_each_packet_has_separate_linked_questions_and_answers(self):
        packets = json.loads((ROOT/'src/practice-library/index.json').read_text())
        for item in packets:
            folder = STUDY/item['exam']/'practice'/item['slug']
            overview=(STUDY/item['exam']/'index.html').read_text()
            self.assertIn('href="practice/'+item['slug']+'/"',overview)
            self.assertTrue(item['solutions'])
            for direction, page in [('solutions/','index.html'),('../','solutions/index.html')]:
                body = (folder/page).read_text()
                self.assertIn('href="'+direction+'"',body)
                self.assertNotIn('class="math display"',body)
                self.assertNotIn('class="math inline"',body)
        for kind in ('questions','solutions'):
            content = (ROOT/'src/practice-library/orbit-and-rf'/(kind+'.html')).read_text()
            for prefix in ['M1-','M2-']:
                for i in range(1,7):
                    self.assertIn(prefix+str(i),content)
        for name in 'abc':
            content=(STUDY/'exam-2/practice'/('mock-'+name)/'index.html').read_text()
            self.assertIn('Cheat Sheet',content)
            self.assertNotIn('Pledge Signature',content)
            self.assertNotIn('GTID',content)

    def test_offline_source_links_and_figures(self):
        with ZipFile(DIST/'downloads/ece6390-study-sources.zip') as archive:
            pages={}
            names=set(archive.namelist())
            for name in names:
                if name.endswith('.html'):
                    links=Links()
                    links.feed(archive.read(name).decode())
                    pages[name]=links
            for name, links in pages.items():
                for target in links.targets:
                    dest=urlsplit(urljoin('https://offline.invalid/'+name,target))
                    if dest.netloc!='offline.invalid':
                        continue
                    file=unquote(dest.path).lstrip('/')
                    self.assertIn(file,names,(name,target))
                    if dest.fragment:
                        self.assertIn(unquote(dest.fragment),pages[file].ids,(name,target))
