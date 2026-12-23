"""Update only the policy setup/results, retaining the paper's formatting and Zotero fields.

Run with the bundled documents Python (python-docx and pypdfium2). Microsoft Word
renders the review copy; the original is replaced only after checks pass.
"""
import argparse
import base64
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches

ABM=Path(__file__).resolve().parents[1]


def replace_text(paragraph,text):
    if paragraph._p.xpath('.//w:instrText | .//w:fldChar | .//w:hyperlink'):
        raise ValueError('Refusing to flatten a structured paragraph')
    nodes=paragraph._p.xpath('.//w:t')
    if not nodes:
        paragraph.add_run(text)
    else:
        nodes[0].text=text
        nodes[0].set(qn('xml:space'),'preserve')
        for node in nodes[1:]:
            node.text=''


def render(document,folder):
    """Use a separate hidden Word instance; never close a user's open document."""
    pdf=folder/'paper.pdf'; report=folder/'word-statistics.json'
    quote=lambda p: "'"+str(p.resolve()).replace("'","''")+"'"
    command=f"""
    $word=$null; $doc=$null
    try {{
      $word=New-Object -ComObject Word.Application
      $word.Visible=$false; $word.DisplayAlerts=0
      $doc=$word.Documents.Open({quote(document)},$false,$true)
      $words=$doc.ComputeStatistics(0,$true); $pages=$doc.ComputeStatistics(2)
      $doc.ExportAsFixedFormat({quote(pdf)},17)
      @{{words=$words;pages=$pages;renderer='Microsoft Word'}} | ConvertTo-Json | Set-Content -LiteralPath {quote(report)} -Encoding UTF8
    }} finally {{ if($doc){{$doc.Close(0)}}; if($word){{$word.Quit()}} }}
    """
    encoded=base64.b64encode(command.encode('utf-16le')).decode()
    subprocess.run(['C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe','-NoProfile','-NonInteractive',
                    '-EncodedCommand',encoded],check=True,timeout=150,capture_output=True)
    import pypdfium2 as pdfium
    pdf_doc=pdfium.PdfDocument(pdf)
    for i,page in enumerate(pdf_doc):
        image=page.render(scale=1.5).to_pil()
        image.save(folder/f'page-{i+1}.png')
        page.close()
    pdf_doc.close()
    return json.loads(report.read_text(encoding='utf-8-sig'))


