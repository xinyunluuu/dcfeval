import fs from 'node:fs/promises';
import path from 'node:path';
import {Workbook,SpreadsheetFile} from '@oai/artifact-tool';
const [json,dest,mode]=process.argv.slice(2);
const d=JSON.parse(await fs.readFile(json,'utf8'));
const w=Workbook.create();
const sh=Object.fromEntries(['Out','Inputs','Hotel','DCF','Map'].map(n=>[n,w.worksheets.add(n)]));
const val=(s,a,v)=>sh[s].getRange(a).values=[[v]];
const formula=(s,a,v)=>sh[s].getRange(a).formulas=[['='+v]];
const row=(s,n,vals)=>sh[s].getRangeByIndexes(n-1,0,1,vals.length).values=[vals];
const C=i=>String.fromCharCode(65+i);
const header=(s,n,vals)=>{row(s,n,vals);let f=sh[s].getRangeByIndexes(n-1,0,1,vals.length).format;f.fill='#163956';f.font.color='#FFFFFF';f.font.bold=true;};
let mi=2;header('Map',1,['字段','可编辑地址','来源','证据定位']);
const ix={};
function input(k,value,src,loc) {
 const i=Object.keys(ix).length+3;ix[k]='Inputs!$B$'+i;
 row('Inputs',i,[k,value,src,loc]);row('Map',mi++,[k,'Inputs!B'+i,src,loc]);
}
header('Inputs',2,['字段','原始值','来源','证据定位']);
for(const [k,f] of Object.entries(d.facts))input(k,f.value,'K24',f.source);
for(const [k,v] of Object.entries(d.policy))input(k,v,'IC',k);
const records=d.history.filter(r=>r[1]==='Domestic'&&r[2]==='summer'&&r[3]==='direct').sort((a,b)=>a[5]/a[4]-b[5]/b[4]);
const chosen=records[mode==='high'?1:0];
input('rate',chosen[5]/chosen[4],'cohorts',records.map(r=>r[0]).join(' + '));
header('Hotel',2,['财月','名义间夜','停业间夜','已订间夜','开放线索','可售间夜','预计需求','已售间夜','收入 USDm']);
for(let i=0;i<12;i++) {
 const m=d.months[i],n=i+3;
 row('Hotel',n,[m.period,m.gross,m.closed,m.firm,m.leads]);
 ['gross','closed','firm','leads'].forEach((k,j)=>row('Map',mi++,[m.period+'.'+k,'Hotel!'+C(j+1)+n,j<2?'engineering':'bookings',m.period]));
 formula('Hotel','F'+n,'B'+n+'-C'+n);formula('Hotel','G'+n,'D'+n+'+E'+n+'*'+ix.rate);
 formula('Hotel','H'+n,mode==='over'&&i===9?'G'+n:'MIN(F'+n+',G'+n+')');
 formula('Hotel','I'+n,'H'+n+'*'+ix.price+'/1000000');
}
header('DCF',2,['集团排程 · USDm','FY24A','FY25E','FY26E','FY27E','FY28E','FY29E','FY30N']);
['国内酒店收入','其余集团收入','集团收入','EBIT','现金税','折旧摊销','资本开支','经营营运资本','营运资本投入','FCFF','折现因子'].forEach((s,i)=>val('DCF','A'+(i+3),s));
formula('DCF','B3',ix.rooms+'*1000*'+ix.occ+'*'+ix.yield24+'/1000000');
formula('DCF','B4',ix.group+'-B3');formula('DCF','B5','B3+B4');formula('DCF','B10','B5*'+ix.nwc);
for(let j=2;j<=7;j++) {
 const c=C(j),p=C(j-1);
 formula('DCF',c+'3',j===2?'SUM(Hotel!I3:I14)':p+'3*(1+'+(j===7?ix.g:ix.hotel_g)+')');
 formula('DCF',c+'4',p+'4*(1+'+(j===7?ix.g:ix.other_g)+')');formula('DCF',c+'5',c+'3+'+c+'4');
 for(const [n,k] of [[6,'margin'],[8,'da'],[9,'capex'],[10,'nwc']])formula('DCF',c+n,c+'5*'+ix[k]);
 formula('DCF',c+'7','MAX(0,'+c+'6)*'+ix.tax);formula('DCF',c+'11',c+'10-'+p+'10');
 formula('DCF',c+'12',c+'6-'+c+'7+'+c+'8-'+c+'9-'+c+'11');
 formula('DCF',c+'13','1/(1+'+ix.wacc+')^'+(j-1));
}
val('DCF','A16','显性期现金流现值');formula('DCF','B16','SUMPRODUCT(C12:G12,C13:G13)');
val('DCF','A17','终值现值');formula('DCF','B17','H12/('+ix.wacc+'-'+ix.g+')*G13');
val('DCF','A18','经营 EV');formula('DCF','B18','B16+B17');
val('DCF','A19','普通股价值');formula('DCF','B19','B18+'+ix.cash+'+'+ix.invest+'-'+ix.debt1+'-'+ix.debt2+'-'+ix.nci);
header('Out',2,['Disney · FY2024 年末','FY25E','FY26E','FY27E','FY28E','FY29E','FY30N']);
val('Out','A5','集团 FCFF · 百万美元');val('Out','A7','持续经营 EV · 百万美元');val('Out','A8','普通股价值 · 百万美元');val('Out','A9','每股价值 · 美元');val('Out','A12','酒店已售间夜');val('Out','A14','集团收入 · 百万美元');
for(let j=1;j<=6;j++){formula('Out',C(j)+'5','DCF!'+C(j+1)+'12');formula('Out',C(j)+'14','DCF!'+C(j+1)+'5');}
formula('Out','B7','DCF!B18');formula('Out','B8','DCF!B19');formula('Out','B9','B8/'+ix.shares);
header('Out',11,['FY25 财月',...d.months.map(m=>m.period)]);for(let j=1;j<=12;j++)formula('Out',C(j)+'12','Hotel!H'+(j+2));
for(const [n,s] of Object.entries(sh)){
 s.getRange('A:A').format.columnWidth=185;s.getRange('B:M').format.columnWidth=94;
 if(n==='Inputs'||n==='Map')s.getRange('D:D').format.columnWidth=440;
 if(n==='Hotel')s.getRange('B3:I14').setNumberFormat('#,##0.00');
 if(n==='DCF')s.getRange('B3:H19').setNumberFormat('#,##0.00');
}
sh.Out.getRange('B5:M14').setNumberFormat('#,##0.00');sh.Out.getRange('B9').setNumberFormat('0.000000');
sh.Inputs.getRange('B3:B30').format.font.color='#174EAC';sh.Hotel.getRange('B3:E14').format.font.color='#174EAC';
await (await SpreadsheetFile.exportXlsx(w)).save(dest);
