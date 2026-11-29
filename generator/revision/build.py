"""Generate three controlled A/B evidence-update pairs from Disney's archived approved DCF."""
import argparse
import csv
import hashlib
import json
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BASE=ROOT/'release-v3/DCFEval/q05-disney'
DEPS=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies'
sys.path.insert(0,str(BASE/'tests'))
from pilot import truth,support,gold,bindings,PX

def save(p,obj):
    p.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')

def generate(seed,dst):
    from openpyxl import load_workbook
    rng=random.Random(seed);src=BASE/'solution/reference.xlsx'
    d=json.loads((BASE/'tests/instance.json').read_text());origin={**truth(d),'rate':support(d)[1][0]}
    mapped=bindings(load_workbook(src));assert all(abs(mapped[k][1]-v)<1e-8 for k,v in origin.items())
    out=dst/'RevisionEval';out.mkdir(parents=True,exist_ok=True);control=dst/'controls';control.mkdir(exist_ok=True)
    plan=[]; pairs=[];events=['release','shift','signal'];rng.shuffle(events)
    for idx,event in enumerate(events,1):
        period='P10';slack=rng.choice(['P02','P03','P04','P05','P06'])
        rooms=rng.randint(75,115);days=rng.randint(11,18);qty=rooms*days
        ids=[f'R{x:04}' for x in rng.sample(range(1000,9999),3)]
        edits={};gap='NONE'
        if event=='release':
            decision='UPDATE';use=ids[:1];edits={period+'.closed':origin[period+'.closed']-qty}
            text=[(ids[0],f'已签发，国内酒店工程验收。{period} 原计划封闭的 {rooms} 间客房提前通过验收，每间在原封闭期内额外开放 {days} 晚。其余工程日历和预订协议沿用原计划。')]
            direct=f'将 {period}.closed 减少 {qty:,} 间夜。'
        elif event=='shift':
            decision='REPHASE';use=ids[:2];edits={period+'.closed':origin[period+'.closed']-qty,slack+'.closed':origin[slack+'.closed']+qty}
            text=[(ids[0],f'生效附件一，国内酒店。取消 {period} 的一项封闭工单，共 {rooms} 间房，每间 {days} 晚。'),
                  (ids[1],f'生效附件二，同一工单转至 {slack} 全量实施，房数和工期见本批附件一。两份附件合并生效，全年施工总量固定。')]
            direct=f'将 {period}.closed 减少 {qty:,} 间夜，将 {slack}.closed 增加同额。'
        else:
            decision='HOLD';use=ids[:1];gap='DOMESTIC_DIRECT_CONVERSION'
            text=[(ids[0],f'国际酒店渠道复盘已确认：本季旅行代理询单量同比增加 {rng.randint(12,26)}%。统计对象为代理机构的询单；未跟踪其最终预订。')]
            direct='国内业务基准维持原值。调整其转化率仍需同地区、同季节、同渠道的线索到预订记录。'
        text.append((ids[-1],'已撤回的工作稿：国内酒店计划取消全部装修。该稿在审批前撤回。'))
        rng.shuffle(text)
        s=dict(edits=edits,ids=use,decision=decision,gap=gap)
        val=gold({**origin,**edits});delta=val[PX]-gold(origin)[PX]
        assert (delta>1e-6 if edits else delta==0)
        if event=='shift':
            assert sum(edits[k]-origin[k] for k in edits)==0
            assert val['K12']>gold(origin)['K12'] and all(val[k]==gold(origin)[k] for k in [c+'12' for c in 'BCDEFGHIJLM'])
        case=out/f'dis-rev-{idx:02}-a'
        def record(file,changes,act=decision,rows=None,missing=gap):
            cells={'!'.join(mapped[k][0]):v for k,v in changes.items()}
            plan.append(dict(cells=cells,decision=act,ids=use if rows is None else rows,gap=missing,output=str(file.resolve())))
        record(control/f'{idx}-oracle.xlsx',edits)
        # Counterexamples isolate unsubstantiated evidence and an incorrect/omitted revision.
        record(control/f'{idx}-bad-cite.xlsx',edits,rows=[ids[-1]])
        bad=dict(edits)
        if event=='shift':del bad[slack+'.closed']
        elif event=='release':bad={}
        else:bad={'rate':origin['rate']+.06}
        record(control/f'{idx}-bad-input.xlsx',bad)
        for arm in ('a','b'):
            t=out/f'dis-rev-{idx:02}-{arm}'
            shutil.copytree(BASE/'environment',t/'environment',dirs_exist_ok=True)
            mat=t/'environment/materials';shutil.copy2(src,mat/'approved.xlsx')
            (mat/'最新经营文件.md').write_text('# 当期经营文件（模拟）\n\n批次截至同一估值日，覆盖或补充此前同事项的经营预算；单位见各记录。\n\n'+'\n\n'.join(f'{i}　{v}' for i,v in text)+'\n')
            (t/'instruction.md').write_text('''# 国内酒店 · 估值修订委托
使用 /app/materials 中的 approved.xlsx 作为已批准基准，估值日、集团借款和折现政策均沿用。最新经营文件是同一估值日新增收到的模拟经营记录。请决定国内酒店基准应如何处理，交付可重算的 /app/output.xlsx。保留 Map 中输入的可编辑地址和 Out 的已有输出接口。除有充分支持的输入外，沿用已批准假设。房数乘实际晚数为间夜，供给与可兑现需求均限制销售，未满足需求不跨月结转。必须核对月度与全年，最终更新要传导到每股价值。
在 Revision 页填写 B2 处理代码（UPDATE 改变基准、REPHASE 等量跨月迁移、HOLD 保留基准），B3 列出对本次处理起决定作用的最新文件记录号，多个编号用英文逗号隔开；保留基准时列出已核实但适用范围不足的新增信号。B4 填待补证据的类别（NONE、DOMESTIC_DIRECT_CONVERSION 对应国内同季直销转化记录、ENGINEERING_SIGNOFF 对应工程签发、BOOKING_CONTRACT 对应订房合同）。可在 B5 写出理由供复核。原工作簿和经营材料见 materials。
''' + ('\n投委会已指定本次基准输入的处理：'+direct+'其余输入沿用已批准值。\n' if arm=='a' else ''))
            (t/'solution').mkdir(exist_ok=True);shutil.copy2(BASE/'solution/solve.sh',t/'solution/solve.sh')
            (t/'tests').mkdir(exist_ok=True)
            for f in ('Dockerfile','docker-compose.yaml','test.sh','pilot.py','instance.json'):shutil.copy2(BASE/'tests'/f,t/'tests'/f)
            shutil.copy2(HERE/'grade.py',t/'tests/grade.py');save(t/'tests/scenario.json',s)
            # Both arms share exact materials and the same grader image.
            def tag(folder):
                h=hashlib.sha256()
                for p in sorted(folder.rglob('*')):
                    if p.is_file():h.update(p.relative_to(folder).as_posix().encode()+b'\0'+p.read_bytes())
                return h.hexdigest()[:12]
            import tomllib
            raw=(BASE/'task.toml').read_text();cfg=tomllib.loads(raw)
            raw=raw.replace(cfg['environment']['docker_image'],'dcf-harbor-agent:revision-'+tag(t/'environment')).replace(cfg['verifier']['environment']['docker_image'],'dcf-harbor-verifier:revision-'+tag(t/'tests')).replace('task_family = "q05-disney"','task_family = "evidence-revision"')
            (t/'task.toml').write_text(raw)
        pairs.append(dict(pair=idx,event=event,seed=seed,price_delta=delta,decision=decision))
    with tempfile.TemporaryDirectory() as temp:
        where=Path(temp);(where/'node_modules').symlink_to(DEPS/'node/node_modules',target_is_directory=True)
        shutil.copy2(HERE/'fixtures.mjs',where/'fixtures.mjs');save(where/'jobs.json',plan)
        subprocess.run([DEPS/'node/bin/node',where/'fixtures.mjs',src,where/'jobs.json'],check=True,cwd=where,stdout=subprocess.DEVNULL)
    for item in pairs:
        i=item['pair']
        for t in out.glob(f'dis-rev-{i:02}-*'):shutil.copy2(control/f'{i}-oracle.xlsx',t/'solution/reference.xlsx')
    save(dst/'pairs.json',pairs)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--seed',type=int,default=91220);p.add_argument('--output',type=Path,default=ROOT/'证据更新实验')
    args=p.parse_args();generate(args.seed,args.output.resolve())
