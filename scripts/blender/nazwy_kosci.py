"""Automatyczne nazwanie kości (szkielet SkinTokens) – bez LLM, z geometrii pozy spoczynkowej.

- `nazwij` – człowiek, nazwy SOMA z Kimodo (postać patrzy w -Y, jej lewa strona to +X):
  korzeń z >=3 gałęziami = biodra; gałąź w górę = kręgosłup do rozgałęzienia (klatka); z klatki w górę = szyja/głowa,
  na boki = ręce (bark, ramię, przedramię, dłoń); z bioder w dół = nogi (udo, goleń, stopa, palce).
  Kości, których reguły nie obejmują (palce dłoni, fałdy ubrania), zostają z oryginalną nazwą.
- `nazwij_zwierze` – czworonóg, `nazwij_ptak` – ptak w locie (Wing*, Leg*, Tail*), `nazwij_ryba` – ryba (Spine*, Fin*).
- `napraw_zwierze` – końce kości po nazwaniu; `dodaj_root` – kość Root w (0,0,0) nad dotychczasowym korzeniem (Unreal).
"""

import math

WYMAGANE = {"Hips", "Spine1", "Chest", "Head", "LeftArm", "LeftForeArm", "LeftHand", "RightArm", "RightForeArm",
            "RightHand", "LeftLeg", "LeftShin", "LeftFoot", "RightLeg", "RightShin", "RightFoot"}


def nazwij(arm, zmien=True) -> dict:
    """Zwraca {stara_nazwa: nowa_nazwa}; przy zmien=True od razu zmienia nazwy (grupy wierzchołków idą za kośćmi).
    Rzuca ValueError, gdy szkielet nie wygląda na humanoidalny."""
    mw = arm.matrix_world

    def glowa(b):
        return mw @ b.head_local

    def lancuch(b):
        r = [b]
        while len(r[-1].children) == 1:
            r.append(r[-1].children[0])
        return r

    def strona(b):
        return "Left" if glowa(b).x > 0 else "Right"

    korzenie = [b for b in arm.data.bones if b.parent is None]
    if len(korzenie) != 1 or len(korzenie[0].children) < 3:
        raise ValueError("szkielet nie wygląda na humanoidalny: korzeń powinien mieć co najmniej 3 gałęzie")
    korzen = korzenie[0]
    mapa = {korzen.name: "Hips"}
    z0 = glowa(korzen).z
    # porównujemy po nazwach – bpy tworzy nowy obiekt Pythona przy każdym odczycie kości
    gora = max(korzen.children, key=lambda c: glowa(lancuch(c)[-1]).z)
    nogi = [c for c in korzen.children if c.name != gora.name and glowa(lancuch(c)[-1]).z < z0]
    kregoslup = lancuch(gora)
    klatka = kregoslup[-1]
    for b, n in zip(kregoslup[:-1], ["Spine1", "Spine2"]):
        mapa[b.name] = n
    mapa[klatka.name] = "Chest"
    if not klatka.children:
        raise ValueError("kręgosłup kończy się bez rozgałęzienia – brak szyi i rąk")
    szyja = max(klatka.children, key=lambda c: glowa(lancuch(c)[-1]).z - abs(glowa(c).x))
    ch = lancuch(szyja)
    for b, n in zip(ch, ["Neck1", "Head"] if len(ch) <= 2 else ["Neck1", "Neck2", "Head"]):
        mapa[b.name] = n
    for r in [c for c in klatka.children if c.name != szyja.name]:
        ch = lancuch(r)
        nazwy = ["Shoulder", "Arm", "ForeArm", "Hand"]
        if len(ch) >= 4:
            ch = ch[-4:]
        else:
            nazwy = nazwy[-len(ch):]
        for b, n in zip(ch, nazwy):
            mapa[b.name] = strona(r) + n
    def najnizej(b):                     # najniższy punkt poddrzewa (stopa schodzi do ziemi, fałdy sukni nie)
        return min([glowa(b).z, (mw @ b.tail_local).z] + [najnizej(d) for d in b.children])

    def lancuch_w_dol(b):                # noga: przy rozwidleniu (stopa + kość ubrania) idziemy gałęzią najniżej
        r = [b]
        while r[-1].children and len(r) < 4:
            r.append(min(r[-1].children, key=najnizej))
        return r

    for c in nogi:
        for b, n in zip(lancuch_w_dol(c), ["Leg", "Shin", "Foot", "ToeBase"]):
            mapa[b.name] = strona(c) + n
    brak = WYMAGANE - set(mapa.values())
    if brak:
        raise ValueError(f"nie rozpoznano kości: {sorted(brak)}")
    if len(set(mapa.values())) != len(mapa):
        raise ValueError("dwie kości dostały tę samą nazwę – szkielet nietypowy")
    if zmien:
        for stara, nowa in mapa.items():
            arm.data.bones[stara].name = nowa
    return mapa


PALCE = ("Index", "Middle", "Ring", "Pinky")


