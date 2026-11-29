import fs from 'node:fs/promises';
import { FileBlob, SpreadsheetFile } from '@oai/artifact-tool';
const [base, manifest] = process.argv.slice(2);
const jobs = JSON.parse(await fs.readFile(manifest,'utf8'));
for(const job of jobs){
  const book = await SpreadsheetFile.importXlsx(await FileBlob.load(base));
  for(const [address,value] of Object.entries(job.cells)){
    const [sheet,cell]=address.split('!');
    book.worksheets.getItem(sheet).getRange(cell).values=[[value]];
  }
  const sheet=book.worksheets.add('Revision');
  sheet.getRange('A1:B4').values=[['修订记录','结论'],['处理',job.decision],['采信记录',job.ids.join(',')],['待补证据',job.gap]];
  sheet.getRange('A:B').format.columnWidth=32;
  await (await SpreadsheetFile.exportXlsx(book)).save(job.output);
}
