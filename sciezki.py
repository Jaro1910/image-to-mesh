"""Ścieżki programu w jednym miejscu (autor 27.11.2026: „każdą ścieżkę da się zmienić w UI”).

Wartości: configs/sciezki.json (zapisywany z UI: Ustawienia → Ścieżki); brak wpisu = wartość domyślna z OPISY. Ścieżka względna
liczy się od katalogu programu (tego pliku). Tylko biblioteka standardowa – moduł importują UI, skrypty w różnych środowiskach
Pythona i Blender:

    import sys; from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[N]))      # N = ile poziomów do katalogu programu
    from sciezki import sciezka
    BLENDER = sciezka("blender")

Zmienna środowiskowa SCIEZKA_<KLUCZ> (np. SCIEZKA_BLENDER) ma pierwszeństwo – do jednorazowych przebiegów.
"""
import json
import os
from pathlib import Path

CODE = Path(__file__).resolve().parent
PLIK = CODE / "configs" / "sciezki.json"

# klucz: (grupa, rodzaj [plik | folder], wartość domyślna, opis)
OPISY = {
    # narzędzia
    "blender": ("Narzędzia", "plik", "tools/blender/blender", "Blender (plik wykonywalny) – clean, szkielet, eksport, podglądy"),
    "python_trellis": ("Narzędzia", "plik", "envs/trellis2/bin/python", "Python środowiska głównego (TRELLIS.2, Qwen-klient, OpenCV, SegFormer, RMBG)"),
    "python_mediapipe": ("Narzędzia", "plik", "envs/mediapipe/bin/python", "Python ze środowiskiem MediaPipe (twarz, dłonie)"),
    "python_comfyui": ("Narzędzia", "plik", "", "Python ComfyUI (RealESRGAN, wypełnianie tła, SeedVR2)"),
    "comfyui": ("Narzędzia", "folder", "", "Folder ComfyUI (węzły SeedVR2 do upscale)"),
    "qwen_usluga": ("Narzędzia", "plik", "qwen_serwer/qwen21_usluga.py", "Skrypt usługi Qwen-Image 2.1 (serwer generowania)"),
    "unreal_editor": ("Narzędzia", "plik", "", "Unreal Editor (Cmd) – test importu i import do projektu"),
    # repozytoria modeli
    "repo_trellis": ("Repozytoria", "folder", "repos/TRELLIS.2", "Kod TRELLIS.2"),
    "repo_skintokens": ("Repozytoria", "folder", "repos/SkinTokens", "Kod SkinTokens (szkielet i wagi)"),
    # wagi modeli
    "wagi_qwen": ("Wagi modeli", "folder", "", "Qwen-Image 2.1"),
    "wagi_trellis": ("Wagi modeli", "folder", "tools/weights/trellis2/TRELLIS.2-4B", "TRELLIS.2-4B"),
    "wagi_tlo": ("Wagi modeli", "folder", "tools/weights/trellis2/BiRefNet", "Model wycinania tła, karta 8 – BiRefNet (MIT, domyślnie); działa też RMBG-2.0 (licencja niekomercyjna)"),
    "wagi_esrgan": ("Wagi modeli", "plik", "tools/weights/RealESRGAN_x4plus.safetensors", "RealESRGAN x4 (powiększanie profili)"),
    "wagi_segformer": ("Wagi modeli", "folder", "tools/segformer_b2_clothes", "SegFormer B2 clothes (kolory po materiałach)"),
    "wagi_mediapipe_twarz": ("Wagi modeli", "plik", "tools/mediapipe/face_landmarker.task", "MediaPipe Face Landmarker (twarz po nosie)"),
    "wagi_mediapipe_dlonie": ("Wagi modeli", "plik", "tools/mediapipe/hand_landmarker.task", "MediaPipe Hand Landmarker"),
    "hf_cache": ("Wagi modeli", "folder", "tools/weights/hf", "Cache Hugging Face (Kimodo i inne modele pobierane przez HF)"),
    # robocze
    "tmp": ("Robocze", "folder", "/tmp/pipeline3d", "Pliki tymczasowe zadań"),
    "triton_cache": ("Robocze", "folder", "tools/weights/cache/triton", "Cache skompilowanych jąder GPU (Triton)"),
    "output_domyslny": ("Robocze", "folder", "", "Folder output dla skryptów uruchamianych poza UI (UI używa folderu z górnego paska)"),
    # dane projektu (każdy projekt może mieć własne pliki)
    "tabela_wzrostu": ("Dane projektu", "plik", "configs/wzrost_postaci.json", "Tabela wzrostów postaci {ID: metry} – eksport, tekstury, Unreal"),
    "moduly": ("Dane projektu", "plik", "configs/moduly.json", "Definicje modułów budowlanych (normalizacja w karcie 3, kategoria module)"),
    "szablon_postaci": ("Dane projektu", "plik", "pipeline_postacie/prompty_opisane.json", "Szablon promptu arkusza postaci (karta 1 – „wczytaj szablon”)"),
    # Unreal / gra (karta 7)
    "unreal_projekt_test": ("Unreal i gra", "plik", "", "Projekt testowy Unreala (.uproject) – test importu"),
    "unreal_projekt_gry": ("Unreal i gra", "plik", "", "Projekt gry (.uproject) – import"),
    "folder_gry": ("Unreal i gra", "folder", "", "Folder gry (kopia gotowych assetów)"),
}


def _wpisy() -> dict:
    try:
        return json.loads(PLIK.read_text())
    except (OSError, ValueError):
        return {}


def sciezka(klucz: str, wymagana: bool = False) -> Path | None:
    """Ścieżka bezwzględna dla klucza (None, gdy pusta). wymagana=True: brak wartości -> RuntimeError z podpowiedzią."""
    if klucz not in OPISY:
        raise KeyError(f"nieznany klucz ścieżki: {klucz}")
    w = os.environ.get("SCIEZKA_" + klucz.upper()) or _wpisy().get(klucz)
    if w is None:
        w = OPISY[klucz][2]
    if not w:
        if wymagana:
            raise RuntimeError(f"brak ścieżki „{klucz}” ({OPISY[klucz][3]}) – ustaw w UI: ⚙ Ścieżki")
        return None
    p = Path(os.path.expanduser(str(w)))
    return p if p.is_absolute() else CODE / p


def wszystkie() -> list[dict]:
    """Dla UI: klucz, grupa, rodzaj, opis, wartość zapisana, domyślna, ścieżka bezwzględna, czy istnieje."""
    zap = _wpisy(); wyn = []
    for k, (gr, rodz, dom, opis) in OPISY.items():
        p = sciezka(k)
        wyn.append({"klucz": k, "grupa": gr, "rodzaj": rodz, "opis": opis, "wartosc": zap.get(k, dom), "domyslna": dom,
                    "zmieniona": k in zap and zap[k] != dom, "pelna": str(p) if p else "",
                    "istnieje": bool(p and (p.is_file() if rodz == "plik" else p.is_dir()))})
    return wyn


def zapisz(zmiany: dict) -> None:
    """zmiany: {klucz: wartość}; wartość równa domyślnej albo None usuwa wpis (wraca domyślna)."""
    d = _wpisy()
    for k, v in zmiany.items():
        if k not in OPISY:
            raise KeyError(f"nieznany klucz ścieżki: {k}")
        if v is None or str(v).strip() == OPISY[k][2]:
            d.pop(k, None)
        else:
            d[k] = str(v).strip()
    PLIK.parent.mkdir(parents=True, exist_ok=True)
    PLIK.write_text(json.dumps(dict(sorted(d.items())), ensure_ascii=False, indent=1))
