from pathlib import Path
import sys,re,json,hashlib,shutil,csv,subprocess,tempfile,os,warnings,argparse
from bs4 import BeautifulSoup,XMLParsedAsHTMLWarning
from cloud_upgrade import configure as configure_cloud_inputs
from operating_evidence import configure as configure_operating_evidence
from operating_formats import LEDGERS, install_contract
from prompt_policy import revised_instruction
from spec import build,DOCS,COMP
from grader import value,oracle
from family_checks import check
from task_names import LEGACY_TASK_NAMES, TASK_NAMES
ROOT=Path(__file__).resolve().parents[1];G=ROOT/'generator';DATA=ROOT/'data';S=DATA/'sources';CACHE=DATA/'source-index';D=ROOT/'DCFEval'
PILOT=ROOT.parent/'disney05-pilot';OLD=ROOT.parent/'intel-altera-dcf-v2/harbor';BASE=OLD/'DCFEval/intel-altera-v2'
for frozen in (ROOT/'evaluation/frozen', ROOT/'frozen'):
 if frozen.is_dir():
  PILOT=frozen/'disney05';OLD=frozen/'intel12';BASE=OLD/'DCFEval/intel-altera-v2'
  break
DEP=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies'
def save(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n')
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def parts(t):
 for folder in ['solution','tests','environment/materials']:(t/folder).mkdir(parents=True,exist_ok=True)
 for f in ['solution/solve.sh','environment/Dockerfile','environment/docker-compose.yaml','tests/docker-compose.yaml']:
  shutil.copy2(BASE/f,t/f)
 image_id=LEGACY_TASK_NAMES[t.name]
 (t/'task.toml').write_text((BASE/'task.toml').read_text().replace('intel-altera-v2',image_id).replace('intel-dcf',image_id))
 (t/'tests/Dockerfile').write_text('FROM dcf-harbor-runtime:ab-20261128-1\nWORKDIR /app\nCOPY . /tests/\nRUN chmod 755 /tests/test.sh\n')
 (t/'tests/test.sh').write_text('#!/bin/bash\nset -eu\nmkdir -p /logs/verifier\nexec /usr/bin/python3 /tests/grade.py\n');(t/'tests/test.sh').chmod(0o755)
def render_docs():
 cache=CACHE;cache.mkdir(parents=True,exist_ok=True);alllines={};meta={}
 for doc,(url,title) in DOCS.items():
  orig=S/(doc+'.htm');dst=cache/(doc+'.txt')
  with warnings.catch_warnings():
   warnings.simplefilter('ignore',XMLParsedAsHTMLWarning);bs=BeautifulSoup(orig.read_bytes(),'lxml')
  for e in bs.select('script,style,ix\\:hidden'):e.decompose()
  lines=[' '.join(x.split()) for x in bs.stripped_strings]
  dst.write_text('\n'.join(f'L{i}\t{x}' for i,x in enumerate(lines,1))+'\n')
  alllines[doc]=lines;meta[doc]=dict(title=title,url=url,raw_sha256=digest(orig),text_sha256=digest(dst))
 save(S/'manifest.json',meta);return alllines
def case(n,seed,lines):
 d=build(n,seed);check(d);t=D/TASK_NAMES[f'q{n:02}-{d["doc"].lower()}']
 parts(t);m=t/'environment/materials'; private=t/'tests'
 for src in d['docs']:
  shutil.copy2(CACHE/(src+'.txt'),m/(src+'.txt'))
  shutil.copy2(S/(src+'.htm'),m/(src+'.htm'))
 # Equivalent value lines inside the same documented fiscal table group. Explicit alternative aliases are allowed.
 aliases={'MS24':{'sales':[2785,2859,7588,7637,7698],'shares':[7015],'cloud':[7579],'prior':[7580],'after':[3582],'opening':[6734,6751]},
          'DIS24':{'sales':[4186,4618,8082,8176],'cash':[8595],'inv':[9464],'debtA':[9878],'debtB':[9883],'nci':[7815]},
          'DIS25':{'sales':[7836],'cash':[8380],'inv':[9173],'debtA':[9576],'debtB':[9581],'nci':[7569]},
          'INT25':{'sales':[3506,5818,6091],'debtA':[8415],'nci':[5495,6250],'segment':[3394]}}
 for k,f in d['facts'].items():
  f['equiv']=aliases.get(f['doc'],{}).get(k,[])
  for line in [f['line'],*f['equiv']]:
   text=lines[f['doc']][line-1];nums=[float(s.replace(',','')) for s in re.findall(r'\d[\d,]*(?:\.\d+)?',text)]
   assert f['num'] in nums,(n,k,line,text[:100])
 d['support_refs']={'1':['MS24:L2850','MS24:L7579'],'2':['MSQ4:L108']} if n==4 else {k:[v] for k,v in d['support'].items()}
 if n in (6,10):
  (m/'审批摘录.md').write_text(('OPS-A  国内 Hulu SVOD Only 活动：早场可排，直销能力以 IC 记录为上限。\nOPS-B  同一产品晚场可排，净增目标及能力不变。' if n==6 else 'ENG-A  一期于第一年末通过设备验收；产线认证另见 IC。\nENG-B  扩展项目于第二年末验收，规模为一期 1.4 倍；客户认证另见 IC。')+'\n')
 specific=[k for k in d['facts'] if k not in [f[0] for f in COMP[d['doc']]] and k not in ('histlic','partnerhist')]
 keys=['sales','cash','shares',*specific]; units,rem=divmod(20,len(keys))
 d['fpoints']={k:units+int(j<rem) for j,k in enumerate(keys)}
 d['operating_policy']=[k for k in d['ic'] if k not in ('margin','tax','wacc','g','nw','choice','fund') and (k not in ('early','later') or n==6)]
 # Both cohort calendars are registered to permit an edit of the chosen scenario.
 save(private/'truth.json',d);shutil.copy2(G/'grader.py',private/'grade.py')
 with (m/'投委会预算.csv').open('w',newline='') as f:
  w=csv.writer(f);w.writerow(['编号','数值','口径'])
  for k,v in d['ic'].items():w.writerow([k,'自行选择' if k==d['choice'] else v,d['labels'][k]])
 ids='、'.join(d['docs']);bridge={'MS24':'现金、现金等价物及短期投资用披露合计，另加 Equity and other investments，扣短期债务及长期债务流动和非流动部分。','INT25':'加现金与短期投资合计，扣总金融债务及合并非控股权益。','DIS24':'加年末现金和投资，扣当期和非流动借款及非控股权益。','DIS25':'加年末现金和投资，扣当期和非流动借款及非控股权益。'}[d['doc']]
 text=f"""# {d['title']} · 集团普通股回溯估值
以 FY{d['year']} 财年末为估值日，资料截止相应年度报告发布日（同日业绩会与早期申报可用）。从空白 Excel 做完整集团 FCFF 估值，提交 /app/output.xlsx。公司披露为 {ids} 的完整原文及逐行文本，两者内容相同。其余文件为本次模拟预算，金额及股数单位百万，比例小数，币种美元。所有现金流年末发生。

{d['notes']}

显性期五年及首个正常化年度逐年建模。未单独覆盖的收入以集团报告口径为底、按 core 增长，正常化年增长 g。普通经营 EBIT 按 margin；正 EBIT 缴税，亏损不结转，专项税务口径见上文。普通折旧、资本开支、期末运营净营运资本分别按 da、capex、nw 乘当期集团收入。期初按基期集团收入计，任何专项增减单列。首个正常化年度以外无继续增量的临时项目不得资本化。以该正常化 FCFF 求永续终值。普通股桥中，{bridge}其余一般事项净额为零。用估值日实际在外普通股而非平均稀释股数。

交付接口：Out!B5:G5 六年 FCFF；B7、B8、B9 分别为经营 EV、普通股价值、每股价值。B12:G12 为集团收入，B13:G13 为含专项影响的经营 EBIT，B14:G14 为普通 NOPAT、普通折旧、普通 CapEx 和普通 ΔNWC 之外的专项经营现金调整净额，B15:G15 为{d['metric']}。用公式链接实际排程；底稿布局自定。另保留现金税与终值计算。
 
Map 工作表从第二行起，A 来源（财报编号或 IC），B 为该事实数值实际所在的带行号文本行（如 L1234；表头里的金额单位按题面换算），或预算原编号，C 为实际可编辑的单个数值单元格（工作表!地址），D 为自选政策依据（财报编号:L行号或审批摘录记录号）。年度金额与百分比须按原文和题面标准化。每份原始输入保留一个可修改的数值；可另外登记不同情景的备选输入。探针可能只改变一个预算或财报事实，其余输入保持固定。"""
 if n==3:text+='\n已起租债务可登记披露合计，也可登记名义付款及其隐含利息两项后求净额。未起租承诺转换为百万美元。'
 if n==4:text+='\n为便于预算切换，保留两个期间的分部金额和 Q4 分部报告增速（小数）。'
 if n==6:text+='\n首年以后酒店以外的本题重点业务（Hulu SVOD Only）按首年实际预算收入滚动，订阅量分别按上述增速滚动。'.replace('酒店以外的本题重点业务','本题重点业务')
 if n==10:text+='\n请保留财资估计 fund 为可修改预算输入，并在底稿中对融资作分类；验收时可切换工程、资金和认证情景。'
 if n==8:text+='\n普通经营收入本题仅按集团预算滚动；专项节税在 B15:G15 展示，但不进入 B14:G14。'
 (t/'instruction.md').write_text(revised_instruction(n,text)+'\n')
 return t


def build_operating_case(task, seed):
    legacy_id = LEGACY_TASK_NAMES[task.name]
    if legacy_id == 'q04-ms24':
        configure_cloud_inputs(task, seed)
    configure_operating_evidence(task, seed)
    truth = task/'tests/truth.json'
    spec = json.loads(truth.read_text())
    install_contract(task, spec, task_id=legacy_id)
    save(truth, spec)
    shutil.copy2(G/'reviewed_grader.py', task/'tests/grade.py')
    shutil.copy2(G/'operating_formats.py', task/'tests/operating_formats.py')


def existing():
 t=D/TASK_NAMES['q05-disney'];parts(t)
 shutil.copytree(PILOT/'agent',t/'environment/materials',dirs_exist_ok=True)
 (t/'environment/materials/instruction.md').unlink(missing_ok=True)
 (t/'instruction.md').write_text((PILOT/'agent/instruction.md').read_text()+'\n提交路径 /app/output.xlsx，所有材料在 /app/materials。\n')
 shutil.copy2(PILOT/'work/low.xlsx',t/'solution/reference.xlsx');shutil.copy2(PILOT/'instance.json',t/'tests/instance.json')
 shutil.copy2(PILOT/'rules/grade.py',t/'tests/pilot.py');shutil.copy2(G/'pilot_wrapper.py',t/'tests/grade.py')
 shutil.copytree(BASE,D/TASK_NAMES[BASE.name],dirs_exist_ok=True)
def main(seed, output_root=None):
 global ROOT,D,S,DATA,CACHE
 if output_root is not None:
  ROOT=Path(output_root).resolve();ROOT.mkdir(parents=True,exist_ok=True)
  DATA=ROOT/'data';D=ROOT/'DCFEval';DATA.mkdir(parents=True,exist_ok=True)
  shutil.copytree(S,DATA/'sources',dirs_exist_ok=True);S=DATA/'sources';CACHE=DATA/'source-index'
 lines=render_docs();allcases=[case(n,seed,lines) for n in (1,2,3,4,6,7,8,9,10,11)]
 for task in allcases:
  if LEGACY_TASK_NAMES[task.name] in LEDGERS:
   build_operating_case(task, seed)
 existing()
 with tempfile.TemporaryDirectory() as tmp:
  p=Path(tmp);(p/'node_modules').symlink_to(DEP/'node/node_modules',target_is_directory=True);shutil.copy2(G/'workbook.mjs',p/'workbook.mjs')
  subprocess.run([DEP/'node/bin/node',p/'workbook.mjs',*allcases],check=True)
 for t in allcases:
  (t/'solution/reference.xlsx.inspect.ndjson').unlink(missing_ok=True)
 save(ROOT/'generation.json',dict(seed=seed,task_ids=sorted(x.name for x in D.iterdir() if x.is_dir()),sources=json.loads((S/'manifest.json').read_text()),pilot_seed=3872461164,
    code={p.name:digest(p) for p in G.iterdir() if p.is_file() and p.suffix in ('.py','.mjs')}))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--seed',type=int,default=260511);p.add_argument('--output-root',type=Path);args=p.parse_args();main(args.seed,args.output_root)
