"""Grade an Intel submission through its public Out and Map interfaces."""
from collections import defaultdict
from datetime import date, datetime
from io import BytesIO
import json
import math
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import unicodedata
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.cell import range_boundaries, get_column_letter

ROOT = Path(__file__).resolve().parent
LOG = Path("/logs/verifier")
EXPECTED = json.loads((ROOT / "expected.json").read_text())
MARGIN = "持续经营EBITDA占收入:2028"
SCENARIOS = {
    "base": {}, "H1": {"IC08": 2}, "H2": {"IC07": 0}, "H3": {"IC04": .105},
    "H4": {"IC05": 0}, "H5": {MARGIN: .24},
    "H6": {"IC08": 2, "IC07": 7200 + (500/1.08 - 500/1.08**2)/.48},
    "H7": {"IC01": 1350}, "H8": {MARGIN: .12}, "S1": {"stake": .47},
    "S2": {"face": 608}, "S3": {"current": 427}, "S4": {"noncurrent": 137},
    "S5": {"IC09": 0}, "S6": {"sales": 53103}, "shares": {"shares": 5000},
}
# Each location is a disclosure region and the source clause that identifies its field.
FY = "2025-12-27"
ANNUAL = {"fy2025", "2025", FY}
CURRENT = "other accrued liabilities"
NONCURRENT = "other long-term liabilities"
FACE = "$500 million in deferred cash proceeds payable to us no later than december 31, 2027"
STAKE = "as of december 27, 2025, the carrying value of our non-marketable equity investment in altera was $3.2 billion and our ownership interest was 48%"
COST_SENTENCE = "$327 million and $97 million within other accrued liabilities and other long-term liabilities, respectively, for amounts payable to slp for separation and employee-related costs that have not yet been paid"
MD = r"(?:md\s*&\s*a|management.s discussion and analysis)"
NOTE = r"(?:notes?|附注)\s*"
SEC = {
    "stake": (.48, {"K25": NOTE+"9\\b"}, {FY}, [STAKE]),
    "face": (500, {"K25": NOTE+"10\\b|"+MD,"Q3": NOTE+"9\\b|"+MD}, {FY,"2025-09-12","2025-09-27"}, [FACE]),
    "current": (327, {"K25": NOTE+"10\\b|"+MD}, {FY}, [COST_SENTENCE]),
    "noncurrent": (97, {"K25": NOTE+"10\\b|"+MD}, {FY}, [COST_SENTENCE]),
    "sales": (52853, {"K25": r"consolidated (?:statements|results) of operations|"+NOTE+"3\\b|"+MD}, ANNUAL, ["net revenue","total net revenue","revenue"]),
    "shares": (4994, {"K25": r"consolidated balance sheets"}, {FY}, ["common stock and capital in excess of par value, 4,994 issued and outstanding"]),
}
IC = {"IC01":1100,"IC04":.095,"IC05":.025,"IC07":7200,"IC08":1,"IC09":.08}

def norm(x):
    return " ".join(unicodedata.normalize("NFKC", str(x)).lower().replace("’","'").split())

def value_matches(value, want, tolerance=1e-8):
    return type(value) in (int, float) and math.isfinite(value) and abs(value-want)<=tolerance

def source_match(key, source, location, when, value):
    want, regions, dates, clauses = SEC[key]
    if source not in regions or when not in dates or not value_matches(value,want):
        return False
    if key=="face" and ((source=="Q3" and when==FY) or (source=="K25" and when=="2025-09-27")):
        return False
    match=re.search(regions[source],location)
    if not match:
        return False
    quote=re.sub(r"(?:p(?:age)?\.?\s*\d+|第\s*\d+\s*页)","",location[match.end():]).strip(" .,;:|-·—")
    if not quote or not any(quote in clause for clause in clauses):
        return False
    if key=="face":
        paid="$500 million in deferred cash proceeds also received within the third quarter of 2025"
        return quote not in paid
    if key in ("current","noncurrent"):
        return (CURRENT if key=="current" else NONCURRENT) in quote or str(want) in quote
    return True