def nazwij_palce(arm, zmien=True) -> tuple[dict, list[str]]:
    """Palce dłoni człowieka (28.11.2026): łańcuchy kości-dzieci LeftHand / RightHand -> nazwy SOMA z Kimodo
    (LeftHandThumb1…3, LeftHandIndex1…, LeftHandMiddle1…, LeftHandRing1…, LeftHandPinky1…). SkinTokens robi kości palców,
    ale bez nazw (bone_N / Kosc_N), więc ruch ich nie obejmował i dłonie zostawały rozczapierzone jak na arkuszu.
    Kciuk = łańcuch zaczynający się najbliżej nadgarstka (wzdłuż kości dłoni); pozostałe – kolejno od najbliższego kciukowi.
    Kości już nazwane palcami są pomijane. Zwraca ({stara: nowa}, uwagi)."""
    mw = arm.matrix_world; mapa = {}; uwagi = []
    for strona in ("Left", "Right"):
        h = arm.data.bones.get(strona + "Hand")
        if h is None:
            uwagi.append(f"brak kości {strona}Hand"); continue
        o = mw @ h.head_local; os_ = (mw @ h.tail_local) - o
        if os_.length < 1e-6:
            continue
        os_.normalize()
        lancuchy = []
        for c in h.children:
            if any(f in c.name for f in ("Thumb",) + PALCE):
                continue
            ch = [c]
            while len(ch[-1].children) == 1:
                ch.append(ch[-1].children[0])
            lancuchy.append(ch)
        if len(lancuchy) < 2:
            if lancuchy:
                uwagi.append(f"{strona}: tylko {len(lancuchy)} łańcuch palców – bez nazw")
            continue
        wzdluz = [((mw @ ch[0].head_local) - o).dot(os_) for ch in lancuchy]
        kciuk = lancuchy[min(range(len(lancuchy)), key=lambda i: wzdluz[i])]
        b0 = mw @ kciuk[0].head_local
        reszta = sorted((ch for ch in lancuchy if ch is not kciuk), key=lambda ch: ((mw @ ch[0].head_local) - b0).length)
        if len(reszta) > 4:
            uwagi.append(f"{strona}: {len(reszta) + 1} łańcuchów w dłoni – nazwane 5 najbliższych"); reszta = reszta[:4]
        if len(reszta) < 4:
            uwagi.append(f"{strona}: {len(reszta) + 1} palców (brak {', '.join(PALCE[len(reszta):])})")
        for ch, palec in [(kciuk, "Thumb")] + list(zip(reszta, PALCE)):
            for k, b in enumerate(ch, 1):
                mapa[b.name] = f"{strona}Hand{palec}{k}"
    if zmien:
        for stara, nowa in mapa.items():
            arm.data.bones[stara].name = nowa
    return mapa, uwagi


