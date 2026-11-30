"""Replay the frozen submission cohort with the merged verifiers."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import tomllib

from run_suite import ENV, ROOT, cli, hashes, j, now, save, sha
from verifier_release import ARCHIVED, INTEL, image_id, verify_image_tests

PUBLISHED = ROOT/'release-v4.1'
HISTORICAL = ROOT/'release-v3.1'
NEW_CONTRACTS = {'q04-ms24','q10-int25'}


def replay():
    archive = j(ARCHIVED/'preflight.json')['workbooks']
    history_preflight = j(HISTORICAL/'preflight.json')
    expected = j(HISTORICAL/'results.json')
    release = j(PUBLISHED/'manifest.json')
    historical = j(HISTORICAL/'manifest.json')
    assert {t.name:hashes(t) for t in (PUBLISHED/'DCFEval').iterdir()} == release['hashes']
    assert {t.name:hashes(t) for t in (HISTORICAL/'DCFEval').iterdir()} == historical['hashes']
    out = PUBLISHED/'archived-replay'
    plan = {}
    rebuilt_images = {}
    for label, row in sorted(archive.items()):
        name = row['task']
        prompt_has_changed = name in NEW_CONTRACTS
        version = HISTORICAL if prompt_has_changed else PUBLISHED
        manifest = historical if prompt_has_changed else release
        task = version/'DCFEval'/name
        published_files = manifest['hashes'][name]
        exposed = {key for key in published_files if key.startswith('environment/') or key=='instruction.md'}
        assert all(published_files[key]==row['task_files'][key] for key in exposed), label
        book = Path(row['book'])
        assert sha(book)==row['book_sha256']==history_preflight['jobs'][label]['workbook_sha256']
        spot = out/'receipts'/label
        args = ['docker','run','--rm','--network','none','--pull','never','--cpus','2','--memory','4096m',
                '-v',f'{book}:/app/output.xlsx:ro','-v',f'{spot}:/logs/verifier']
        if name=='intel-altera-v2':
            image = history_preflight['jobs'][label]['image']
            reference = j(INTEL/'preflight.json')['frozen_files']
            assert all(sha(INTEL/p)==reference[p] for p in ('rules.py','run.py'))
            args += ['-v',f'{INTEL}:/contract:ro','--entrypoint','/usr/bin/python3',image,
                     '/contract/run.py','/app/output.xlsx','fixed','/logs/verifier/scorecard.json']
        else:
            tag = tomllib.loads((task/'task.toml').read_text())['verifier']['environment']['docker_image']
            image = manifest['images'][tag]
            if image_id(image) is None:
                if image not in rebuilt_images:
                    current = image_id(tag)
                    assert current, tag
                    verify_image_tests(current,task/'tests')
                    rebuilt_images[image] = current
                image = rebuilt_images[image]
            args += ['--entrypoint','/bin/bash',image,'/tests/test.sh']
        plan[label] = {'task':name,'contract':version.name,'book':str(book),'book_sha256':sha(book),
                       'image':image,'command':args,'receipt':(spot/'scorecard.json').relative_to(PUBLISHED).as_posix(),
                       'public_files':{key:published_files[key] for key in sorted(exposed)},
                       'scorecard_sha256_at_submission':row['scorecard_sha256'],
                       'expected_score':expected[label]['score'],'expected_reward':expected[label]['reward'],
                       'original_score':row['official_score'],'original_reward':row['official_reward']}
    assert len(plan)==24 and sum(row['contract']==PUBLISHED.name for row in plan.values())==20
    for image in {trial['image'] for trial in plan.values()}:
        assert cli(['docker','image','inspect','--format','{{.Id}}',image]).strip()==image
    fields = {
        'models':[],'instance_set':list(plan),
        'evidence_rendering':{k:{f:v for f,v in row['public_files'].items() if f.startswith('environment/')} for k,row in plan.items()},
        'system_prompt':None,'user_prompt':{k:row['public_files']['instruction.md'] for k,row in plan.items()},
        'tool_exposure':'same local verifier images, no network, read-only XLSX mount',
        'skill_index':[],'trigger_visibility':[],'skill_autonomy_and_limits':None,
        'workflow_and_memory':'isolated LibreOffice replay from existing workbooks','temperature':None,
        'token_limits':0,'judge_model':None,'rubric':'merged v3.1 behavior; old prompt for Q04/Q10; dedicated Q12 contract',
        'penalty_scale':'original score and strict binary reward','randomization':None,
        'logging':'workbook SHA and per-workbook scorecard SHA','resume_behavior':'single offline replay per workbook',
    }
    save(out/'preflight.json',{'utc':now(),'model_api_calls':0,'field_by_field':fields,'jobs':plan,
        'control':sha(HISTORICAL/'results.json'),'published_manifest':sha(PUBLISHED/'manifest.json'),
        'equivalent_rebuilt_images':rebuilt_images,
        'intended_change':'Use v4.1 verifier images wherever the prompt and public files match the archived trial. Retain v3.1 prompt for Q04 and Q10.'})

    def run(pair):
        label,row = pair
        receipt = PUBLISHED/row['receipt']
        receipt.parent.mkdir(parents=True,exist_ok=True)
        subprocess.run(row['command'],env=ENV,check=True,timeout=500,stdout=subprocess.DEVNULL)
        card = j(receipt)
        score = card.get('total',card.get('score'))
        reward = card.get('reward',int(card.get('passed',False)))
        assert (score,reward)==(row['expected_score'],row['expected_reward']),(label,score,reward,row)
        assert sha(Path(row['book']))==row['book_sha256']
        print(label,row['contract'],score,reward,flush=True)
        return label, {k:row[k] for k in ('task','contract','receipt','book_sha256','original_score','original_reward')} | {
            'score':score,'reward':reward,'sha256':sha(receipt)}
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = dict(pool.map(run,plan.items()))
    save(out/'results.json',results)


if __name__=='__main__':
    replay()
