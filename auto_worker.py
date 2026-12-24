import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from reference_host import build
build(json.loads(Path(sys.argv[-1]).read_text()))