def nazwij_zwierze(arm, ziemia: float, wysokosc: float, zmien=True) -> tuple[dict, list[str]]:
    """Czworonóg: {stara_nazwa: nowa_nazwa} + lista uwag o jakości szkieletu. Bez LLM, z geometrii spoczynku.

    Nazwy w konwencji Blendera (.L/.R – działa odbicie lustrzane pozy): Hips, Spine1…, Neck1…, Head, Tail1…,
    FrontLeg1.L … FrontFoot.L, RearLeg1.R … RearFoot.R; kości dodatkowe (uszy, poroże, szczęka) – nazwa rodzica + _x.
    Stopy = końcowe kości przy ziemi (palce jednej stopy liczą się raz, nogi mogą wychodzić ze wspólnej kości miednicy;
    ogon przy ziemi nie jest stopą, bo leży na osi ciała). Głowa = najdalej wysunięty koniec pozostałych gałęzi.
    Oś ciała z rzutu kości z góry – model może stać wzdłuż X lub Y; przód i lewo wynikają z położenia głowy.
    Rzuca ValueError, gdy nie widać nóg albo głowy."""
    mw = arm.matrix_world
    kosci = list(arm.data.bones)
    glowa = {b.name: mw @ b.head_local for b in kosci}
    koniec = {b.name: mw @ b.tail_local for b in kosci}
    rodzic = {b.name: b.parent.name if b.parent else None for b in kosci}
    dzieci = {b.name: [c.name for c in b.children] for b in kosci}
    korzenie = [b.name for b in kosci if b.parent is None]
    if len(korzenie) != 1:
        raise ValueError("szkielet ma kilka korzeni")
    korzen = korzenie[0]
    przy_ziemi = ziemia + 0.15 * wysokosc

    def sciezka(n):                     # od korzenia do kości n
        r = [n]
        while rodzic[r[-1]]:
            r.append(rodzic[r[-1]])
        return r[::-1]

    def najnizszy(n):                   # najniższy koniec w poddrzewie
        return min([koniec[n].z] + [najnizszy(c) for c in dzieci[n]])

    liscie = [b.name for b in kosci if not dzieci[b.name]]
    gorne = [n for n in liscie if koniec[n].z > przy_ziemi]
    if not gorne:
        raise ValueError("nie widać głowy – wszystkie gałęzie schodzą do ziemi")
    cx = sum(glowa[n].x for n in glowa) / len(glowa)
    cy = sum(glowa[n].y for n in glowa) / len(glowa)
    sxx = sum((glowa[n].x - cx) ** 2 for n in glowa)
    syy = sum((glowa[n].y - cy) ** 2 for n in glowa)
    sxy = sum((glowa[n].x - cx) * (glowa[n].y - cy) for n in glowa)
    kat = 0.5 * math.atan2(2 * sxy, sxx - syy)           # główny kierunek kości w rzucie z góry
    ox, oy = math.cos(kat), math.sin(kat)
    # głowa: koniec najdalej od środka wzdłuż osi ciała, wyżej niż połowa wysokości (ogon zwykle niżej)
    wysokie = [n for n in gorne if koniec[n].z > ziemia + 0.5 * wysokosc] or gorne
    leb = max(wysokie, key=lambda n: abs((koniec[n].x - cx) * ox + (koniec[n].y - cy) * oy))
    znak = 1.0 if (koniec[leb].x - cx) * ox + (koniec[leb].y - cy) * oy > 0 else -1.0
    fx, fy = ox * znak, oy * znak                        # kierunek patrzenia
    lx, ly = -fy, fx                                     # lewa strona patrzącego
    wzdluz = lambda p: (p.x - cx) * fx + (p.y - cy) * fy   # noqa: E731
    bok = lambda p: (p.x - cx) * lx + (p.y - cy) * ly      # noqa: E731
    grzbiet = sciezka(leb)
    na_grzbiecie = set(grzbiet)
    idx = {n: i for i, n in enumerate(grzbiet)}
    dlugosc = max(wzdluz(glowa[n]) for n in glowa) - min(wzdluz(glowa[n]) for n in glowa)

    stopy = []                                           # palce jednej stopy liczą się raz: zostaje najniższy
    for n in sorted((n for n in liscie if n not in na_grzbiecie and glowa[n].z <= przy_ziemi), key=lambda n: glowa[n].z):
        if all((glowa[n] - glowa[s]).length > 0.08 * dlugosc for s in stopy):
            stopy.append(n)
    if len(stopy) < 2:
        raise ValueError(f"nie rozpoznano nóg (gałęzi do ziemi: {len(stopy)})")
    while len(stopy) > 4:                                # ogon lub brzuch przy ziemi: leży najbliżej osi ciała
        stopy.remove(min(stopy, key=lambda n: abs(bok(glowa[n]))))
    stopy.sort(key=lambda n: wzdluz(glowa[n]), reverse=True)
    if len(stopy) == 4:
        pary = [("Front", stopy[:2]), ("Rear", stopy[2:])]
    else:
        srodek_nog = (wzdluz(glowa[stopy[0]]) + wzdluz(glowa[stopy[-1]])) / 2
        pary = [("Front", [n for n in stopy if wzdluz(glowa[n]) > srodek_nog]),
                ("Rear", [n for n in stopy if wzdluz(glowa[n]) <= srodek_nog])]

    mapa, uwagi = {}, []
    przednie = []
    for czlon, para in pary:
        tory = {s: [n for n in sciezka(s) if n not in na_grzbiecie] for s in para}
        wspolne = 0                                      # wspólny początek dwóch nóg to miednica lub bark, nie noga
        if len(para) == 2:
            for a, b in zip(tory[para[0]], tory[para[1]]):
                if a != b:
                    break
                wspolne += 1
        for s in para:
            if len(para) == 2:
                inna = para[1] if s == para[0] else para[0]
                strona = ".L" if bok(glowa[s]) > bok(glowa[inna]) else ".R"
            else:
                strona = ".L" if bok(glowa[s]) > 0 else ".R"
            for i, n in enumerate(tory[s][:wspolne], 1):
                mapa.setdefault(n, f"{czlon}Hip{i}")
            lan = tory[s][wspolne:] or [s]
            for i, n in enumerate(lan):
                mapa[n] = f"{czlon}Foot{strona}" if i == len(lan) - 1 else f"{czlon}Leg{i + 1}{strona}"
            if czlon == "Front":
                przednie.append(max(idx[n] for n in sciezka(s) if n in idx))
            # oceniamy staw kopyta (początek ostatniej kości) – końce kości w GLB zgaduje importer, nie są wiarygodne
            dol = glowa[s].z - ziemia
            opis = f"{'przednia' if czlon == 'Front' else 'tylna'} {'lewa' if strona == '.L' else 'prawa'} noga"
            if dol < -0.02 * wysokosc:
                uwagi.append(f"{opis}: staw kopyta {abs(dol) * 100:.0f} cm pod ziemią")
            elif dol > 0.12 * wysokosc:
                uwagi.append(f"{opis} nie sięga ziemi (staw kopyta {dol * 100:.0f} cm nad)")
    zestawy = [v for v in mapa.values() if "Foot" in v]
    if len(zestawy) != 4 or len(set(zestawy)) != 4:
        uwagi.append(f"rozpoznano {len(zestawy)} nóg: {', '.join(sorted(zestawy))} – oczekiwane 4 różne")

    # grzbiet: korzeń = Hips; do miejsca podpięcia przednich nóg = Spine; dalej szyja; ostatnia = Head
    k = max(przednie) if przednie else len(grzbiet) // 2
    mapa[grzbiet[0]] = "Hips"
    for i, n in enumerate(grzbiet[1:k + 1], 1):
        mapa[n] = f"Spine{i}"
    szyja = grzbiet[k + 1:-1]
    for i, n in enumerate(szyja, 1):
        mapa[n] = f"Neck{i}"
    if len(grzbiet) > 1:
        mapa[grzbiet[-1]] = "Head"

    # pozostałe gałęzie: ogon (z tyłu, od bioder/kręgosłupa) albo dodatki (uszy, poroże, szczęka)
    for p, c in [(p, c) for p in grzbiet for c in dzieci[p] if c not in na_grzbiecie and c not in mapa]:
        lan = [c]
        while len(dzieci[lan[-1]]) == 1:
            lan.append(dzieci[lan[-1]][0])
        ogon = wzdluz(glowa[c]) < wzdluz(glowa[grzbiet[0]]) and idx[p] <= max(k, 1)
        for i, n in enumerate(lan, 1):
            if ogon:
                mapa[n] = f"Tail{i}"
            else:
                x = bok(glowa[n])
                mapa[n] = f"{mapa.get(p, p)}_x{i}" + (".L" if x > 0.02 * wysokosc else ".R" if x < -0.02 * wysokosc else "")
    # kości jeszcze bez nazwy (głębsze rozgałęzienia) – po rodzicu
    for b in kosci:
        if b.name not in mapa:
            mapa[b.name] = f"{mapa.get(rodzic[b.name], 'Bone')}_x"
    # nazwy muszą być unikalne
    licz = {}
    for s, n in list(mapa.items()):
        licz[n] = licz.get(n, 0) + 1
        if licz[n] > 1:
            mapa[s] = f"{n}_{licz[n]}"

    przerwy = {}                         # kość nie zaczyna się tam, gdzie kończy się rodzic
    for b in kosci:
        if rodzic[b.name] and len(dzieci[rodzic[b.name]]) == 1:
            if (glowa[b.name] - koniec[rodzic[b.name]]).length > 0.1 * wysokosc:
                n = mapa[b.name]
                czesc = (("przednia " if n.startswith("Front") else "tylna ") + ("lewa noga" if n.endswith(".L") else "prawa noga")
                         if "Leg" in n or "Foot" in n else "grzbiet/szyja")
                przerwy[czesc] = przerwy.get(czesc, 0) + 1
    uwagi += [f"{c}: kości się nie łączą ({k}×)" for c, k in przerwy.items()]

    if zmien:
        for s, n in mapa.items():
            arm.data.bones[s].name = "~" + n          # najpierw tymczasowe – unika kolizji ze starymi nazwami
        for n in mapa.values():
            arm.data.bones["~" + n].name = n
    return mapa, uwagi


