"""Pin both original Q10 workbooks, record the preflight, and replay offline."""
import subprocess
import tomllib
from run_suite import ROOT, ENV, j, sha, save, now, hashes, cli


def main():
    frontier=ROOT/'release-v4.1/frontier'
    task=frontier/'tasks/q10-int25'
    locked=j(frontier/'preflight.json')
    frozen=locked['tasks']['q10-int25']['hashes']
    assert hashes(task)==frozen==j(frontier.parent/'manifest.json')['hashes']['q10-int25']
    script=ROOT/'generator/recheck_q10.py'
    tag=tomllib.loads((task/'task.toml').read_text())['verifier']['environment']['docker_image']
    image=locked['images'][tag]
    assert cli(['docker','image','inspect','--format','{{.Id}}',tag]).strip()==image
    destination=frontier/'q10-offline-review'
    destination.mkdir(exist_ok=True)
    command=['docker','run','--rm','--pull','never','--network','none','--cpus','2','--memory','4096m']
    def mount(src,dst):
        command.extend(['-v',f'{src}:{dst}:ro'])
    mount(script,'/review/run.py')
    mount(task/'tests/grade.py','/tests/grade.py')
    mount(task/'tests/truth.json','/tests/truth.json')
    mount(task/'environment/materials/设备更新台账.csv','/review/设备更新台账.csv')
    source_files={}
    for model,receipt in [('ds','receipts/v41-ds-q10-int25.json'),('gpt','q10-gpt-retry/receipt.json')]:
        record=j(frontier/receipt)
        base=ROOT/record['path']
        assert record['checksum']==locked['tasks']['q10-int25']['harbor_checksum']
        for file,digest in record['files'].items():
            source_files[base/file]=digest
        mount(base/'artifacts/app/output.xlsx',f'/review/{model}.xlsx')
        mount(base/'verifier/scorecard.json',f'/review/{model}.json')
    assert all(sha(path)==digest for path,digest in source_files.items())
    command+=['-v',f'{destination}:/review/results','--entrypoint','/usr/bin/python3',image,'/review/run.py']
    fields={'models':[],'instance_set':list(sorted({str(p.parent) for p in source_files if p.name=='result.json'})),
            'evidence_rendering':{k:v for k,v in frozen.items() if k.startswith('environment/materials/')},
            'system_prompt':None,'user_prompt':frozen['instruction.md'],
            'tool_exposure':'pinned LibreOffice verifier, no network, read-only original workbooks',
            'skill_index':[],'trigger_visibility':[],'skill_autonomy_and_limits':None,
            'workflow_and_memory':'offline isolated scenario copies',
            'temperature':None,'token_limits':0,'judge_model':None,
            'rubric':{'grader':frozen['tests/grade.py'],'truth':frozen['tests/truth.json'],
                      'differences':'ENG record identifiers only; reconcile Out row 14 with rows already included in original FCFF; for GPT only also isolate the modeled grant basis and shares in one-change and joint counterfactuals'},
            'penalty_scale':'original 100-point weights and binary pass',
            'randomization':'none','logging':'all raw scorecards, original hashes and impact deltas',
            'resume_behavior':'original archived workbook only, zero model calls'}
    save(destination/'preflight.json',{'utc':now(),'model_api_calls':0,'command':command,'image':image,
        'field_by_field':fields,'script_sha256':sha(script),
        'controls':['original frozen grading','accept uniquely proven ENG record IDs','then reconcile row 14 using originally reported cash lines',
                    'GPT counterfactual: grant basis only vs reconciled control','GPT counterfactual: shares only vs reconciled control',
                    'GPT counterfactual: both vs the single-change scenarios'],
        'inputs':{str(p.relative_to(ROOT)):h for p,h in source_files.items()}})
    subprocess.run(command,env=ENV,check=True,timeout=420)
    assert all(sha(path)==digest for path,digest in source_files.items())


if __name__=='__main__':
    main()
