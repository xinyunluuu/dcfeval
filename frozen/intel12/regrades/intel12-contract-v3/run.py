"""Run in the pinned verifier image, with network disabled and separate profiles."""
import hashlib,json,subprocess,sys
from pathlib import Path
from tempfile import TemporaryDirectory
from openpyxl import load_workbook
from rules import *

def process(artifact,mode):
    book=load_workbook(artifact); bind,v,p=locate(book)
    flags={k:'Out' in book and book['Out'][k].data_type=='f' for k in OUT}
    if 'Out' not in book: return {'total':0,'passed':False,'reason':'missing Out','axes':dict.fromkeys(AXES,0)}
    with TemporaryDirectory() as tmp:
        root=Path(tmp); dest=root/'calc'; dest.mkdir(); paths=[]; missing={}
        for name,edits in scenarios(v).items():
            absent=sorted(set(edits)-bind.keys())
            if absent: missing[name]=absent; continue
            b=load_workbook(artifact)
            for k,num in edits.items():
                tab,a=bind[k]; b[tab][a]=num
            path=root/(name+'.xlsx'); b.save(path); paths.append(path)
        subprocess.run(['soffice','-env:UserInstallation='+(root/'profile').as_uri(),'--headless','--convert-to','xlsx:Calc MS Excel 2007 XML','--outdir',str(dest),*map(str,paths)],capture_output=True,check=True,timeout=240)
        actual={}
        for path in paths:
            b=load_workbook(dest/path.name,data_only=True)
            for k,num in scenarios(v)[path.stem].items():
                tab,a=bind[k]; assert close(b[tab][a].value,num,1e-8)
            actual[path.stem]={k:b['Out'][k].value for k in OUT}
    result=evaluate(v,p,actual,flags,mode)
    return dict(**result,missing=missing,bindings=bind,inputs=v,source_evidence=p,observations=actual,formula=flags)
if __name__=='__main__':
    path,mode,target=sys.argv[1:]
    result=process(path,mode)
    Path(target).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