def napraw_zwierze(arm, ziemia: float, wysokosc: float, kopyta: bool = True) -> list[str]:
    """Po nazwaniu (nazwij_zwierze / nazwij_ptak / nazwij_ryba): końce kości ustawione na nowo. Zwraca listę poprawek.
    `kopyta=False` (ptak w locie, ryba): kości Foot nie są ściągane do ziemi.

    GLB zapisuje tylko stawy (początki kości); końce zgaduje importer Blendera – stąd „rozerwane” łańcuchy i kopyta
    pod ziemią, choć stawy z SkinTokens są dobre. Stawów nie ruszamy:
    - kość z dziećmi: koniec = początek dziecka w tym samym łańcuchu (noga: dziecko schodzące niżej; grzbiet: dalej w
      stronę głowy), połączone;
    - kopyto: koniec pionowo w dół do ziemi; inna kość końcowa (głowa, ogon, uszy): kierunek bez zmian, długość
      połowy rodzica.
    Zmienia tylko pozę spoczynkową kości – siatka i wagi zostają bez zmian (modyfikator liczy ruch względem spoczynku)."""
    import bpy
    mw, mwi = arm.matrix_world, arm.matrix_world.inverted()
    aktywny = bpy.context.view_layer.objects.active
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    polaczone = kopyta_n = 0
    for b in eb:
        if b.children:
            if len(b.children) == 1:
                d = b.children[0]
            else:                       # rozgałęzienie: kontynuacja łańcuchu o tym samym typie nazwy
                rdzen = b.name.rstrip("0123456789.LR_")
                d = next((c for c in b.children if c.name.rstrip("0123456789.LR_") == rdzen), None) \
                    or next((c for c in b.children if c.name.startswith(("Spine", "Neck", "Head", "Tail"))), None)
            if d is None or (d.head - b.head).length < 1e-4:
                continue
            if (b.tail - d.head).length > 0.01 * wysokosc:
                polaczone += 1
            b.tail = d.head.copy()
            for c in b.children:
                c.use_connect = c.name == d.name
        elif "Foot" in b.name and kopyta:
            h = mw @ b.head
            if h.z - ziemia > 0.005 * wysokosc:
                b.tail = mwi @ h.__class__((h.x, h.y, ziemia))
                kopyta_n += 1
        elif b.parent is not None:
            kier = (b.tail - b.head).normalized()
            b.tail = b.head + kier * max(0.5 * b.parent.length, 0.02 * wysokosc)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.objects.active = aktywny
    return [f"końce kości dopasowane do stawów: {polaczone}"] + ([f"kopyta postawione na ziemi: {kopyta_n}"] if kopyta else [])


# ---------- wspólne narzędzia geometrii drzewa kości ----------
def _geometria(arm):
    """Słowniki po nazwach (bpy tworzy nowy obiekt Pythona przy każdym odczycie kości): początek, koniec, rodzic,
    dzieci, jedyny korzeń."""
    mw = arm.matrix_world
    kosci = list(arm.data.bones)
    glowa = {b.name: mw @ b.head_local for b in kosci}
    koniec = {b.name: mw @ b.tail_local for b in kosci}
    rodzic = {b.name: b.parent.name if b.parent else None for b in kosci}
    dzieci = {b.name: [c.name for c in b.children] for b in kosci}
    korzenie = [b.name for b in kosci if b.parent is None]
    if len(korzenie) != 1:
        raise ValueError("szkielet ma kilka korzeni")
    return [b.name for b in kosci], glowa, koniec, rodzic, dzieci, korzenie[0]


def _unikalne(mapa: dict) -> None:
    """Dwie kości z tą samą nazwą: druga dostaje _2, _3… (przed sufiksem .L/.R, żeby odbicie lustrzane działało)."""
    licz = {}
    for s, n in list(mapa.items()):
        licz[n] = licz.get(n, 0) + 1
        if licz[n] > 1:
            mapa[s] = f"{n[:-2]}_{licz[n]}{n[-2:]}" if n.endswith((".L", ".R")) else f"{n}_{licz[n]}"


def _zmien_nazwy(arm, mapa: dict) -> None:
    for s, n in mapa.items():
        arm.data.bones[s].name = "~" + n              # najpierw tymczasowe – unika kolizji ze starymi nazwami
    for n in mapa.values():
        arm.data.bones["~" + n].name = n


