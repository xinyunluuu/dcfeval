import fs from 'node:fs/promises';
import {Workbook,SpreadsheetFile} from '@oai/artifact-tool';
for(const dir of process.argv.slice(2)){
 const d=JSON.parse(await fs.readFile(dir+'/tests/truth.json','utf8')); const w=Workbook.create();
 const sh=Object.fromEntries(['Out','Inputs','Model','Map'].map(s=>[s,w.worksheets.add(s)]));const addr={};
 const row=(s,i,a)=>sh[s].getRangeByIndexes(i-1,0,1,a.length).values=[a];
 const cell=(s,a,v)=>sh[s].getRange(a).formulas=[['='+v]];
 row('Inputs',1,['历史披露 / 模拟预算','数值','定位']);row('Map',1,['来源','位置','地址','选择依据']);row('Model',1,['估值底稿','公式']);
 let i=2;
 for(const [k,f] of Object.entries(d.facts)){
  addr[k]='Inputs!$B$'+i;row('Inputs',i,[k,f.num*f.scale,f.doc+':L'+f.line]);
  row('Map',i,[f.doc,'L'+f.line,'Inputs!B'+i,'']);i++;
 }
 for(const [k,v] of Object.entries(d.ic)){
  addr[k]='Inputs!$B$'+i;row('Inputs',i,[k,v,d.labels[k]]);
  const evidence=k===d.choice?(d.bounded_choice?.citations.join(' ')??d.support_refs[String(v)][0]):'';
  row('Map',i,[d.input_sources?.[k]??'IC',k,'Inputs!B'+i,evidence]);i++;
 }
 i=2;
 for(const [k,expr] of d.nodes){
  const s=expr.replace(/[A-Za-z_][A-Za-z_0-9]*/g,t=>addr[t]??t).replaceAll('**','^').replaceAll('==','=');
  row('Model',i,[k]);cell('Model','B'+i,s);addr[k]='Model!$B$'+i;i++;
 }
 row('Out',2,[d.title,...Array.from({length:6},(_,j)=>'FY'+(d.year+j+1))]);
 for(const [r,key,label] of [[5,'fcf','FCFF'],[12,'rev','集团收入'],[13,'ebit','EBIT'],[14,'adj','专项现金调整'],[15,'metric',d.metric],...(d.extra_outputs??[])]){
  row('Out',r,[label]);for(let j=1;j<=6;j++)cell('Out',String.fromCharCode(65+j)+r,addr[key+j]);
 }
 for(const [r,k] of [[7,'enterprise'],[8,'equity'],[9,'price']]){row('Out',r,[k]);cell('Out','B'+r,addr[k]);}
 for(const s of Object.values(sh)){s.getRange('A:A').format.columnWidth=32;s.getRange('B:G').format.columnWidth=17;s.getRange('A1:G1').format.font.bold=true;}
 sh.Inputs.getRange('C:C').format.columnWidth=70;sh.Map.getRange('D:D').format.columnWidth=38;sh.Out.getRange('B5:G'+Math.max(15,...(d.extra_outputs??[]).map(([r])=>r))).setNumberFormat('#,##0.0000');sh.Out.getRange('A2:G2').format.fill='#193958';sh.Out.getRange('A2:G2').format.font.color='#FFFFFF';
 await(await SpreadsheetFile.exportXlsx(w)).save(dir+'/solution/reference.xlsx');
}
