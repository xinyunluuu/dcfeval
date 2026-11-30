"""Build the clarified task set, audit it against the recorded control, and run Oracle."""
import argparse
import shutil
import subprocess
import tomllib
from prompt_policy import REPLACEMENTS, revised_instruction
from run_suite import ROOT, ENV, H, j, sha, hashes, save, cli, now, validated_config

base = ROOT / 'regrade-final/DCFEval'
release = ROOT / 'release-v2'
tasks = release / 'DCFEval'

def stage():
    shutil.copytree(base, tasks, dirs_exist_ok=True)
    for number in REPLACEMENTS:
        p = next(tasks.glob(f'q{number:02}-*/instruction.md'))
        p.write_text(revised_instruction(number, p.read_text()))
    old = j(ROOT/'regrade-final/preflight.json')['hashes']
    new = {t.name: hashes(t) for t in tasks.iterdir()}
    assert new.keys() == old.keys() and len(new) == 12
    changes = {}
    for name in new:
        assert old[name].keys() == new[name].keys()
        for path, digest in new[name].items():
            if digest != old[name][path]:
                assert path == 'instruction.md'
                changes[name] = [old[name][path], digest]
    assert sorted(changes) == sorted(next(tasks.glob(f'q{n:02}-*')).name for n in REPLACEMENTS)
    save(release/'manifest.json', dict(hashes=new, prompt_diffs=changes))

def verify():
    name = 'oracle-v2'
    original = j(ROOT/'audits/oracle.json')
    verifier = j(ROOT/'regrade-final/preflight.json')
    tags = {}
    for t in tasks.iterdir():
        cfg = tomllib.loads((t/'task.toml').read_text())
        for role, tag in [('agent',cfg['environment']['docker_image']),('verifier',cfg['verifier']['environment']['docker_image'])]:
            image = cli(['docker','image','inspect',tag,'--format','{{.Id}}']).strip()
            control = original['images'][t.name][role][1]
            if role == 'verifier' and verifier['images'].get(t.name):
                control = verifier['images'][t.name][-1]
            assert image == control
            tags[tag] = image
    args = [str(H),'run','-p',str(tasks),'-e','docker','-o',str(release/'jobs'),
            '--job-name',name,'-a','oracle','-n','1','-k','1','-r','0','--no-force-build']
    cfg, diff = validated_config('oracle',args)
    fields = dict(original['field_by_field'])
    fields.update(user_prompt=j(release/'manifest.json')['prompt_diffs'],images=tags,
                  rubric='frozen final verifier hashes',resume_behavior='single fresh trial per task')
    save(release/'oracle-preflight.json',dict(utc=now(),field_by_field=fields,config=cfg,diff=diff,
         reference_task_set='regrade-final/DCFEval',intended_change='public prompt clarification only',
         files=sha(release/'manifest.json'),command=args,model_api_calls=0))
    with (release/'oracle.log').open('w') as log:
        subprocess.run(args,env=ENV,cwd=ROOT,check=True,stdout=log,stderr=subprocess.STDOUT)
    receipts = {}
    for path in (release/'jobs'/name).glob('*/result.json'):
        r=j(path)
        assert not r['exception_info'] and r['verifier_result']['rewards']['reward']==1
        receipts[r['task_name']]={'reward':1.0,'sha256':sha(path)}
    assert set(receipts)==set(j(release/'manifest.json')['hashes'])
    save(release/'oracle-receipts.json',receipts)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--oracle',action='store_true')
    options=parser.parse_args()
    stage()
    if options.oracle:
        verify()