def nazwij_ptak(arm, ziemia: float, rozmiar: float, zmien=True) -> tuple[dict, list[str]]:
    """Ptak w pozie lotu: {stara_nazwa: nowa_nazwa} + uwagi. Bez LLM, z geometrii spoczynku; orientacja modelu dowolna.

    Skrzydła = dwie najdalsze od korzenia końcówki gałęzi leżące naprzeciw siebie (rozpiętość to największy wymiar
    ptaka w locie); ich oś wyznacza oś tułowia (prostopadła, pozioma). Przód = strona, po której skrzydła są
    podpięte do grzbietu (bark leży bliżej głowy niż ogona). Lewa/prawa – względem przodu i osi Z.
    Nazwy (konwencja Blendera .L/.R): Hips, Spine1…, Neck1…, Head; Wing1.L … Wing3.L (od tułowia); Leg1.L …, Foot.L;
    Tail1…; kości dodatkowe (pióra, dziób) – nazwa rodzica + _x.
    Rzuca ValueError, gdy nie widać rozłożonych skrzydeł."""
    import mathutils
    nazwy, glowa, koniec, rodzic, dzieci, korzen = _geometria(arm)
    Z = mathutils.Vector((0, 0, 1))

    def poddrzewo(n):
        r, i = [n], 0
        while i < len(r):
            r += dzieci[r[i]]
            i += 1
        return r

    def sciezka(n):                     # od korzenia do kości n
        r = [n]
        while rodzic[r[-1]]:
            r.append(rodzic[r[-1]])
        return r[::-1]

    def poziomo(v):
        w = mathutils.Vector((v.x, v.y, 0))
        return w.normalized() if w.length > 1e-9 else w

    p0 = glowa[korzen]
    liscie = [n for n in nazwy if not dzieci[n]]
    daleko = sorted(((koniec[n] - p0).length, n) for n in liscie)[::-1]
    kandydaci = [(d, n) for d, n in daleko[:8] if d > 0.3 * rozmiar]
    if not kandydaci:
        raise ValueError(f"nie widać rozłożonych skrzydeł: najdalsza końcówka {daleko[0][0] if daleko else 0:.2f} m "
                         f"od korzenia przy rozmiarze {rozmiar:.2f} m")
    # para końcówek naprzeciw siebie (w rzucie poziomym) o największej łącznej odległości = oba skrzydła
    para = None
    for i, (di, a) in enumerate(kandydaci):
        for dj, b in kandydaci[i + 1:]:
            if poziomo(koniec[a] - p0).dot(poziomo(koniec[b] - p0)) < -0.5 and (para is None or di + dj > para[0]):
                para = (di + dj, a, b)
    konc_skrzydel = [para[1], para[2]] if para else [kandydaci[0][1]]
    uwagi = []
    if not para:
        uwagi.append("rozpoznano 1 skrzydło – oczekiwane 2 (SkinTokens nie dał łańcucha drugiego skrzydła; warto powtórzyć)")
    W = poziomo(koniec[konc_skrzydel[0]] - p0)                      # oś rozpiętości
    B0 = Z.cross(W).normalized()                                     # oś tułowia (pozioma, prostopadła do skrzydeł)

    # bark: przy dwóch skrzydłach – pierwsza kość za wspólnym odcinkiem obu dróg (wspólny odcinek = grzbiet);
    # przy jednym – pierwsza kość, której krok do następnego stawu biegnie wzdłuż osi skrzydeł
    skrzydla = {}                                                    # bark -> końcówka
    drogi = [sciezka(k) for k in konc_skrzydel]
    if len(drogi) == 2:
        wspolne_n = 0
        while wspolne_n < min(map(len, drogi)) and drogi[0][wspolne_n] == drogi[1][wspolne_n]:
            wspolne_n += 1
        for droga, k in zip(drogi, konc_skrzydel):
            skrzydla[droga[wspolne_n] if wspolne_n < len(droga) else droga[-1]] = k
    else:
        droga, k = drogi[0], konc_skrzydel[0]
        bark = droga[-1]
        for i in range(1, len(droga)):
            krok = (glowa[droga[i + 1]] if i + 1 < len(droga) else koniec[k]) - glowa[droga[i]]
            if krok.length > 0.03 * rozmiar and abs(poziomo(krok).dot(W)) > 0.7:
                bark = droga[i]
                break
        skrzydla[bark] = k
    # przód: po stronie, gdzie barki są podpięte do grzbietu (bark bliżej głowy niż ogona)
    przod_v = sum(((glowa[b] - p0) for b in skrzydla), mathutils.Vector())
    B = B0 if przod_v.dot(B0) >= 0 else -B0
    if abs(przod_v.dot(B0)) < 0.02 * rozmiar:                        # barki nad korzeniem – konwencja: model patrzy w -Y
        B = B0 if B0.y <= 0 else -B0
        uwagi.append("przód przyjęty z konwencji (-Y) – barki leżą nad korzeniem")
    lewa = Z.cross(B).normalized()
    w_skrzydlach = {n for bark in skrzydla for n in poddrzewo(bark)}

    mapa = {}
    for bark, k in skrzydla.items():
        strona = ".L" if poziomo(koniec[k] - glowa[bark]).dot(lewa) > 0 else ".R"
        lan, n = [bark], bark
        while dzieci[n]:                                               # główny łańcuch: dziecko najdalej wzdłuż skrzydła
            n = max(dzieci[n], key=lambda c: max((koniec[m] - glowa[bark]).length for m in poddrzewo(c)))
            lan.append(n)
        for i, n in enumerate(lan, 1):
            mapa[n] = f"Wing{i}{strona}"
    if len({v[-2:] for v in mapa.values()}) < len(skrzydla):
        uwagi.append("oba skrzydła wyszły po tej samej stronie – sprawdź pozę")

    # grzbiet: korzeń → końcówka najdalej z przodu (poza skrzydłami)
    poza = [n for n in liscie if n not in w_skrzydlach]
    glowa_k = max(poza, key=lambda n: (koniec[n] - p0).dot(B), default=None)
    if glowa_k is None or (koniec[glowa_k] - p0).dot(B) < 0.1 * rozmiar:
        uwagi.append("nie widać głowy – grzbiet bez szyi")
        grzbiet = [korzen]
    else:
        grzbiet = sciezka(glowa_k)
    na_grzbiecie = set(grzbiet)
    idx = {n: i for i, n in enumerate(grzbiet)}
    # miejsce podpięcia skrzydeł na grzbiecie: najgłębszy przodek barku leżący na grzbiecie
    k_bark = 0
    for bark in skrzydla:
        przodek = rodzic[bark]
        while przodek and przodek not in na_grzbiecie:
            przodek = rodzic[przodek]
        k_bark = max(k_bark, idx.get(przodek, 0))
    mapa[korzen] = "Hips"
    for i, n in enumerate(grzbiet[1:k_bark + 1], 1):
        mapa[n] = f"Spine{i}"
    for i, n in enumerate(grzbiet[k_bark + 1:-1], 1):
        mapa[n] = f"Neck{i}"
    if len(grzbiet) > 1:
        mapa[grzbiet[-1]] = "Head"

    # pozostałe gałęzie od grzbietu: nogi (w dół), ogon (do tyłu), reszta – dodatki
    galezie = [(p, c) for p in grzbiet for c in dzieci[p] if c not in na_grzbiecie and c not in mapa]
    nogi, ogony = [], []
    for p, c in galezie:
        pod = poddrzewo(c)
        zasieg = max([koniec[m] - glowa[c] for m in pod], key=lambda v: v.length)
        if zasieg.length < 0.03 * rozmiar:
            continue                                                   # drobiazg (pióro) – nazwa rodzica + _x
        if zasieg.z < -0.5 * zasieg.length and abs(poziomo(zasieg).dot(W)) < 0.7:
            nogi.append((p, c, zasieg))
        elif (koniec[c] - p0).dot(B) < 0 and abs(poziomo(zasieg).dot(B)) > 0.5:
            ogony.append((p, c, max((koniec[m] - p0).dot(-B) for m in pod)))
    for p, c, zasieg in nogi:
        strona = ".L" if (glowa[c] - p0).dot(lewa) > 0 else ".R"
        lan, n = [c], c
        while dzieci[n]:
            n = min(dzieci[n], key=lambda d: min(koniec[m].z for m in poddrzewo(d)))
            lan.append(n)
        for i, n in enumerate(lan):
            mapa[n] = f"Foot{strona}" if i == len(lan) - 1 else f"Leg{i + 1}{strona}"
    stopy = [v for v in mapa.values() if v.startswith("Foot")]
    if len(stopy) != 2 or len(set(stopy)) != 2:
        uwagi.append(f"rozpoznano {len(stopy)} nóg: {', '.join(sorted(stopy)) or '–'} – oczekiwane 2 (w locie nogi bywają schowane)")
    if ogony:
        ogony.sort(key=lambda t: -t[2])
        p, c, _ = ogony[0]
        lan, n = [c], c
        while dzieci[n]:
            n = max(dzieci[n], key=lambda d: max((koniec[m] - p0).dot(-B) for m in poddrzewo(d)))
            lan.append(n)
        for i, n in enumerate(lan, 1):
            mapa[n] = f"Tail{i}"
        for p, c, _ in ogony[1:]:
            mapa[c] = "Tail_x"
    else:
        uwagi.append("nie rozpoznano ogona")
    # kości jeszcze bez nazwy – po rodzicu (pióra, dziób, drobne odgałęzienia)
    for n in nazwy:
        if n not in mapa:
            mapa[n] = f"{mapa.get(rodzic[n], 'Bone')}_x"
    _unikalne(mapa)
    if zmien:
        _zmien_nazwy(arm, mapa)
    return mapa, uwagi


