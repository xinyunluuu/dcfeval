"""Case families, evidence references and dated operating policies. Source line numbers refer to pinned normalized filings."""
import random
from dataclasses import dataclass,field

DOCS={
'MS24':('https://www.sec.gov/Archives/edgar/data/789019/000095017024087843/msft-20240630.htm','Microsoft FY2024 10-K'),
'MSQ2':('https://www.sec.gov/Archives/edgar/data/789019/000095017024008814/msft-20231231.htm','Microsoft FY24 Q2 10-Q'),
'MSQ4':('https://www.microsoft.com/en-us/investor/earnings/fy-2024-q4/press-release-webcast','Microsoft FY24 Q4 results'),
'MSCALL':('https://www.microsoft.com/en-us/investor/events/fy-2024/earnings-fy-2024-q4','Microsoft FY24 Q4 call'),
'DIS24':('https://www.sec.gov/Archives/edgar/data/1744489/000174448924000276/dis-20240928.htm','Disney FY2024 10-K'),
'DIS25':('https://www.sec.gov/Archives/edgar/data/1744489/000174448925000155/dis-20250927.htm','Disney FY2025 10-K'),
'DIS8K':('https://www.sec.gov/Archives/edgar/data/1744489/000174448925000126/dis-20250609.htm','Disney June 9 2025 8-K'),
'DISQ3':('https://www.sec.gov/Archives/edgar/data/1744489/000174448925000136/dis-20250628.htm','Disney FY25 Q3 10-Q'),
'INT25':('https://www.sec.gov/Archives/edgar/data/50863/000005086326000011/intc-20251227.htm','Intel FY2025 10-K')}
# label, source value line, reported number, conversion to workbook units
COMP={
'MS24':[('sales',3342,245122),('cash',3502,75543),('inv',3531,14600),('debtA',3555,6693),('debtB',3558,2249),('debtC',3576,42688),('shares',3601,7434)],
'DIS24':[('sales',6874,91361),('cash',7143,6002),('inv',7165,4459),('debtA',7210,6845),('debtB',7219,38970),('nci',7259,4826),('shares',7799,1812)],
'DIS25':[('sales',6670,94425),('cash',6893,5695),('inv',6915,8097),('debtA',6960,6711),('debtB',6969,35315),('nci',7006,4743),('shares',7553,1791)],
'INT25':[('sales',4621,52853),('cash',3893,37416),('debtA',3898,46585),('nci',4898,12079),('shares',5487,4994)]}
def build(n,seed):
 rng=random.Random(seed+1009*n)
 doc='MS24' if n<=4 else 'DIS24' if n<8 else 'DIS25' if n==8 else 'INT25'
 year=2024 if doc in ('MS24','DIS24') else 2025
 inputs={}; labels={};facts={}
 def fact(k,ln,num,scale=1,src=None,aliases=()):
  facts[k]=dict(doc=src or doc,line=ln,num=num,scale=scale,aliases=list(aliases));return k
 for k,l,v in COMP[doc]:fact(k,l,v)
 def ic(k,num,label):inputs[k]=num;labels[k]=label
 def P(**kv):
  for k,(v,label) in kv.items():ic(k,v,label)
 P(core=(round(rng.uniform(.035,.06),3),'其余业务及未另述的集团年度收入增速'),margin=(.38 if n<=4 else .185,'经调整经营 EBIT / 收入（特殊项按委托另行还原）'),tax=(.21,'正应税经营利润现金税率'),da=(.06,'普通折旧摊销 / 收入'),capex=(.085,'普通资本开支 / 收入'),nw=(.055,'经营净营运资本 / 收入'),wacc=(.09,'年末折现率'),g=(.025,'永续增速'))
 names=[];notes=''; choice=None;support={};extra_docs=[]; probes=[]; nodes=[]; output=[];extra='0';base='sales'
 def node(k,expr):nodes.append([k,expr]);return k
 def probe(k,amount):probes.append([k,amount])
 bridge='cash' + ('+inv' if 'inv' in facts else '')+''.join('-'+k for k in ['debtA','debtB','debtC','nci'] if k in facts)
 def series(i,root='sales'):return f'({root})*(1+core)**{min(i,5)}'+('*(1+g)' if i==6 else '')
 def choicefield(label,docs,k='choice'):
  nonlocal choice,support
  choice=k;ic(k,0,label);support=docs
 if n==1:
  title='收购后的全年可比经营基数';extra_docs=['MSQ2']
  fact('post',5592,5729);fact('pro',5605,247442)
  P(acq_g=(round(rng.uniform(.10,.145),3),'收购相关组合年度增速'))
  notes='估值预算以仿佛标的全年并表的合并收入为比较基准。原有组合排除交割日起收购对集团收入的净影响；收购相关组合包含剩余备考净调整。两组合分别增长，首个正常化年度均转永续增速。交易价及一次性购买现金支付无新增结算。期初营运资本以全年可比收入为底。'
  base='pro';metric='收购相关组合收入';probe('post',120);probe('acq_g',.025)
  for i in range(1,7):
   m=node(f'segment{i}',f'(pro-sales+post)*(1+acq_g)**{min(i,5)}'+('*(1+g)' if i==6 else ''))
   output.append((series(i,'sales-post')+'+'+m,None,'0',m))
 elif n==2:
  title='预收合同的履约与收现';metric='专项期末合同负债'
  fact('opening',3157,60184);fact('after',3154,2602)
  for k,ln,v in [('q1',3146,22529),('q2',3148,17664),('q3',3150,12076),('q4',3152,5313)]:fact(k,ln,v)
  P(bill=(rng.randint(8,14)*1000,'首年新签一个合同组合的总合同额'),late=(.22,'首期计划改在次年初收现的比例'),portion=(.35,'新组合首年与次年的履约收入分配：首年占比'))
  notes='集团其余业务以 FY24 报告收入为基数单独增长。经营预算为简化的更新业务：集团其余业务预测不含期初未赚收入的释放或本批新签合同。存量合同按年报逐季度列示的履约表释放，Thereafter 统一在第二年全部履约；存量已在估值日前全额收现。新合同在前两个年度履约并全额收款，除 late 外均在首年收现。普通营运资本仅覆盖其他营运项目，专项合同负债变动须另计。后续无新签同类批次。'
  probe('late',.10);probe('portion',.08)
  for i in range(1,7):
   rel='q1+q2+q3+q4+bill*portion' if i==1 else 'after+bill*(1-portion)' if i==2 else '0'
   collect='bill*(1-late)' if i==1 else 'bill*late' if i==2 else '0'
   change=node(f'move{i}',f'({collect})-({rel})')
   end=node(f'end{i}',('opening' if i==1 else f'end{i-1}')+'+'+change)
   output.append((series(i)+'+('+rel+')',None,change,end))
 elif n==3:
  title='数据中心租赁与容量交付';metric='本批数据中心本年已投产容量（标准单位）'
  fact('lease',6891,27145);fact('commit',6964,108.4,1000)
  P(fraction=(.025,'未起租融资租赁承诺中本批合同占比'),pv=(.78,'本批名义合同付款额折为起租投入价值的系数'),start=(2,'起租暨年初交付年度序号'),unit=(.04,'每百万美元投入形成的可用标准容量'),tariff=(rng.randint(14,22),'每个标准容量的年度收入，百万美元'),life=(10,'资产直线折旧年限'))
  notes='已起租融资租赁采用债务法。集团普通预测已包含所有存量租赁经营现金流。新合同按负债融资形成的新增经济性资本支出处理，起租年初一次计入投入，之后按寿命折旧；当年即可全年供货。普通利润率、普通资本开支和普通折旧均未覆盖新增项目的专属租赁投入与折旧。每年新增项目收入按同一经营利润率形成折旧前贡献。终值年度预算假定维护性新增租赁投入等于该年的专属折旧，项目收入转永续增长。'
  bridge+='-lease';probe('start',1);probe('lease',100);probe('fraction',.005)
  for i in range(1,7):
   cap=node(f'capacity{i}',f'IF({i}>=start,commit*fraction*pv*unit,0)')
   dep=node(f'leasedep{i}',f'IF({i}>=start,commit*fraction*pv/life,0)')
   rev=series(i)+'+'+cap+'*tariff'+('*(1+g)' if i==6 else '')
   output.append((rev,'REV*margin-'+dep,dep+'-'+(dep if i==6 else f'IF({i}==start,commit*fraction*pv,0)'),cap))
 elif n==4:
  title='云业务需求锚与可交付产能';metric='Intelligent Cloud 预测分部收入';extra_docs=['MSQ4','MSCALL']
  fact('cloud',2850,105362);fact('prior',2851,87907);fact('quarter',108,19,.01,'MSQ4')
  choicefield('预测依据：1 全年分部表现，2 最近季度分部表现',{'1':'MS24','2':'MSQ4'});inputs['choice']=1
  P(hair=(.76,'将选定报告增速转为首年订单增速的保留比例'),limit=(.22,'首年可交付增量相对分部基数上限'),cloud_g=(.09,'以后显性年的分部增速'))
  notes='本预算沿用 FY24 Intelligent Cloud 原分部口径。可选同一分部的全年（按两年金额算全精度）或 Q4 当期报告增速作订单锚；证据索引注明适用期间和财报位置。新增订单受供货上限限制，未交付部分不确认收入。首年以后按 cloud_g 滚动实际交付基数。'
  probe('limit',-.15);probe('hair',.13)
  for i in range(1,7):
   m=node(f'cloudrev{i}',('cloud*(1+MIN(limit,hair*IF(choice==1,cloud/prior-1,quarter)))' if i==1 else f'cloudrev{i-1}*(1+'+('g' if i==6 else 'cloud_g')+')'))
   output.append((series(i,'sales-cloud')+'+'+m,None,'0',m))
 elif n==6:
  title='Hulu 订阅获客节奏';metric='Hulu SVOD Only 年末付费订阅（百万）'
  fact('subs',5006,47.4);fact('arpu',5048,12.35)
  P(adds=(round(rng.uniform(2,4),2),'首年净新增订阅总量（百万）'),early=(3,'方案 A 一次性净增的财月'),later=(9,'方案 B 一次性净增的财月'),maxadd=(5,'各活动月最高可承接净增，百万'),follow=(.04,'第二年起 SVOD Only 收入年增幅'))
  choicefield('采用获批排期：1 早场，2 晚场',{'1':'OPS-A','2':'OPS-B'});inputs['choice']=1
  notes='以期末 Hulu SVOD Only 订阅数与全年该产品 ARPU 对历史收入作预算归集，余量为其余业务。首年两个活动排期任择其一，活动月按月初月末均值，此后新用户留存全年；无其他变动。ARPU 覆盖其定义中的所有收入项目。以后订阅数亦按 follow 增长，正常化年按 g。'
  probe('early',1);probe('later',1);probe('adds',.6)
  for i in range(1,7):
   m=node(f'subend{i}','subs+MIN(adds,maxadd)' if i==1 else f'subend{i-1}*(1+'+('g' if i==6 else 'follow')+')')
   hr=node(f'hulurev{i}','(subs*12+MIN(adds,maxadd)*(12.5-IF(choice==1,early,later)))*arpu' if i==1 else f'hulurev{i-1}*(1+'+('g' if i==6 else 'follow')+')')
   output.append((series(i,'sales-subs*12*arpu')+'+'+hr,None,'0',m))
 elif n==7:
  title='内容制作付款与上映摊销';metric='本批制作项目期末未付制作成本'
  fact('histprod',9726,10454);fact('histlic',9730,14027)
  P(budget=(.12,'本次新增制作成本占上年自产内容摊销的比例'),paid=(.58,'制作年度现金支付比例，余款次年付'),amort=(.38,'首年确认摊销比例，余量次年摊完'))
  notes='集团预算经营利润率已覆盖存量自产和外购内容。新增项目在首年完成制作并交付，规模按上年自产内容摊销预算，另按首两年分摊摊销和付款。现金税预算不受本批内容会计摊销时点影响，以专项摊销前经营利润计税；普通营运资本排除内容资产和制作应付。第 3 年起本批余额清零。'
  probe('amort',.18);probe('paid',-.15)
  for i in range(1,7):
   a='histprod*budget*'+('amort' if i==1 else '(1-amort)') if i<=2 else '0'
   pay='histprod*budget*'+('paid' if i==1 else '(1-paid)') if i<=2 else '0'
   output.append((series(i),'REV*margin-('+a+')','('+a+')-('+pay+')','histprod*budget*(1-paid)' if i==1 else '0'))
 elif n==8:
  title='Hulu 税收利益的有限期限';metric='本财年归属于 Disney 的专项净节税额'
  fact('split',9038,50,.01);fact('term',9040,15);extra_docs=['DIS8K','DISQ3']
  P(taxpot=(rng.randint(110,170),'第一年总实际节税（百万美元）'),shift=(.25,'第五年递延至第六年兑现的比例'),stop=(15,'模拟可实现现金节税的最长年数'))
  notes='以 FY2025 年末已完成的法律及支付状态估值。专项总实际节税每年与第一年等额，以申报所述期间和模拟可实现期限的较短者截止。第五年的一部分在第六年才兑现（两期均须处于可实现期）。普通经营 FCFF、正常化现金流和经营 EV 统一列专项前口径；把全部有限期归属现金流的年末现值单列计入普通股桥。已付补价与会计税收收益按其时点与性质处理。'
  probe('shift',.28);probe('stop',-6)
  terms=[]
  for i in range(1,16):
   amt=node(f'benefit{i}',f'IF({i}<=MIN(term,stop),taxpot*(1-split)*'+('(1-shift)' if i==5 else '(1+shift)' if i==6 else '1')+',0)')
   terms.append(f'{amt}/(1+wacc)**{i}')
   if i<=6:output.append((series(i),None,'0',amt))
  bridge+='+'+'+'.join(terms)
 elif n==9:
  title='Foundry 内部交易抵销';metric='Foundry 报告口径分部收入'
  fact('segment',5808,17826);fact('external',5750,307)
  P(transfer=(.045,'内部结算单价第一年相对基年涨幅，之后持平'),volume=(.035,'内部制造服务量年度增速'),fxprice=(.08,'外部客户单价相对基年一次性涨幅'),exvol=(.11,'外部客户数量年度增速'))
  notes='按分部披露重建内部制造业务与外部业务。普通预测覆盖除 Foundry 对外收入外的集团对外销售。内部服务双方同时按新单价结算、无期末内部存货和额外现金税。外部业务第一年价格更新，以后按 exvol 增量，正常化年全集团转永续增长。'
  probe('transfer',.12);probe('fxprice',.09)
  for i in range(1,7):
   ext=node(f'outside{i}',f'external*(1+fxprice)*(1+exvol)**{min(i,5)}'+('*(1+g)' if i==6 else ''))
   inter=node(f'inside{i}',f'(segment-external)*(1+transfer)*(1+volume)**{min(i,5)}'+('*(1+g)' if i==6 else ''))
   output.append((series(i,'sales-external')+'+'+ext,None,'0',ext+'+'+inter))
 elif n==10:
  title='晶圆厂建设、出资与认证';metric='项目可交付销售额上限，百万美元'
  fact('granthist',6677,769);fact('partnerhist',5106,5108)
  P(basecost=(rng.randint(2300,2700),'一期建设支出；扩展方案投资为一期的 1.4 倍'),grantfrac=(.38,'合格项目完工时模拟现金补助/上年 CHIPS 资本相关激励'),fund=(.15,'另行到账的合作方股权融资/上年合作方出资'),cert=(2,'客户最早认证年度序号'),demand=(900,'首个经营年度起的年度外部订单，百万美元'),unit=(.27,'投产后每美元项目支出的年度可交付销售额'),life=(9,'设备折旧年限'))
  choicefield('获批方案：1 一期按期完工；2 延后一年、扩大规模',{'1':'ENG-A','2':'ENG-B'});inputs['choice']=1
  notes='基准方案年初开工、第一年末完工；扩展方案第二年末完工。支出和合格补助均按完工年末一次收付，下一年初可用，且必须通过客户认证。每年实际供货受订单与产能双重限制。项目产出按普通利润率贡献折旧前利润，项目折旧自可用年度计入，计提基数为扣资本补助后的支出。集团普通资本预算不含该项目。终值年项目收入随 g 增长，项目维护投入等于当年项目折旧。合作方资金为模拟新股融资，按集团融资前口径估值；对估值日存量 NCI 仅作账面扣除，未来融资及对应未来权益均不计。'
  probe('cert',2);probe('fund',.17);probe('grantfrac',.10)
  cost=node('buildcost','basecost*IF(choice==1,1,1.4)')
  for i in range(1,7):
   cap=node(f'capacity{i}',f'IF({i}>=MAX(choice+1,cert),buildcost*unit,0)'+('*(1+g)' if i==6 else ''))
   dep=node(f'dep{i}',f'IF({i}>choice,(buildcost-granthist*grantfrac)/life,0)')
   outrev=series(i)+f'+MIN(demand'+('*(1+g)' if i==6 else '')+','+cap+')'
   output.append((outrev,'REV*margin-'+dep,dep+'-'+(dep if i==6 else f'IF({i}==choice,buildcost-granthist*grantfrac,0)'),cap))
 elif n==11:
  title='重组义务与离岗节省';metric='本财年实际兑现的人员成本节省'
  fact('cost25',6941,417);fact('cost24',6943,26)
  P(staff=(rng.randint(1600,2500),'尚待退出的员工数'),wage=(.14,'每名员工每年完整成本，百万美元'),exitmonth=(7,'首财年离岗月份，次月开始节省'),payyear=(1,'2025 计划未清款项的支付年度序号'),oldpay=(2,'2024 计划未清款项的支付年度序号'))
  notes='集团基准预算采用剔除当年重组计提、尚未包含本批离岗节省的正常经营利润率。两项计划均已在估值日前确认；未付金额将按财资日历全额结清，本次不再形成税盾。将结清现金纳入对应显性期 FCFF，桥接表不得再次计入。第二年起按全年节省，正常化年随 g 增长。'
  probe('payyear',1);probe('exitmonth',2)
  for i in range(1,7):
   m=node(f'savings{i}','staff*wage*'+('(12-exitmonth)/12' if i==1 else '(1+g)' if i==6 else '1'))
   output.append((series(i),'REV*margin+'+m,f'-IF({i}==payyear,cost25,0)-IF({i}==oldpay,cost24,0)',m))
 else:raise ValueError(n)
 for i,(rev,eb,ad,m) in enumerate(output,1):
  node(f'rev{i}',rev);node(f'ebit{i}',(eb or 'REV*margin').replace('REV',f'rev{i}'));node(f'adj{i}',ad);node(f'metric{i}',m)
  node(f'taxbase{i}',f'rev{i}*margin' if n==7 else f'ebit{i}')
  node(f'fcf{i}',f'ebit{i}-MAX(taxbase{i},0)*tax+rev{i}*(da-capex)-(rev{i}-'+(base if i==1 else f'rev{i-1}')+f')*nw+adj{i}')
 node('enterprise','+'.join(f'fcf{i}/(1+wacc)**{i}' for i in range(1,6))+'+fcf6/(wacc-g)/(1+wacc)**5')
 node('bridge',bridge);node('equity','enterprise+bridge');node('price','equity/shares')
 if choice:
  for x in (1,2):assert str(x) in support
 return dict(n=n,title=title,doc=doc,year=year,docs=[doc,*extra_docs],facts=facts,ic=inputs,labels=labels,choice=choice,support=support,notes=notes,metric=metric,nodes=nodes,base=base,probes=probes)
