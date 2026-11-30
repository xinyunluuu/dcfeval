"""Record the experiment before replaying the single archived Q04 workbook locally."""
import subprocess
import tomllib

from run_suite import ENV, ROOT, cli, hashes, j, now, save, sha


def main():
    frontier=ROOT/'release-v4.1/frontier'
    task=frontier/'tasks/q04-ms24'
    locked=j(frontier/'preflight.json')
    frozen=locked['tasks']['q04-ms24']['hashes']
    assert hashes(task)==frozen
    manifest=j(ROOT/'release-v4.1/manifest.json')
    assert manifest['hashes']['q04-ms24']==frozen
    trial=j(frontier/'receipts/v41-ds-q04-ms24.json')
    base=ROOT/trial['path']
    original={base/name:digest for name,digest in trial['files'].items()}
    assert all(sha(path)==digest for path,digest in original.items())
    ledger=task/'environment/materials/经营台账.csv'
    grade=task/'tests/grade.py'
    truth=task/'tests/truth.json'
    script=ROOT/'generator/recheck_q04_ops.py'
    tag=tomllib.loads((task/'task.toml').read_text())['verifier']['environment']['docker_image']
    image=locked['images'][tag]
    assert cli(['docker','image','inspect','--format','{{.Id}}',tag]).strip()==image
    destination=frontier/'q04-ops-replay'
    destination.mkdir(exist_ok=True)
    flags=['docker','run','--rm','--pull','never','--network','none','--cpus','2','--memory','4096m']
    for host,inside in [(script,'/review/run.py'),(grade,'/tests/grade.py'),(truth,'/tests/truth.json'),
                        (ledger,'/review/经营台账.csv'),(base/'artifacts/app/output.xlsx','/review/output.xlsx'),
                        (base/'verifier/scorecard.json','/review/scorecard.json')]:
        flags+=['-v',f'{host}:{inside}:ro']
    command=[*flags,'-v',f'{destination}:/review/results','--entrypoint','/usr/bin/python3',image,'/review/run.py']
    controls={
        'original':'unchanged v4.1 scorecard and original Excel',
        'two_identifiers':'B01 and R00 as their unambiguous input IDs in parsed Map',
        'verified_identifiers':'add P01/P02 and R01/R02 with explicit due/signed component and agreeing original Inputs labels',
    }
    settings={'models':[],'instance_set':[trial['path']],
              'evidence_rendering':{k:v for k,v in frozen.items() if k.startswith('environment/materials/')},
              'system_prompt':None,'user_prompt':frozen['instruction.md'],
              'tool_exposure':'pinned offline Docker LibreOffice; read-only workbook and source',
              'skill_index':[],'trigger_visibility':[],'skill_autonomy_and_limits':None,
              'workflow_and_memory':'single workbook, identical original formula cells; isolated scenario copies',
              'temperature':None,'token_limits':0,'judge_model':None,
              'rubric':{'sha256':sha(grade),'truth':sha(truth),'acceptance':'unchanged checks and numerical tolerances'},
              'penalty_scale':'100 point diagnosis and original binary strict gate',
              'randomization':'none','logging':'each full scorecard, explicit source mapping and perturbation results',
              'resume_behavior':'offline rerun of exact archived bytes only'}
    save(destination/'preflight.json',{'utc':now(),'model_api_calls':0,'intended_change':'parsed identifiers only',
        'control':controls,'field_by_field':settings,'source_preflight':sha(frontier/'preflight.json'),
        'input_files':{str(p.relative_to(ROOT)):d for p,d in original.items()},
        'driver_sha256':sha(script),'image':image,'command':command})
    subprocess.run(command,env=ENV,check=True,timeout=420)
    assert all(sha(path)==digest for path,digest in original.items())


if __name__=='__main__':
    main()