def nazwij_ryba(arm, ziemia: float, rozmiar: float, wierzcholki=None, zmien=True) -> tuple[dict, list[str]]:
    """Ryba: jeden łańcuch od głowy do ogona (Head, Spine1…SpineN, Tail1…) + płetwy. Bez LLM, z geometrii spoczynku.

    Łańcuch = najdłuższa droga w drzewie kości (między dwiema najodleglejszymi końcówkami). Głowa = ten koniec, przy
    którym siatka jest szersza na boki (ogon ryby jest płaski) – gdy `wierzcholki` (lista punktów siatki w świecie)
    nie podano: koniec bardziej z przodu (-Y). Ostatnie ~35 % długości ciała = Tail. Płetwy boczne (odchylone od osi
    ciała na boki) = Fin.L/.R, Fin2.L…; pozostałe (grzbietowa, odbytowa) = Fin_x1, Fin_x2…; kolejne kości płetwy _2, _3."""
    import mathutils
    nazwy, glowa, koniec, rodzic, dzieci, korzen = _geometria(arm)
    Z = mathutils.Vector((0, 0, 1))

    def sciezka(n):
        r = [n]
        while rodzic[r[-1]]:
            r.append(rodzic[r[-1]])
        return r[::-1]

    liscie = [n for n in nazwy if not dzieci[n]] or [korzen]
    a, b = max(((x, y) for x in liscie for y in liscie), key=lambda xy: (koniec[xy[0]] - koniec[xy[1]]).length)
    da, db = sciezka(a), sciezka(b)
    wspolny = 0
    while wspolny < min(len(da), len(db)) and da[wspolny] == db[wspolny]:
        wspolny += 1
    lancuch = da[wspolny - 1:][::-1] + db[wspolny:]          # od końcówki a przez wspólnego przodka do końcówki b
    if len(lancuch) < 3:
        raise ValueError(f"łańcuch kręgosłupa ma tylko {len(lancuch)} kości – szkielet nie wygląda na rybę")
    uwagi = []
    konc_a, konc_b = koniec[a], koniec[b]
    os_ = (konc_b - konc_a)
    dlugosc = os_.length
    os_ = os_.normalized()
    bok = Z.cross(os_)
    bok = bok.normalized() if bok.length > 1e-6 else mathutils.Vector((1, 0, 0))
    if wierzcholki:
        def szerokosc(konc):
            w = [abs((v - konc).dot(bok)) for v in wierzcholki if abs((v - konc).dot(os_)) < 0.25 * dlugosc]
            return sum(w) / len(w) if w else 0.0
        sa, sb = szerokosc(konc_a), szerokosc(konc_b)
        glowa_przodem = sa >= sb
        if sa and sb and abs(sa - sb) < 0.15 * max(sa, sb):
            uwagi.append("głowa i ogon podobnej szerokości – przód z konwencji (-Y)")
            glowa_przodem = konc_a.y <= konc_b.y
    else:
        glowa_przodem = konc_a.y <= konc_b.y
    if not glowa_przodem:
        lancuch = lancuch[::-1]
        konc_a, konc_b, os_, bok = konc_b, konc_a, -os_, -bok
    lewa = Z.cross(os_).normalized() if Z.cross(os_).length > 1e-6 else bok

    mapa = {lancuch[0]: "Head"}
    def polozenie(n):                                          # 0 = pysk, 1 = koniec ogona
        return (min(glowa[n], koniec[n], key=lambda v: (v - konc_a).dot(os_)) - konc_a).dot(os_) / max(dlugosc, 1e-9)
    s_i = t_i = 0
    for n in lancuch[1:]:
        if polozenie(n) >= 0.65:
            t_i += 1
            mapa[n] = f"Tail{t_i}"
        else:
            s_i += 1
            mapa[n] = f"Spine{s_i}"
    if t_i == 0:
        uwagi.append("nie rozpoznano ogona – ostatnia kość łańcucha nazwana Tail1")
        mapa[lancuch[-1]] = "Tail1"
    w_lancuchu = set(lancuch)

    # płetwy: gałęzie odchodzące od łańcucha
    plet = []
    for p in lancuch:
        for c in dzieci[p]:
            if c in w_lancuchu:
                continue
            lan, n = [c], c
            while len(dzieci[n]) == 1:
                n = dzieci[n][0]
                lan.append(n)
            kier = koniec[lan[-1]] - glowa[c]
            odch = (glowa[c] - glowa[p]).dot(lewa)
            boczna = abs(kier.dot(lewa)) > 0.5 * kier.length or abs(odch) > 0.03 * rozmiar
            strona = ".L" if (odch if abs(odch) > 1e-4 else kier.dot(lewa)) > 0 else ".R"
            plet.append((polozenie(c), boczna, strona, lan))
    plet.sort(key=lambda t: t[0])
    licz = {".L": 0, ".R": 0, "x": 0}
    for _, boczna, strona, lan in plet:
        if boczna:
            licz[strona] += 1
            baza = f"Fin{licz[strona] if licz[strona] > 1 else ''}"
            for j, n in enumerate(lan, 1):
                mapa[n] = f"{baza}{'' if j == 1 else f'_{j}'}{strona}"
        else:
            licz["x"] += 1
            for j, n in enumerate(lan, 1):
                mapa[n] = f"Fin_x{licz['x']}{'' if j == 1 else f'_{j}'}"
    if not plet:
        uwagi.append("nie rozpoznano żadnej płetwy")
    for n in nazwy:
        if n not in mapa:
            mapa[n] = f"{mapa.get(rodzic[n], 'Bone')}_x"
    _unikalne(mapa)
    if zmien:
        _zmien_nazwy(arm, mapa)
    return mapa, uwagi


