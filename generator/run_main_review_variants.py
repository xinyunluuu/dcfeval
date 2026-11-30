"""Audit planned changes before launching the targeted offline review."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess

from replay_main_cohort import RELEASE, REVIEW
from run_suite import ENV, ROOT, j, now, save, sha

CASES = {
    'Q02-gpt':'Recognize alternate rounded narrative disclosure, preserve supplied value and numerical threshold.',
    'Q07-gpt':'Recognize the same FY2024 amortization amount from another disclosed table.',
    'Q05-ds':'Accept matching K24 file suffix and income statement row label only.',
    'Q05-gpt':'Same exact Q05 rule applied to both models.',
    'Q06-ds':'Recognize identical IC codes supported by a matching budget-file reference.',
    'Q09-ds':'Apply external unit growth starting in year two under the prompt wording.',
    'Q09-gpt':'Test same timing convention on the GPT Q09 workbook.',
    'Q10-gpt':'Confirm the two cash inputs and independently test their delta against the submitted baseline.',
    'Q11-ds':'Confirm the exact cash aggregate cited to its two source rows and test its delta.',
    'Q01-gpt':'Change only the dated share count on a temporary copy to isolate downstream effect.',
    'Q06-gpt':'Same share-count isolation.',
    'Q08-gpt':'Same share-count isolation.',
    'Q11-gpt':'Same share-count isolation.',
}


def run_all():
    baseline = j(REVIEW/'preflight.json')
    replay = j(REVIEW/'frozen-replay.json')
    out = REVIEW/'定向复算'
    script = Path(__file__).with_name('main_review_variants.py')
    jobs = {}
    for key, intention in CASES.items():
        row = baseline['workbooks'][key]
        book = Path(row['book'])
        raw = REVIEW/'回执'/key/'scorecard.json'
        assert sha(book)==row['book_sha256'] and sha(raw)==replay[key]['digest']
        target = out/key
        target.mkdir(parents=True,exist_ok=True)
        args = ['docker','run','--rm','--network','none','--pull','never','--cpus','2','--memory','4096m',
                '-v',str(book)+':/app/submission.xlsx:ro','-v',str(raw)+':/review/raw.json:ro',
                '-v',str(script)+':/review/check.py:ro','-v',str(target)+':/review/result',
                '--entrypoint','/usr/bin/python3']
        if row['test_mount']:
            args += ['-v',row['test_mount']+':/tests:ro']
        sources={'Q10-gpt':'INT25.txt','Q11-ds':'INT25.txt','Q02-gpt':'MS24.txt','Q07-gpt':'DIS24.txt'}
        if key in sources:
            rel=Path('environment/materials')/sources[key]
            source = RELEASE/'DCFEval'/row['task']/rel
            assert sha(source)==row['task_files'][str(rel)]
            args += ['-v',str(source)+':/review/text.txt:ro']
        jobs[key] = {'command':args+[row['image'],'/review/check.py',key],
                     'intended_change':intention,'original_book_sha256':sha(book),'baseline_scorecard':sha(raw)}
    fields = dict(baseline['field_by_field'])
    fields.update(instance_set=list(jobs),rubric='Each targeted change stated per job; all use archived Excel and frozen numerical tolerances.',
                  penalty_scale='record official scores alongside targeted results; counterfactual input corrections receive no credit',
                  logging='per-probe receipts and all interventions recorded')
    save(out/'preflight.json',dict(utc=now(),field_by_field=fields,model_api_calls=0,script_sha256=sha(script),
                                  baseline_preflight=sha(REVIEW/'preflight.json'),jobs=jobs))

    def run(item):
        key,job=item
        subprocess.run(job['command'],env=ENV,check=True,timeout=480)
        row=j(out/key/'result.json')
        print(key,row,flush=True)
        return key,row
    with ThreadPoolExecutor(max_workers=3) as pool:
        save(out/'results.json',dict(pool.map(run,jobs.items())))

if __name__=='__main__':
    run_all()
