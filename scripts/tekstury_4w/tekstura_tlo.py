# Tekstura z 4 widoków bez okna Blendera (nie zajmuje karty z ekranami – można równolegle z Qwenem / TRELLIS; wypalanie na CPU).
#     CUDA_VISIBLE_DEVICES=2 tools/blender/blender -b --factory-startup --python scripts/tekstury_4w/tekstura_tlo.py -- <id>
# Wynik jak tekstura_postaci.py: <output>/05_tekstury/4widoki/<id>/<id>_tekstura.glb + _tekstura_4k.png; na stdout „@@ {json}”.
import json
import sys
from pathlib import Path

P = Path(__file__).resolve().parent / "tekstura_postaci.py"
ns = {"ID": sys.argv[sys.argv.index("--") + 1]}
exec(compile(P.read_text(), str(P), "exec"), ns)
print("@@ " + json.dumps(ns["WYNIK"], ensure_ascii=False), flush=True)