def dodaj_root(arm, dlugosc: float = 0.1) -> bool:
    """Kość Root w (0,0,0) świata, 0,1 m w górę, bez wag – rodzic dotychczasowego korzenia (Unreal: retarget, root
    motion). Zwraca False, gdy Root już jest."""
    import bpy
    import mathutils
    if "Root" in arm.data.bones:
        return False
    mwi = arm.matrix_world.inverted()
    aktywny = bpy.context.view_layer.objects.active
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    stare = [b for b in eb if b.parent is None]
    root = eb.new("Root")
    root.head = mwi @ mathutils.Vector((0, 0, 0))
    root.tail = mwi @ mathutils.Vector((0, 0, dlugosc))
    root.use_deform = False
    for b in stare:
        b.parent = root
        b.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.objects.active = aktywny
    return True


# ---------- nazwy po parach lustrzanych (model: lewo-prawo wzdłuż X) – gdy nazwij_ptak bierze złe końcówki za skrzydła ----------
def _efektory(arm, mn, mx, prog=0.06):
    """Końce szkieletu (palce jednej kończyny liczone raz): [nazwa], słownik położeń znormalizowanych wymiarami siatki
    (x względem korzenia, y i z względem środka siatki) oraz dane drzewa."""
    nazwy, glowa, koniec, rodzic, dzieci, korzen = _geometria(arm)
    dx, dy, dz = max(mx[0] - mn[0], 1e-6), max(mx[1] - mn[1], 1e-6), max(mx[2] - mn[2], 1e-6)
    cx, cy, cz = glowa[korzen].x, (mn[1] + mx[1]) / 2, (mn[2] + mx[2]) / 2
    pos = {n: ((glowa[n].x - cx) / dx, (glowa[n].y - cy) / dy, (glowa[n].z - cz) / dz) for n in nazwy}
    liscie = sorted((n for n in nazwy if not dzieci[n]), key=lambda n: -(glowa[n] - glowa[korzen]).length)
    efektory = []
    for n in liscie:
        if all(sum((a - b) ** 2 for a, b in zip(pos[n], pos[e])) ** 0.5 > prog for e in efektory):
            efektory.append(n)
    return efektory, pos, (dx, dy, dz), nazwy, rodzic, dzieci, korzen


def _pary_lustrzane(efektory, pos, min_x):
    """Pary końców po dwóch stronach X o zbliżonym położeniu; każdy koniec w jednej parze, najlepiej dopasowane pierwsze."""
    kandydaci = []
    for a in efektory:
        for b in efektory:
            if pos[a][0] > min_x and pos[b][0] < -min_x:
                roznica = abs(pos[a][0] + pos[b][0]) + abs(pos[a][1] - pos[b][1]) + abs(pos[a][2] - pos[b][2])
                if abs(pos[a][0] + pos[b][0]) < 0.15 and abs(pos[a][1] - pos[b][1]) < 0.2 and abs(pos[a][2] - pos[b][2]) < 0.2:
                    kandydaci.append((roznica, a, b))
    pary, uzyte = [], set()
    for _, a, b in sorted(kandydaci):
        if a not in uzyte and b not in uzyte:
            pary.append((a, b))
            uzyte |= {a, b}
    return pary


def _nazwy_z_konczyn(arm, zmien, glowa_k, ogon_k, konczyny, nazwy, rodzic, korzen):
    """Wspólna część: grzbiet Hips/Spine/Neck/Head, ogon, kończyny {koniec: funkcja nazwy}; reszta po rodzicu."""
    def sciezka(n):
        r = [n]
        while rodzic[r[-1]]:
            r.append(rodzic[r[-1]])
        return r[::-1]

    grzbiet = sciezka(glowa_k)
    idx = {n: i for i, n in enumerate(grzbiet)}
    mapa = {}
    k_bark = 0
    for k in konczyny:
        wspolne = [n for n in sciezka(k) if n in idx]
        k_bark = max(k_bark, idx[wspolne[-1]])
    k_bark = min(k_bark, len(grzbiet) - 2)
    mapa[korzen] = "Hips"
    for i, n in enumerate(grzbiet[1:k_bark + 1], 1):
        mapa[n] = f"Spine{i}"
    for i, n in enumerate(grzbiet[k_bark + 1:-1], 1):
        mapa[n] = f"Neck{i}"
    mapa[glowa_k] = "Head"
    if ogon_k:
        for i, n in enumerate((n for n in sciezka(ogon_k) if n not in mapa), 1):
            mapa[n] = f"Tail{i}"
    for k, nazwa in konczyny.items():
        for i, n in enumerate((n for n in sciezka(k) if n not in mapa), 1):
            mapa[n] = nazwa(i)
    for n in nazwy:
        if n not in mapa:
            mapa[n] = f"{mapa.get(rodzic[n], 'Bone')}_x"
    _unikalne(mapa)
    if zmien:
        _zmien_nazwy(arm, mapa)
    return mapa


