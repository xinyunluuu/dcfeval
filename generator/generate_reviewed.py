"""Create a fresh v3 batch without editing the archived task set or the published job."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
from reviewed_release import G,stage

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed',type=int,required=True)
    parser.add_argument('--output',type=Path,required=True)
    options=parser.parse_args()
    out=options.output.resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit('Use a fresh output directory; existing results are preserved.')
    with TemporaryDirectory() as temp:
        subprocess.run([sys.executable,G/'build.py','--seed',str(options.seed),'--output-root',temp],check=True)
        stage(Path(temp)/'DCFEval',options.seed,out)
if __name__=='__main__':main()
