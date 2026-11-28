"""Profile postaci (Qwen edit) dla dowolnej listy: pipeline_postacie/kolejka.py bez zmian, wykonany z podmienionymi IDS / WIDOKI /
ZATWIERDZONE (pusta – lista z 1.11 nie blokuje) / SEED. Kolejność: rendery nowych brył -> referencja.py -> Qwen + kontrola kierunku.
    python profile_kolejka.py --widoki profil_lewy,profil_prawy --seed 42 [--tylko_rendery] ID ...   Ostatnia linia: KONIEC_PROFILI"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import subprocess
import sys

C = str(KOD_PROGRAMU); KOL = f"{C}/pipeline_postacie/kolejka.py"
a = sys.argv[1:]; WID = tuple(a[a.index("--widoki") + 1].split(",")) if "--widoki" in a else ("profil_lewy", "profil_prawy")
SEED = int(a[a.index("--seed") + 1]) if "--seed" in a else 42; TYLKO_R = "--tylko_rendery" in a
_wart = {a[i + 1] for i, x in enumerate(a) if x in ("--widoki", "--seed") and i + 1 < len(a)}
IDS = [x for x in a if not x.startswith("--") and x not in _wart]          # dowolne ID (także postacie z kart programu)
src = open(KOL).read(); i = src.index('log(f"postaci:'); glowa, ogon = src[:i], src[i:]
for tylko_rendery in ((True,) if TYLKO_R else (True, False)):
    sys.argv = [KOL, "--profile", "--seed", str(SEED), *IDS]
    ns = {"__name__": "__main__", "__file__": KOL}
    exec(compile(glowa, KOL, "exec"), ns)
    ns.update(IDS=IDS, WIDOKI=WID, ZATWIERDZONE=set(), SEED=SEED, TYLKO_RENDEROW=tylko_rendery, TYLKO_RENDERY=tylko_rendery)
    _iou, _dop, _np, _cv2 = ns["iou"], ns["dopasowanie"], ns["np"], ns["cv2"]

    def _wyrownaj(a, b):
        """Qwen nie trzyma położenia postaci w kadrze (przesunięcia 60–90 px przy wąskich profilach) – przed porównaniem
        środek ramki sylwetki a przesunięty na środek ramki sylwetki b (3.11.2026). Tekstura i tak rejestruje profil do bryły."""
        ma, mb = ns["maska"](a), ns["maska"](b)
        if not ma.any() or not mb.any():
            return a
        ya, xa = _np.where(ma); yb, xb = _np.where(mb)
        dx = (xb.min() + xb.max()) / 2 - (xa.min() + xa.max()) / 2; dy = (yb.min() + yb.max()) / 2 - (ya.min() + ya.max()) / 2
        return _cv2.warpAffine(a, _np.float32([[1, 0, dx], [0, 1, dy]]), (a.shape[1], a.shape[0]), borderValue=(255, 255, 255))
    ns["iou"] = lambda a, b: _iou(_wyrownaj(a, b), b)
    ns["dopasowanie"] = lambda a, b: _dop(_wyrownaj(a, b), b)
    try:
        exec(compile(ogon, KOL, "exec"), ns)
    except SystemExit:
        pass
    if tylko_rendery:
        subprocess.run([sys.executable, f"{C}/pipeline_postacie/referencja.py", *IDS], check=False)
print("KONIEC_PROFILI", flush=True)