def _koniec_glowy(efektory, pos, zajete, uwagi):
    """Głowa i ogon wśród końców na osi ciała: przy dwóch końcach wyższy, a przy równych konwencja -Y."""
    os_ciala = [n for n in efektory if n not in zajete and abs(pos[n][0]) < 0.2]
    przod = [n for n in os_ciala if pos[n][1] < 0]
    tyl = [n for n in os_ciala if pos[n][1] >= 0]
    p = min(przod, key=lambda n: pos[n][1]) if przod else None
    t = max(tyl, key=lambda n: pos[n][1]) if tyl else None
    if p is None and t is None:
        uwagi.append("brak końca głowy na osi ciała")
        return None, None
    if p is None or t is None:
        return p or t, None
    return (t, p) if pos[t][2] - pos[p][2] > 0.2 else (p, t)


def nazwij_ptak_pary(arm, mn, mx, zmien=True) -> tuple[dict, list[str]]:
    """Ptak: skrzydła = para lustrzana o największym rozstawie, nogi = najniższa para. Uwaga, gdy pary skrzydeł nie ma."""
    efektory, pos, (dx, dy, dz), nazwy, rodzic, dzieci, korzen = _efektory(arm, mn, mx)
    pary = _pary_lustrzane(efektory, pos, 0.03)
    srz = lambda para: (pos[para[0]][2] + pos[para[1]][2]) / 2   # noqa: E731
    rozstaw = lambda para: (pos[para[0]][0] - pos[para[1]][0]) * dx   # noqa: E731
    uwagi = []
    skrzydla = [p for p in pary if srz(p) > -0.3 and rozstaw(p) >= 0.3 * max(dx, dy)]
    if not skrzydla:
        uwagi.append("szkielet nie ma pary skrzydeł")
        return {}, uwagi
    skrzydlo = max(skrzydla, key=rozstaw)
    nogi_k = [p for p in pary if p != skrzydlo and srz(p) < -0.2]
    noga = min(nogi_k, key=srz) if nogi_k else None
    zajete = set(skrzydlo) | set(noga or ())
    glowa_k, ogon_k = _koniec_glowy(efektory, pos, zajete, uwagi)
    if uwagi:
        return {}, uwagi
    znak = 1.0 if pos[glowa_k][1] <= 0 else -1.0
    strona = lambda n: ".L" if pos[n][0] * znak > 0 else ".R"   # noqa: E731
    konczyny = {k: (lambda i, s=strona(k): f"Wing{i}{s}") for k in skrzydlo}
    if noga:
        konczyny.update({k: (lambda i, s=strona(k): f"Leg{i}{s}") for k in noga})
    return _nazwy_z_konczyn(arm, zmien, glowa_k, ogon_k, konczyny, nazwy, rodzic, korzen), uwagi


def nazwij_stawonog_pary(arm, mn, mx, nog_na_strone, zmien=True) -> tuple[dict, list[str]]:
    """Owad lub pająk: nogi = pary lustrzane poniżej połowy ciała, kolejno od głowy (Leg_L_1_01…); pozostałe pary to
    skrzydła albo czułki. Uwaga, gdy par nóg jest mniej, niż ma gatunek."""
    efektory, pos, _, nazwy, rodzic, dzieci, korzen = _efektory(arm, mn, mx, prog=0.03)   # nogi owadów bywają blisko osi ciała
    pary = _pary_lustrzane(efektory, pos, 0.02)
    srz = lambda para: (pos[para[0]][2] + pos[para[1]][2]) / 2   # noqa: E731
    # pająk nie ma skrzydeł: każda para to noga, także tylna uniesiona nad ciało
    dolne = sorted((p for p in pary if srz(p) < 0.05 or nog_na_strone == 4), key=srz)[:nog_na_strone]
    uwagi = []
    if len(dolne) < nog_na_strone:
        uwagi.append(f"par nóg {len(dolne)} zamiast {nog_na_strone}; końce: " + ", ".join(f"({pos[e][0]:.2f} {pos[e][1]:.2f} {pos[e][2]:.2f})" for e in efektory))
        return {}, uwagi
    zajete = {n for p in pary for n in p}
    glowa_k, ogon_k = _koniec_glowy(efektory, pos, zajete, uwagi)
    if uwagi:
        return {}, uwagi
    znak = 1.0 if pos[glowa_k][1] <= 0 else -1.0
    strona = lambda n: "L" if pos[n][0] * znak > 0 else "R"   # noqa: E731
    konczyny = {}
    dolne.sort(key=lambda p: (pos[p[0]][1] + pos[p[1]][1]) * znak)
    for nr, para in enumerate(dolne, 1):
        for k in para:
            konczyny[k] = lambda i, s=strona(k), nr=nr: f"Leg_{s}_{nr}_{i:02d}"
    for para in pary:
        if para not in dolne:
            przy_glowie = abs(pos[para[0]][1] - pos[glowa_k][1]) < 0.25
            for k in para:
                konczyny[k] = lambda i, s=strona(k), r="Antenna" if przy_glowie else "Wing": f"{r}_{s}_{i:02d}"
    return _nazwy_z_konczyn(arm, zmien, glowa_k, ogon_k, konczyny, nazwy, rodzic, korzen), uwagi
