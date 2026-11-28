# Pipeline postaci: grafiki Qwen -> tekstura na bryle

Działające skrypty z 2.11.2026. Wejście: zaakceptowane/<ID>/ w folderze roboczym.

0. trellis_bryly.py ID ...: bryły na RTX 3090, 1536_cascade, przy niepowodzeniu 1024_cascade.
1. kolejka.py [--rendery] [--profile] [--seed N] ID ...: rendery bryły (render_widoki.py) i Qwen edit, ze sprawdzeniem kierunku.
2. referencja.py ID ...: sklejka przód + tył z czystym tłem, referencja dla Qwena (uruchomić przed generowaniem).
3. przebieg_postaci.py ID [--bez_gory] [--bez_upscale] [--kolor] [--gora plik] [--profil_prawy plik] [--wyjscie folder]:
   bryła we wzroście i wzorce (bryla_wzrost.py) -> upscale_seedvr2.py (SeedVR2 7B sharp przez ComfyUI, x4 z odtwarzaniem szczegółów; od 3.11.2026 zamiast RealESRGAN upscale.py; pomijany przez --bez_upscale) -> wypelnij.py -> nos_bryly.py
   -> kolor_material.py (tylko --kolor) -> dopasuj_boki.py (rejestruj_widok.py, dociagnij_do_bryly.py)
   -> krok3_przod_tyl.py (twarz po punktach z bryły i zdjęcia) -> maska_twarzy.py -> tekstura_tlo.py (tekstura_postaci.py, tekstura_warstwy.py) -> podglad_tekstury.py

Warstwy: TRELLIS -> profile -> tył -> przód. Widok z góry i z dołu pominięte decyzją autora (2.11.2026).

Otwarte: kolor_material.py liczy jedną korektę z próbki materiału (autor: próbki globalne odrzucone, poprawka do zrobienia); upscale (SeedVR2) wzmacnia wady wejścia – spękania z Qwena robią się wyraźną „łuską”, więc wejście musi być czyste; twarz NPC-GL-01 wycieka na chustę; wypalenie przypisuje warstwy po wierzchołkach.

Środowiska: envs/trellis2 (OpenCV < 5, bez MediaPipe), envs/mediapipe (krok3_przod_tyl.py, maska_twarzy.py).
