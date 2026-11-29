"""Replay the current main cohort offline against the frozen verifiers."""
from concurrent.futures import ThreadPoolExecutor
import csv
from pathlib import Path
import subprocess
import tomllib

from run_suite import ENV, OLD, ROOT, cli, hashes, j, now, save, sha

REVIEW = ROOT/'冻结实测/主集逐卷复核'
RELEASE = ROOT/'release-v3'
LOCK = ROOT/'冻结实测/preflight.json'
INTEL = OLD/'regrades/intel12-contract-v3'


def prepare():
    manifest = j(RELEASE/'manifest.json')
    frozen = j(LOCK)
    old = {(int(r['题']), r['模型']): r for r in csv.DictReader(
        (RELEASE/'旧卷离线复核.csv').read_text(encoding='utf-8-sig').splitlines())}
    spec = {}
    for row in j(ROOT/'comparison.json'):
        n, model, name = row['n'], row['model'], row['task']
        key = f'Q{n:02}-{model}'
        target = RELEASE/'DCFEval'/name
        files = manifest['hashes'][name]
        assert hashes(target) == files, name
        paid = next((r for r in j(ROOT/'冻结实测/results.json')
                     if r['job'] == f'v3-{model}-{name}'), None)
        trial = ROOT/(paid or row)['trial' if paid is None else 'receipt']
        book = trial/'artifacts/app/output.xlsx'
        metadata = j(trial/'result.json')
        assert book.is_file() and metadata['task_name']==name
        if paid:
            assert sha(book) == paid['files']['artifacts/app/output.xlsx']
            assert metadata['task_checksum'] == frozen['checksums'][name]
            card = trial/'verifier/scorecard.json'
            expected = (paid['diagnostic'], paid['reward'])
        else:
            hist = old[n, model]
            assert hist['可比性'] == '可沿用旧答卷'
            expected = (float(hist['v3验收旧卷分']), float(hist['v3验收旧卷奖励']))
            if n == 12:
                card = INTEL/'reports'/('deepseek.json' if model=='ds' else 'gpt56.json')
            else:
                card = RELEASE/'offline'/f'archive-{model}-{name}'/'scorecard.json'
        parsed = tomllib.loads((target/'task.toml').read_text())
        if n == 12:
            image = 'sha256:1b7424ca9fae4255b4a6ce3e1372cdc8e511deb90dc4378ac6ec77de2b02176c'
            intel_audit = j(INTEL/'preflight.json')
            for source in ('rules.py','run.py'):
                assert sha(INTEL/source)==intel_audit['frozen_files'][source]
        else:
            tag = parsed['verifier']['environment']['docker_image']
            image = manifest['images'][tag]
        original_image = image
        test_mount = None
        if n == 5:
            image = cli(['docker','image','inspect','--format','{{.Id}}','dcf-harbor-runtime:ab-20261128-1']).strip()
            test_mount = str(target/'tests')
        assert image == cli(['docker','image','inspect','--format','{{.Id}}',image]).strip()
        spec[key] = dict(official_score=expected[0], official_reward=expected[1], task=name,
                         version='frozen-v3' if paid else 'archived-same-prompt', image=image,
                         original_image=original_image, test_mount=test_mount,
                         book=str(book), book_sha256=sha(book), scorecard=str(card),
                         scorecard_sha256=sha(card), task_files=files)
    assert len(spec)==24 and sum(r['official_reward']==0 for r in spec.values())==22
    audit = dict(utc=now(), comparison='Same original Excel and frozen rule. 22 failures and two passing controls.',
        field_by_field=dict(models=[], instance_set=list(spec), evidence_rendering='hashes per task',
        system_prompt=None,user_prompt='instruction.md hash per task',tool_exposure='pinned LibreOffice verifier in disconnected Docker',
        skill_index=[],trigger_visibility=[],skill_autonomy_and_limits=None,workflow_and_memory='fresh containers; source books read-only',
        temperature=None,token_limits=0,judge_model=None,rubric='published v3 verifier; Q05 mounts hash-checked release tests on original base runtime; same prior Intel12 diagnostic contract',
        penalty_scale='same 100 points and strict gate',randomization=None,logging='per-cell evidence and scorecards',
        resume_behavior='no Agent calls; fresh deterministic replay'),model_api_calls=0,
        preflight_digest=sha(LOCK), workbooks=spec)
    save(REVIEW/'preflight.json',audit)
    return spec


def replay(pair):
    key, s = pair
    dest = REVIEW/'回执'/key
    dest.mkdir(parents=True, exist_ok=True)
    command = ['docker','run','--rm','--network','none','--pull','never','--cpus','2','--memory','4096m',
               '-v',s['book']+':/app/output.xlsx:ro','-v',str(dest)+':/logs/verifier']
    if key.startswith('Q12'):
        command += ['-v',str(INTEL)+':/contract:ro','--entrypoint','/usr/bin/python3',s['image'],'/contract/run.py',
                    '/app/output.xlsx','fixed','/logs/verifier/scorecard.json']
    else:
        if s['test_mount']:
            command += ['-v',s['test_mount']+':/tests:ro']
        command += ['--entrypoint','/bin/bash',s['image'],'/tests/test.sh']
    subprocess.run(command,env=ENV,check=True,timeout=420)
    card = j(dest/'scorecard.json')
    actual = (card['total'], card.get('reward',int(card.get('passed',False))))
    assert actual == (s['official_score'],s['official_reward']), (key,actual)
    assert sha(Path(s['book']))==s['book_sha256']
    assert sha(Path(s['scorecard']))==s['scorecard_sha256']
    print(key,*actual,flush=True)
    return key,dict(score=actual[0],reward=actual[1],digest=sha(dest/'scorecard.json'))


if __name__=='__main__':
    jobs = prepare()
    with ThreadPoolExecutor(max_workers=3) as executor:
        save(REVIEW/'frozen-replay.json',dict(executor.map(replay,jobs.items())))
