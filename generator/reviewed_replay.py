"""Offline review, including positive/negative controls and archived, prompt-labelled workbooks."""
import copy
import json
import shutil
import subprocess
import tempfile
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from run_suite import ROOT,ENV,j,save,sha,now
from reviewed_release import OUT,D
from reviewed_grader import oracle,value

def cloud_controls():
    task=next(D.glob('q04-*'))
    data=j(task/'tests/truth.json')
    out=OUT/'controls';out.mkdir(exist_ok=True)
    dep=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies'
    plan={'quarter':(0,'MSQ4:L108',1),'blend':(.5,'MS24:L2850 MSQ4:L108',1),
          'azure':(0,'MSQ4:L110',0),'no_cap':(1,'MS24:L2850',0)}
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        (root/'node_modules').symlink_to(dep/'node/node_modules',target_is_directory=True)
        shutil.copy2(ROOT/'generator/workbook.mjs',root/'book.mjs')
        dirs=[]
        for name,(weight,cite,_) in plan.items():
            work=root/name;(work/'tests').mkdir(parents=True);(work/'solution').mkdir()
            d=copy.deepcopy(data);d['ic']['weight']=weight;d['support_refs'][str(weight)]=[cite]
            if name=='azure':
                d['facts']['quarter'].update(num=29,line=110)
            if name=='no_cap':
                for node in d['nodes']:
                    if node[0]=='cloudrev1':node[1]=node[1].replace('MIN(headroom/cloud,','MIN(1,')
            save(work/'tests/truth.json',d);dirs.append(work)
        subprocess.run([dep/'node/bin/node',root/'book.mjs',*dirs],cwd=root,check=True,stdout=subprocess.DEVNULL)
        for work in dirs:shutil.copy2(work/'solution/reference.xlsx',out/(work.name+'.xlsx'))
    return [(f'q04-{k}',task,out/(k+'.xlsx'),v[2]) for k,v in plan.items()]

def main():
    jobs=cloud_controls()
    for tag,r in j(ROOT/'controls/results.json').items():
        if tag.startswith('q04'):continue
        task=next(D.glob(tag[:3]+'-*'))
        jobs.append((tag,task,ROOT/'controls'/f'{tag}.xlsx',r['expected']))
    disney=ROOT.parent/'disney05-pilot'
    if not disney.exists():disney=ROOT/'frozen/disney05'
    for name in ('low','high','over'):
        jobs.append(('q05-'+name,next(D.glob('q05-*')),disney/'reports'/(name+'.xlsx'),int(name!='over')))
    for row in j(ROOT/'comparison.json'):
        if row['n'] in (4,12):continue
        p=ROOT/row['trial']/'artifacts/app/output.xlsx'
        jobs.append(('archive-'+row['model']+'-'+row['task'],D/row['task'],p,None))
    fields=j(OUT/'oracle-preflight.json')['field_by_field'].copy()
    fields.update(models=[],token_limits=0,temperature=None,instance_set=[k for k,*_ in jobs],
                  system_prompt=None,user_prompt=None,tool_exposure='fixed offline verifier; read-only archived or control workbook',
                  workflow_and_memory='fresh isolated recalc container per workbook',logging='per-check receipts and digest',
                  resume_behavior='one pass per artifact per version')
    specs={}
    for name,task,p,expected in jobs:
        tag=tomllib.loads((task/'task.toml').read_text())['verifier']['environment']['docker_image']
        image=subprocess.check_output(['docker','image','inspect',tag,'--format','{{.Id}}'],env=ENV,text=True).strip()
        assert image==j(OUT/'manifest.json')['images'][tag]
        specs[name]=dict(image=image,workbook=sha(p),expected=expected)
    path=OUT/'offline'
    save(path/'preflight.json',dict(utc=now(),field_by_field=fields,comparisons=specs,
         question='Same archived artifact under revised verifier; new Q04 controls vary only declared workbook response or cited source. No Q04 historical scoring.',model_api_calls=0))
    def run(job):
        name,task,p,expected=job;dst=path/name;dst.mkdir(parents=True,exist_ok=True)
        subprocess.run(['docker','run','--rm','--pull','never','--network','none','--entrypoint','/bin/bash',
                        '-v',str(p)+':/app/output.xlsx:ro','-v',str(dst)+':/logs/verifier',
                        specs[name]['image'],'/tests/test.sh'],env=ENV,check=True)
        d=j(dst/'scorecard.json')
        return name,dict(score=d['total'],reward=d['reward'],axes=d['axes'],expected=expected,missing=d.get('missing',{}))
    with ThreadPoolExecutor(max_workers=2) as pool:results=dict(pool.map(run,jobs))
    save(path/'results.json',results)
    assert all(r['expected'] is None or r['expected']==r['reward'] for r in results.values())
    print('verified',len(results),'workbooks')
if __name__=='__main__':main()