def update(args):
    folder=args.review_dir
    folder.mkdir(parents=True,exist_ok=True)
    original=args.document.read_bytes(); digest=hashlib.sha256(original).hexdigest()
    backup=folder/'before.docx'
    if not backup.exists():
        backup.write_bytes(original)
    doc=Document(args.document)
    paragraphs=doc.paragraphs
    setup=next(i for i,p in enumerate(paragraphs) if p.text=='Policy experiment setup')
    result=next(i for i,p in enumerate(paragraphs) if p.text=='Results of the policy evaluation')
    refs=next(p for p in paragraphs if p.text=='References')
    before_fields=[e.text for e in doc.element.xpath('.//w:instrText')]
    setup_text=[
        'The design comprises 2,587,200 runs across 920 synthetic networks, with 20 graphs at each size from 2–24 kiosks under each generator. Each eligible combination uses 20 matched seeds and 1,000 steps. Matched runs retain locations, demand, assignments and ordinary starting balances; generators are analyzed separately.',
        'External-only rebalancing with 50% outside-access probability is the primary reference. Sharing with external fallback provides the reference for incremental intervention effects. Universal-access benchmarks retain existing delays, opening hours and exchange limits; comparisons against 50%-access interventions also change access.',
        'Table 1 lists separately tested policy blocks. Peer-enabled cases use both routing rules. Refill triggers, targets and reserves vary jointly. Subsidies cover peer commissions and add cash. Credit is repayable; aggregator guarantees assume sufficient continuing funding. Shop-open support preserves settlement delays and reservations.',
        'Service is requested transaction value served. Seeds are averaged within graphs, then graphs weighted equally. Harm means a graph-average loss exceeding 0.1 percentage points. Paired t tests use 20 seed blocks with Holm adjustment within each displayed comparison family; inference is conditional on the fixed synthetic library.',
        'The 715,200 peer-disabled intervention runs use Peer first once, as the common comparison for both peer-enabled routing rules. Existing external-only controls are reused. Direct sharing differences and differences in intervention gains use matched graph/seed pairs. Cash hubs remain peer-enabled; subsidies are inactive without peers.'
    ]
    if args.pending:
        setup_text[0]=setup_text[0].replace('The design comprises','The design, including 715,200 peer-disabled runs now underway, comprises')
    body=paragraphs[setup+1:result]
    plain=[p for p in body if p.text and not p._p.xpath('.//w:instrText | .//w:fldChar') and p.style.name!='Caption']
    if len(plain)!=5:
        raise ValueError('Policy setup structure changed; review the latest document before updating')
    for p,text in zip(plain,setup_text):
        replace_text(p,text)
    for table in doc.tables:
        if table.cell(0,0).text=='Policy and settings':
            for row in table.rows:
                for cell in row.cells:
                    for p in cell.paragraphs:
                        if 'On; off planned' in p.text:
                            replace_text(p,p.text.replace('On; off planned','On; off'))
    if not args.pending:
        meta=json.loads((args.data/'metadata.json').read_text(encoding='utf-8'))
        if meta['runs']!=2587200 or meta.get('peer_disabled_runs')!=715200:
            raise ValueError('Complete validated peer-disabled results are required')
        data=json.loads((args.data/'summaries.json').read_text(encoding='utf-8'))
        records=[dict(zip(data['fields'],r)) for r in data['rows']]
        index={(r['family'],r['scenario'],r['rule']):r for r in records if r['n']==0}
        service=lambda name,rule='peer':index['pooled',name,rule]['service']
        fmt=lambda x:f'{x:.2f}'
        texts=[
            f"Across pooled-generator markets, external-only rebalancing served {fmt(service('external'))}% of requested value. Sharing with external fallback served {fmt(service('baseline'))}% under peer-first routing and {fmt(service('baseline','timed'))}% under time-aware routing. Table 2 compares selected policies on the same network library.",
            f"Full shop-open support added {fmt(service('support-100')-service('baseline'))} percentage points relative to unsupported peer-first sharing, versus {fmt(service('off-support-100')-service('external'))} points without peers. Spread capital added {fmt(service('spread')-service('baseline'))} and {fmt(service('off-spread')-service('external'))} points, respectively. Under time-aware sharing, service with a 1,000-unit credit line was {fmt(service('credit-1000','timed'))}%, compared with {fmt(service('credit-250','timed'))}% at 250 units. These are conditional simulation comparisons. Guarantees, grants, staffing and credit require different resources; service gains do not establish cost-effectiveness or forecast real-market magnitudes."
        ]
        heading=paragraphs[result]._p
        item=heading.getnext()
        while item is not None and item is not refs._p:
            following=item.getnext(); item.getparent().remove(item); item=following
        from docx.text.paragraph import Paragraph
        for text in texts:
            element=deepcopy(plain[0]._p)
            p=Paragraph(element,refs._parent); replace_text(p,text)
            refs._p.addprevious(element)
        element=deepcopy(plain[0]._p)
        p=Paragraph(element,refs._parent);replace_text(p,'Table 2. Requested transaction value served, pooled generator (%)')
        p.paragraph_format.keep_with_next=True;refs._p.addprevious(element)
        table=doc.add_table(rows=1,cols=4);table.style='Table Grid';table.autofit=False
        for cell,text in zip(table.rows[0].cells,['Policy','Peer first','Time aware','Peers disabled']):cell.text=text
        table.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
        policies=[('No added support','baseline','external'),('Spread capital','spread','off-spread'),
            ('Shop-open support, 100%','support-100','off-support-100'),('Credit, 250','credit-250','off-credit-250'),
            ('Credit, 1,000','credit-1000','off-credit-1000'),('Commission subsidy, 100%','subsidy-100','external'),
            ('Aggregator, one client','aggregator-1','off-aggregator-1'),('Outside access, 100%','access100-sharing','access100-external')]
        for label,on,off in policies:
            cells=table.add_row().cells
            for cell,text in zip(cells,[label,fmt(service(on)),fmt(service(on,'timed')),fmt(service(off))]):cell.text=text
        for row in table.rows:
            for cell,width in zip(row.cells,[2.6,1.3,1.3,1.3]):cell.width=Inches(width)
        refs._p.addprevious(table._tbl)
    if [e.text for e in doc.element.xpath('.//w:instrText')]!=before_fields:
        raise ValueError('Existing citation or caption fields changed')
    draft=folder/'paper.docx';doc.save(draft)
    statistics=render(draft,folder)
    if statistics['words']>=2000:
        raise ValueError(f"Paper has {statistics['words']} words; original retained for review")
    # Do not overwrite a collaborator's intervening save or force a locked file.
    for attempt in range(12):
        try:
            if hashlib.sha256(args.document.read_bytes()).hexdigest()!=digest:
                raise ValueError('Paper changed during preparation; original retained')
            temporary=args.document.with_suffix('.updated.docx')
            shutil.copy2(draft,temporary);temporary.replace(args.document)
            break
        except PermissionError:
            if attempt==11:raise
            time.sleep(2)
    report={'state':'complete','document':str(args.document),'sha256':hashlib.sha256(args.document.read_bytes()).hexdigest(),
            'pending':args.pending,'review_dir':str(folder),**statistics}
    (folder/'update.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,default=ABM/'docs/results/interventions/data')
    parser.add_argument('--document',type=Path,default=ABM.parent/'output/simulation-paper-sections.docx')
    parser.add_argument('--review-dir',type=Path,required=True)
    parser.add_argument('--pending',action='store_true')
    try:
        update(parser.parse_args())
    except PermissionError as error:
        print(f'Document is locked; existing file retained: {error}',file=sys.stderr)
        sys.exit(75)
