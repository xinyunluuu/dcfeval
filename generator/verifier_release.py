"""Version the verifier independently of the frozen task and model trials."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import tomllib

from run_suite import ENV, OLD, ROOT, cli, hashes, j, now, save, sha
from verifier_evidence import apply_evidence

HERE = Path(__file__).resolve().parent
BASE = ROOT/'release-v3'
DEST = ROOT/'release-v3.1'
ARCHIVED = ROOT/'冻结实测/主集逐卷复核'
INTEL = OLD/'regrades/intel12-contract-v3'
AMBIGUITIES = {
    'q09-int25': {
        'code':'Q09_FIRST_YEAR_VOLUME',
        'published_prompt':'第一年价格更新，以后按 exvol 增量',
        'frozen_gold':'外部销量从第一年起按 exvol 增长',
        'alternate':'外部销量从第二年起按 exvol 增长',
        'handling':'原金标评分与第二年起量增的审议回执单列。不得由 API 请求改变口径。',
        'record':'冻结实测/主集逐卷复核/定向复算/Q09-ds/result.json',
    },
    'q10-int25': {
        'code':'Q10_HISTORICAL_GRANT_AND_MAINTENANCE_SCOPE',
        'published_prompt':'上年 CHIPS 资本相关激励；项目维护投入等于当年项目折旧',
        'frozen_gold':'FY2025 CHIPS 资本相关激励；只在正常化年计维护投入',
        'handling':'按 v3 金标重放，并标记年度和维护投入时点待审议。新版题面另行验证。',
    },
}

OPERATING_AMBIGUITIES = {
    'q09-int25': AMBIGUITIES['q09-int25'],
    'q10-int25': {
        'code':'Q10_HISTORICAL_GRANT_ANCHOR',
        'operating_prompt':'显性期无维持性更新，稳定期按设备与厂务证据估算。预算仍写上年 CHIPS 资本相关激励。',
        'frozen_gold':'补助按 FY2025 的 769 百万美元作为历史基数。',
        'historical_review':AMBIGUITIES['q10-int25'],
        'handling':'历史 v3 原卷诊断与现行 v4 认证及再投资验收分别存档。补助年度在自动回执中标明待裁决。',
    },
}


def image_id(reference):
    result = subprocess.run(['docker','image','inspect','--format','{{.Id}}',reference],
                            env=ENV,capture_output=True,text=True,check=False)
    return result.stdout.strip() if result.returncode==0 else None


def verify_image_tests(image, tests):
    """Check identical test bytes and the expected runtime base in a cached image."""
    base = next(line.split()[1] for line in (tests/'Dockerfile').read_text().splitlines() if line.startswith('FROM '))
    meta = cli(['docker','image','inspect','--format','{{json .RootFS.Layers}}',image])
    base_layers = json.loads(cli(['docker','image','inspect','--format','{{json .RootFS.Layers}}',base]))
    assert json.loads(meta)[:len(base_layers)]==base_layers
    container = cli(['docker','create','--network','none',image]).strip()
    try:
        with TemporaryDirectory() as tmp:
            cli(['docker','cp',f'{container}:/tests/.',tmp])
            assert hashes(Path(tmp))==hashes(tests)
    finally:
        cli(['docker','rm',container])


def install_verifier(task, ambiguity=None):
    """Use the same verifier sources for a frozen release and fresh seeds."""
    truth = task/'tests/truth.json'
    if truth.exists():
        data = j(truth)
        apply_evidence(data,task)
        if ambiguity is not None:
            data['manual_review'] = ambiguity
        save(truth,data)
        shutil.copy2(HERE/'reviewed_grader.py',task/'tests/grade.py')
        if data.get('operating_ledger'):
            shutil.copy2(HERE/'operating_formats.py',task/'tests/operating_formats.py')
    elif task.name.startswith('q05'):
        shutil.copy2(HERE/'reviewed_pilot.py',task/'tests/pilot.py')
    else:
        return {}
    config = task/'task.toml'
    section = tomllib.loads(config.read_text())['verifier']['environment']
    old = section['docker_image']
    fingerprint = sha256(json.dumps(hashes(task/'tests'),sort_keys=True).encode()).hexdigest()[:12]
    tag = f'dcf-harbor-verifier:portable-{task.name}-{fingerprint}'
    image = image_id(tag)
    if image is None:
        subprocess.run(['docker','build','--network','none','--pull=false','-t',tag,str(task/'tests')],
                       env=ENV,check=True,capture_output=True)
        image = image_id(tag)
        assert image
    else:
        verify_image_tests(image,task/'tests')
    config.write_text(config.read_text().replace(old,tag))
    return {tag:image}


def stage(dest, baseline=BASE, ambiguities=AMBIGUITIES):
    if dest.exists():
        raise SystemExit(f'Use a fresh output directory: {dest}')
    manifest = j(baseline/'manifest.json')
    before = manifest.get('task_hashes',manifest.get('hashes'))
    source = baseline/'DCFEval'
    assert {t.name:hashes(t) for t in source.iterdir()}==before
    target = dest/'DCFEval'
    shutil.copytree(source,target,ignore=shutil.ignore_patterns('__pycache__'))
    images = {}
    for task in sorted(target.iterdir()):
        images.update(install_verifier(task,ambiguities.get(task.name)))
    after={t.name:hashes(t) for t in target.iterdir()}
    diffs={}
    for name,files in before.items():
        assert files.keys()==after[name].keys()
        diffs[name]=[k for k in files if files[k]!=after[name][k]]
        assert all(k in {'task.toml','tests/grade.py','tests/truth.json','tests/pilot.py'} for k in diffs[name])
        old_truth=source/name/'tests/truth.json'
        if old_truth.is_file():
            z,new=j(old_truth),j(target/name/'tests/truth.json')
            assert all(new[k]==v for k,v in z.items() if k not in ('facts','manual_review'))
            assert all({k:v for k,v in new['facts'][fact].items() if k not in ('equiv','components')}==
                       {k:v for k,v in old.items() if k not in ('equiv','components')} for fact,old in z['facts'].items())
    save(dest/'manifest.json',dict(base_manifest=sha(baseline/'manifest.json'),hashes=after,changed=diffs,images=images))
    save(dest/'待裁决口径.json',ambiguities)


def verify(dest):
    from verifier_fixtures import make
    manifest=j(dest/'manifest.json')
    tasks=dest/'DCFEval'
    archive=j(ARCHIVED/'preflight.json')['workbooks']
    assert {t.name:hashes(t) for t in tasks.iterdir()}==manifest['hashes']
    fixtures=make(dest,archive)
    jobs={}
    names={int(k[1:3]):v['task'] for k,v in archive.items()}
    for key,row in archive.items():
        book=Path(row['book'])
        assert sha(book)==row['book_sha256']
        jobs[key]=(row['task'],book,None,'archive')
    for task in tasks.iterdir():
        jobs[f'oracle-{task.name}']=(task.name,task/'solution/reference.xlsx',1,'oracle')
    for n, stem in {2:'q02-ms24-wrong',3:'q03-ms24-wrong',7:'q07-dis24-wrong',9:'q09-int25-wrong',11:'q11-int25-wrong'}.items():
        jobs['negative-'+stem]=(names[n],ROOT/'controls'/(stem+'.xlsx'),0,'negative')
    jobs.update(fixtures)
    config={}
    for key,(name,book,expected,kind) in jobs.items():
        task=tasks/name
        cmd=['docker','run','--rm','--network','none','--pull','never','--cpus','2','--memory','4096m',
             '-v',str(book)+':/app/output.xlsx:ro','-v',str(dest/'回执'/key)+':/logs/verifier']
        if name=='intel-altera-v2':
            image='sha256:1b7424ca9fae4255b4a6ce3e1372cdc8e511deb90dc4378ac6ec77de2b02176c'
            if kind=='oracle':
                cmd+=['--entrypoint','/bin/bash',image,'/tests/test.sh']
            else:
                source=j(INTEL/'preflight.json')['frozen_files']
                assert all(sha(INTEL/p)==source[p] for p in ('rules.py','run.py'))
                cmd+=['-v',str(INTEL)+':/contract:ro','--entrypoint','/usr/bin/python3',image,'/contract/run.py',
                      '/app/output.xlsx','fixed','/logs/verifier/scorecard.json']
        else:
            tag=tomllib.loads((task/'task.toml').read_text())['verifier']['environment']['docker_image']
            image=manifest['images'][tag]
            cmd+=['--entrypoint','/bin/bash',image,'/tests/test.sh']
        config[key]=dict(task=name,workbook=str(book),workbook_sha256=sha(book),expected=expected,kind=kind,
                         image=image,command=cmd)
    for image in {row['image'] for row in config.values()}:
        assert image==cli(['docker','image','inspect',image,'--format','{{.Id}}']).strip()
    fields=dict(models=[],instance_set=list(config),evidence_rendering='task-identical material hashes in manifest',
                system_prompt=None,user_prompt='identical archived instructions',tool_exposure='local original-base Docker/LibreOffice, no networking',
                skill_index=[],trigger_visibility=[],skill_autonomy_and_limits=None,workflow_and_memory='isolated verifier; read-only input',
                temperature=None,token_limits=0,judge_model=None,rubric='new scorer and explicit provenance metadata; identical gold and tolerances',
                penalty_scale='original five axes, 100, strict binary',randomization=None,logging='scores, probes and exact input digests',
                resume_behavior='deterministic local recalculation only')
    save(dest/'preflight.json',dict(utc=now(),field_by_field=fields,model_api_calls=0,
                                     manifest=sha(dest/'manifest.json'),jobs=config))

    def run(pair):
        key,row=pair
        spot=dest/'回执'/key
        spot.mkdir(parents=True,exist_ok=True)
        subprocess.run(row['command'],env=ENV,check=True,timeout=540)
        card=j(spot/'scorecard.json')
        reward=card.get('reward',int(card.get('passed',False)))
        assert sha(Path(row['workbook']))==row['workbook_sha256']
        if row['expected'] is not None:
            assert row['expected']==reward,(key,reward,card.get('checks'))
        print(key,card.get('total',card.get('score')),reward,flush=True)
        return key,dict(score=card.get('total',card.get('score')),reward=reward,kind=row['kind'],
                        expected=row['expected'],receipt=str((spot/'scorecard.json').relative_to(dest)))
    with ThreadPoolExecutor(max_workers=3) as pool:
        result=dict(pool.map(run,config.items()))
    save(dest/'results.json',result)
    assert result['Q09-ds']['reward']==0
    assert result['Q09-gpt']['reward']==1 and result['Q09-gpt']['score']==100
    assert all(result[k]['reward']==archive[k]['official_reward'] for k in archive if k!='Q09-gpt')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=DEST)
    parser.add_argument('--verify-existing',action='store_true')
    options=parser.parse_args()
    target=options.output.resolve()
    if not options.verify_existing:
        stage(target)
    verify(target)


if __name__=='__main__':
    main()
