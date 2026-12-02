"""Author the two downloadable PDFs from the reviewed public chapter source."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from html import escape
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
STYLE = """
@page { size:letter; margin:.65in .72in .7in; }
* { box-sizing:border-box; }
body { color:#183344; font:11pt/1.43 Georgia,serif; margin:0; }
h1,h2,h3,h4,summary { font-family:Arial,sans-serif; line-height:1.18; }
h1 { font-size:26pt; margin:0 0 .28in; }
h2 { font-size:19pt; margin:.1in 0 .17in; }
h3,h4 { break-after:avoid; }
section.chapter + section.chapter { break-before:page; }
p,li { orphans:2; widows:2; }
a { color:#17596b; text-decoration:none; }
figure { break-inside:avoid; margin:16pt 0; }
figure img { width:100%; height:3.35in; object-fit:contain; display:block; margin:auto; }
figcaption { margin:6pt 0; font-size:9.5pt; line-height:1.35; }
table { border-collapse:collapse; max-width:100%; }
td,th { padding:3pt 5pt; border-bottom:1px solid #ccc; text-align:left; }
.narrative-equation { display:flex; align-items:center; justify-content:space-between; gap:8pt; margin:9pt 0; }
math { font-size:95%; }
summary { font-weight:bold; } details li { font-size:9pt; }
.cover { break-after:page; } .cover li { padding:2pt 0; }
"""
def export(book, browser):
    exam = book['id']
    title = 'Study Narrative - '+book['title']
    pieces = []
    toc = []
    for chapter in book['chapters']:
        slug = chapter['slug']
        content = chapter['html']
        content = re.sub(r'id="([^"]+)"', lambda m: 'id="'+slug+'-'+m[1]+'"',content)
        content = re.sub(r'href="#([^"]+)"', lambda m: 'href="#'+slug+'-'+m[1]+'"',content)
        def crosslink(match):
            other, target, fragment=match.groups()
            if other!=exam:
                return 'href="https://courselab.jacobdanderson.net'+match[0][6:]
            return 'href="#'+target+('-'+fragment if fragment else '')+'"'
        content=re.sub(r'href="/courses/gt/ece6390/study/(exam-[12])/([^/"]+)/(?:#([^"]+))?"',crosslink,content)
        content=re.sub(r'src="/assets/narratives/([^"]+)"',lambda m:'src="'+(ROOT/'src/narrative-figures'/m[1]).as_uri()+'"',content)
        content=content.replace('loading="lazy"','loading="eager"').replace('<details ','<details open ')
        toc.append('<li><a href="#'+slug+'">'+escape(chapter['title'])+'</a></li>')
        pieces.append('<section class="chapter" id="'+slug+'"><h2 id="'+slug+'-'+escape(chapter['label'])+'">'+escape(chapter['title'])+'</h2>'+content+'</section>')
    html=('<!doctype html><html lang="en"><meta charset="utf-8"><title>'+escape(title)+'</title><style>'+STYLE+'</style>'
          '<body><header class="cover"><p>ECE 6390 · Satellite Communications and Navigation Systems</p><h1>'+escape(title)+'</h1>'
          '<p>'+escape(book['description'])+'</p><h2>Contents</h2><ol>'+''.join(toc)+'</ol></header>'+''.join(pieces)+'</body></html>')
    out=ROOT/'src/narrative-downloads'/(exam+'.pdf')
    out.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as scratch:
        folder=Path(scratch)
        source=folder/'narrative.html'
        source.write_text(html)
        # Wait for image decode and font loading before printing, then close the browser.
        runner = """
        const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
        (async () => {
          const browser = await chromium.launch({headless:true,executablePath:process.argv[3] || undefined});
          try {
            const page = await browser.newPage();
            await page.goto(process.argv[1], {waitUntil:'load'});
            await page.evaluate(async () => {
              await document.fonts.ready;
              await Promise.all([...document.images].map(img => img.decode()));
            });
            await page.pdf({path:process.argv[2],preferCSSPageSize:true,tagged:true,outline:true});
          } finally {
            await browser.close();
          }
        })().catch(err => {console.error(err);process.exitCode=1;});
        """
        pdf=folder/'narrative.pdf'
        subprocess.run(['node','-e',runner,source.as_uri(),str(pdf),browser],check=True)
        out.write_bytes(pdf.read_bytes())
    print(out.name,out.stat().st_size)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser',default='')
    args=parser.parse_args()
    books=json.loads((ROOT/'src/study-narratives.json').read_text())
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda book:export(book,args.browser),books))
