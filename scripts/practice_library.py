"""Publish original questions separately from their worked solutions."""
from html import escape, unescape
import json
from pathlib import Path
import re
import shutil
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

COURSE = '/courses/gt/ece6390/'
ARCHIVE = '/downloads/ece6390-study-sources.zip'


def archive_item(archive, name, data):
    # Stable timestamps keep the deployment delta reproducible.
    entry = ZipInfo(name, (2026, 1, 1, 0, 0, 0))
    entry.compress_type = ZIP_DEFLATED
    entry.external_attr = 0o100644 << 16
    archive.writestr(entry, data)


def offline_page(title, body):
    return ('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>' + escape(title) + '</title><style>body{max-width:52rem;margin:2rem auto;'
            'padding:0 1rem;font:1.1rem/1.6 system-ui}img,math{max-width:100%}img{height:auto}'
            'table{border-collapse:collapse}td,th{padding:.3rem}math[display=block],table{overflow-x:auto}'
            '</style><main><h1>' + escape(title) + '</h1>' + body + '</main></html>')


def write_source_bundle(root, library, entries, books):
    target = root/'dist'/ARCHIVE.lstrip('/')
    target.parent.mkdir(exist_ok=True)
    index, references = [], set()
    with ZipFile(target, 'w') as archive:
        for book in books:
            exam = book['id']
            index.append('<h2>'+escape(book['title'])+'</h2><ol>')
            for chapter in book['chapters']:
                name = exam+'/'+chapter['slug']+'.html'
                content = chapter['html']
                content = re.sub(r'src="/assets/narratives/[^/]+/([^"]+)"',
                                 r'src="figures/\1"', content)
                content = re.sub(r'href="/courses/gt/ece6390/study/(exam-[12])/([^/"]+)/([^"]*)"',
                                 r'href="../\1/\2.html\3"', content)
                content = re.sub(r'href="(/[^"]*)"', r'href="https://courselab.jacobdanderson.net\1"', content)
                references.update(unescape(url) for url in re.findall(r'href="(https?://[^"]+)"',chapter['html']))
                archive_item(archive, name, offline_page(chapter['title'],
                             '<span id="'+escape(chapter['label'])+'"></span>'+content))
                index.append('<li><a href="'+name+'">'+escape(chapter['title'])+'</a></li>')
            index.append('</ol>')
            for figure in sorted((root/'src/narrative-figures'/exam).glob('*.png')):
                archive_item(archive, exam+'/figures/'+figure.name, figure.read_bytes())
        index.append('<h2>Practice exams and drills</h2><ul>')
        for item in entries:
            prefix = 'practice/'+item['slug']+'/'
            index.append('<li>'+escape(item['title'])+' · ')
            links = []
            for kind in ('questions', 'solutions'):
                source = library/item['slug']/(kind+'.html')
                if source.exists():
                    name = prefix+kind+'.html'
                    archive_item(archive, name, offline_page(item['title']+' · '+kind,source.read_text()))
                    links.append('<a href="'+name+'">'+kind.capitalize()+'</a>')
            index.append(' · '.join(links)+'</li>')
            for figure in sorted((library/item['slug']/'figures').glob('*.png')):
                archive_item(archive, prefix+'figures/'+figure.name, figure.read_bytes())
        index.append('</ul><p><a href="public-references.txt">Public lecture and reference links</a></p>')
        archive_item(archive,'index.html',offline_page('ECE 6390 study materials',''.join(index)))
        archive_item(archive,'public-references.txt','\n'.join(sorted(references))+'\n')


def build_practice_library(root, csp, courses, page, relative, books):
    library = root/'src/practice-library'
    entries = json.loads((library/'index.json').read_text())
    dest = root/'dist'
    write_source_bundle(root, library, entries, books)
    overviews, search = {}, []
    for book in books:
        exam = book['id']
        base = COURSE+'study/'+exam+'/'
        rows = []
        for item in (x for x in entries if x['exam'] == exam):
            folder = library/item['slug']
            route = base+'practice/'+item['slug']+'/'
            refs = [('questions',route)]
            if item['solutions']:
                refs.append(('solutions',route+'solutions/'))
            for kind, target in refs:
                file = target.lstrip('/')+'index.html'
                html = (folder/(kind+'.html')).read_text()
                # Both pages share one figure directory beneath the question page.
                html = html.replace('src="figures/', 'src="'+('../' if kind=='solutions' else '')+'figures/')
                title = item['title']+(' · worked solutions' if kind=='solutions' else '')
                basename = book['title']
                links = [('Course overview',COURSE),(basename,base)]
                if kind=='solutions':
                    links.append(('Questions',route))
                crumb=' / '.join('<a href="'+relative(file,url)+'">'+escape(label)+'</a>' for label,url in links)
                body=('<main id="main" class="study-page practice-document"><p class="topic-breadcrumb">'
                      +crumb+'</p><h1>'+escape(title)+'</h1>')
                if len(refs)==2:
                    other = refs[1] if kind=='questions' else refs[0]
                    body+='<p><a href="'+relative(file,other[1])+'">'+('Worked solutions' if kind=='questions' else 'Return to questions')+'</a></p>'
                body+=html+'</main>'
                extra='<link rel="stylesheet" href="'+relative(file,'/assets/narratives.css')+'">'
                out=dest/file
                out.parent.mkdir(parents=True,exist_ok=True)
                out.write_text(page(file,title,body,csp,courses,'gt/ece6390',extra=extra))
                search.append({'title':basename+' · '+title,'course':'gt/ece6390','code':'ECE 6390',
                               'group':'Worked solutions' if kind=='solutions' else 'Practice exams','route':target,'text':item['description']})
            if (folder/'figures').exists():
                shutil.copytree(folder/'figures',dest/route.lstrip('/')/'figures',dirs_exist_ok=True)
            links='<a href="practice/'+item['slug']+'/">Questions</a>'
            if item['solutions']:
                links+=' · <a href="practice/'+item['slug']+'/solutions/">Worked solutions</a>'
            rows.append('<li><strong>'+escape(item['title'])+'</strong><p>'+escape(item['description'])+'</p>'+links+'</li>')
        overviews[exam]=('<section id="practice-library"><h2>Practice exams and drills</h2><ul class="practice-packets">'
                         +''.join(rows)+'</ul></section>')
    return overviews, search
