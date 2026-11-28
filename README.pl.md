# Image-to-Mesh – lokalny pipeline assetów 3D do gier

Od obrazu (albo promptu) do **gotowej do gry postaci z teksturą, szkieletem i animacją**. Wszystko działa lokalnie, na własnych kartach graficznych,
przez interfejs w przeglądarce. Powstał przy produkcji kilkuset assetów do gry w Unreal Engine 5: postaci, istot, przedmiotów, budynków, natury i grafik 2D.

**English:** [README.md](README.md) · W interfejsie jest przełącznik **PL / EN** (górny pasek).

![Kowal](docs/media/NPC-MAZ-12_pipeline.jpg)
![Kowal idzie](docs/media/NPC-MAZ-12_ruch.gif) ![Wanda idzie](docs/media/NPC-GL-01_ruch.gif)

## Karty programu

| Karta | Co robi |
|---|---|
| 1. Qwen-Image 2.1 | Obrazy z promptów albo manifestu. Postać to arkusz przód i tył w pozie T. Qwen edit zamienia grafikę w render 3D. |
| 2. Bryła | TRELLIS.2: obraz albo para przód i tył → siatka z teksturą. Kilka seedów, ponowienie po braku pamięci, kilka kart naraz. |
| 3. Clean | Wymiar rzeczywisty, piwot, usuwanie wysp, matowe materiały, normalizacja modułów budowlanych. |
| 4. Tekstury | Tekstura postaci z 4 widoków. Profile z Qwena, weryfikator (pokrycie ≥ 98 %), kolory po materiałach, twarz po nosie. |
| 5. Szkielet | SkinTokens: szkielet i wagi, nazwy kości (człowiek, czworonóg, ptak, owad, ryba), Root dla Unreala, poza testowa. |
| 6. Animacja | Kimodo: biblioteka ruchów z opisu tekstowego nakładana na postacie. |
| 7. Eksport | FBX pod Unreala (cm, osie, SM_/SK_, BC i ORM), skalowanie do wzrostu, test FBX bez Unreala, opcjonalny import do projektu. |
| 8. Tło 2D | Wybór folderu → przezroczyste PNG w `<folder>/bez tla/` (BiRefNet). |

Wszystkie ścieżki ustawia się w UI: **⚙ Ścieżki**. Zapis trafia do `configs/sciezki.json`, poza gitem.

## Instalacja

Taka sama jak w [README.md](README.md#installation): `env.local.sh` z folderem na wagi, sklonowanie TRELLIS.2 i SkinTokens, skrypty
`scripts/srodowisko_*.sh`, pobranie wag `scripts/pobierz_wagi_*.sh`, start `envs/trellis2/bin/python ui/serwer.py`, a potem sprawdzenie
**⚙ Ścieżki** (wszystko ✔).

Tabela modeli i licencji jest w [README.md](README.md#models-and-licences). RMBG-2.0 ma licencję niekomercyjną, więc domyślnie używany jest BiRefNet (MIT).
**Qwen-Image 2.1 ma licencję badawczą (tylko niekomercyjnie)**, a do użytku komercyjnego trzeba osobnej licencji od zespołu Qwen.

Serwer Qwen jest w repo: [`qwen_serwer/`](qwen_serwer/README.md). Jest tam usługa używana przez program oraz pary usługa + klient dla Ubuntu i Windows do własnych projektów.

## Licencja

Kod jest na licencji **[WTFPL](LICENSE)**: kopiujcie, przerabiajcie, zarabiajcie. Pilnujcie tylko licencji modeli.
Nie jest to wymagane, ale miło będzie, jeśli przy komercyjnym użyciu wspomnicie autora (Fire of Roots).
