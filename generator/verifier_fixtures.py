"""Surgical XLSX controls. Preserve all package members beyond the specified cells."""
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree as ET
from zipfile import ZipFile

MAIN = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
DOCREL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
PKGREL = 'http://schemas.openxmlformats.org/package/2006/relationships'
NS = {'s':MAIN}


def fixture(source, target, edits):
    typed = {}
    with ZipFile(source) as original:
        rels = ET.fromstring(original.read('xl/_rels/workbook.xml.rels'))
        paths = {}
        for rel in rels.findall(f'{{{PKGREL}}}Relationship'):
            path=rel.attrib['Target']
            paths[rel.attrib['Id']]=path.lstrip('/') if path.startswith('/') else str(PurePosixPath('xl')/path)
        sheets=ET.fromstring(original.read('xl/workbook.xml'))
        tabs = {s.attrib['name']:paths[s.attrib[f'{{{DOCREL}}}id']] for s in sheets.findall('s:sheets/s:sheet',NS)}
        for (sheet,cell),value in edits.items():
            typed.setdefault(tabs[sheet],{})[cell]=value
        with ZipFile(target,'w') as archive:
            for member in original.infolist():
                content=original.read(member.filename)
                if member.filename in typed:
                    tree=ET.fromstring(content)
                    for addr,new in typed[member.filename].items():
                        row=tree.find(f".//s:row[@r='{''.join(ch for ch in addr if ch.isdigit())}']",NS)
                        assert row is not None,addr
                        cell=row.find(f"s:c[@r='{addr}']",NS)
                        if cell is None:
                            cell=ET.SubElement(row,f'{{{MAIN}}}c',r=addr)
                        for child in list(cell):
                            if child.tag.split('}')[-1] in ('f','v','is'):
                                cell.remove(child)
                        if isinstance(new,str) and not new.startswith('='):
                            cell.set('t','inlineStr')
                            ET.SubElement(ET.SubElement(cell,f'{{{MAIN}}}is'),f'{{{MAIN}}}t').text=new
                        else:
                            cell.attrib.pop('t',None)
                            ET.SubElement(cell,f'{{{MAIN}}}f' if isinstance(new,str) else f'{{{MAIN}}}v').text=(
                                new[1:] if isinstance(new,str) else str(new))
                    content=ET.tostring(tree,encoding='utf-8',xml_declaration=True)
                archive.writestr(member,content)
    with ZipFile(source) as old,ZipFile(target) as new:
        assert {name for name in old.namelist() if old.read(name)!=new.read(name)}==set(typed)


def make(dest,archive):
    files=dest/'controls'
    files.mkdir(exist_ok=True)
    jobs={}
    plans=[
        ('cash-split',9,'book',1,{}),
        ('cash-combined-citation',9,'reference',1,{('Map','B3'):'L4816 + L4812'}),
        ('cash-unused-part',9,'book',0,{('Model','B34'):'=Inputs!$B$5+23151'}),
        ('cash-cancellation',9,'book',0,{('Inputs','B5'):14266,('Inputs','B6'):23150}),
        ('cash-wrong-year',9,'book',0,{('Map','B6'):'L4817'}),
        ('cash-unrelated-composite',9,'reference',0,{('Map','B3'):'L4812 + L4817'}),
        ('budget-proven-duplicate',6,'reference',1,{('Map','A17'):'wacc',('Map','D17'):'投委会预算.csv:wacc'}),
        ('budget-conflicting-duplicate',6,'reference',0,{('Map','A17'):'wacc',('Map','D17'):'投委会预算.csv:margin'}),
        ('disney-filename-and-title',5,'reference',1,{('Map','C2'):'K24.htm',('Map','D2'):'Consolidated Statements of Income — Revenues'}),
        ('disney-wrong-year',5,'reference',0,{('Map','C2'):'K24.htm',('Map','D2'):'Consolidated Statements of Income — Revenues FY2023'}),
        ('disney-wrong-note',5,'reference',0,{('Map','D6'):'Note 8 — Investments, total'}),
        ('amortization-equivalent-note',7,'reference',1,{('Map','B9'):'L5882-L5884'}),
        ('amortization-different-year',7,'reference',0,{('Map','B9'):'L5884'}),
        ('cash-rounded-value',2,'reference',0,{('Map','B3'):'L3127',('Inputs','B3'):75500}),
    ]
    for label,n,base,expected,edits in plans:
        row=archive[f'Q{n:02}-gpt']
        task=row['task']
        kind='positive' if expected else 'negative'
        key=f'{kind}-{label}'
        source=dest/'DCFEval'/task/'solution/reference.xlsx' if base=='reference' else row['book']
        source=Path(source)
        target=files/f'{key}.xlsx'
        if edits:
            fixture(source,target,edits)
        else:
            target=source
        jobs[key]=(task,target,expected,kind)
    return jobs