def inputs(book):
    matches=defaultdict(set)
    if "Map" not in book:
        return {}
    for source,loc,period,address in book["Map"].iter_rows(min_row=2,max_col=4,values_only=True):
        if not isinstance(address,str) or "!" not in address:
            continue
        sheet,ref=address.rsplit("!",1)
        sheet=sheet.strip("'").replace("''","'")
        if sheet not in book: continue
        try: left,top,right,bottom=range_boundaries(ref.replace("$","").upper())
        except ValueError: continue
        if None in (left,top,right,bottom) or top!=bottom or right-left>100 or right<left: continue
        when=period.strftime("%Y-%m-%d") if isinstance(period,(date,datetime)) else norm(period)
        source=str(source).strip().upper()
        span=re.fullmatch(r"(\d{4})\.\.(\d{4})",when)
        if right!=left and not (source=="PLAN" and span and int(span[2])-int(span[1])==right-left): continue
        for column in range(left,right+1):
            cell=book[sheet].cell(top,column)
            keys=[]
            if source=="IC" and str(loc).strip() in IC and when=="预算" and value_matches(cell.value,IC[str(loc).strip()]):
                keys=[str(loc).strip()]
            elif source=="PLAN":
                year=str(int(span[1])+column-left) if span else when
                if f"{loc}:{year}"==MARGIN and value_matches(cell.value,.25):keys=[MARGIN]
            elif source in ("K25","Q3"):
                keys=[key for key in SEC if source_match(key,source,norm(loc),when,cell.value)]
            for key in keys:matches[key].add((sheet,cell.coordinate))
    return {key:next(iter(locations)) for key,locations in matches.items() if len(locations)==1}

def grade(raw,work):
    original=load_workbook(BytesIO(raw))
    binding=inputs(original)
    checks={}
    def add(name,points,errors):
        checks[name]={"score":0 if errors else points,"possible":points,"failures":errors}
    for key in ("stake","face","current","noncurrent","sales"):
        add("source_"+key,3,[] if key in binding else [{"error":"missing_or_ambiguous_source","field":key}])
    outputs=work/"results"; outputs.mkdir()
    files=[]
    for name,edits in SCENARIOS.items():
        points=12 if name=="base" else (3 if name.startswith("H") else 7)
        missing=sorted(set(edits)-set(binding))
        if missing:
            add(name,points,[{"error":"missing_or_ambiguous_input","fields":missing}]);continue
        book=load_workbook(BytesIO(raw))
        for key,val in edits.items():
            sheet,addr=binding[key];book[sheet][addr]=val
        path=work/(name+".xlsx");book.save(path);files.append(path)
    subprocess.run(["soffice","-env:UserInstallation="+(work/"profile").as_uri(),"--headless","--convert-to","xlsx:Calc MS Excel 2007 XML","--outdir",str(outputs),*map(str,files)],check=True,timeout=300)
    for path in files:
        name=path.stem; values=load_workbook(outputs/path.name,data_only=True)
        issues=[]
        for addr,want in EXPECTED[name].items():
            cell=values["Out"][addr] if "Out" in values else None
            value=cell.value if cell is not None else None
            if name=="base" and ("Out" not in original or original["Out"][addr].data_type!="f"):
                issues.append({"cell":addr,"error":"formula_required"})
            if not value_matches(value,want,1e-6 if addr=="B32" else 1e-4):
                issues.append({"cell":addr,"actual":value,"expected":want,"error":"value_mismatch"})
        add(name,12 if name=="base" else (3 if name.startswith("H") else 7),issues)
    return checks

def main():
    path=Path("/app/output.xlsx")
    try:
        raw=path.read_bytes()
        with TemporaryDirectory() as folder:
            checks=grade(raw,Path(folder))
    except (FileNotFoundError,BadZipFile) as exc:
        if path.exists() and not isinstance(exc,BadZipFile):raise
        checks={"submission":{"score":0,"possible":100,"failures":[{"error":"missing_or_invalid_submission"}]}}
    score=sum(check["score"] for check in checks.values())
    assert sum(check["possible"] for check in checks.values())==100
    reward=int(score==100)
    (LOG/"scorecard.json").write_text(json.dumps({"score":score,"reward":reward,"checks":checks},ensure_ascii=False,indent=2))
    (LOG/"reward.txt").write_text(str(reward)+"\n")

if __name__=="__main__":
    main()
