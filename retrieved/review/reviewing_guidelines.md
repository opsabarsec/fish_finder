# Reviewing the fish photos

Written for: you and your peer reviewers (no technical knowledge needed).

**The job:** for each of the 30 species, choose the **3 best photos** for the printed cards, and mark
photos that are clearly wrong. About 8 photos per species, 244 in total. Licences are **not** part of
this review.

**Time:** about 1 to 2 minutes per species page once you get going; roughly 1 to 1.5 hours for all 30.

---

## 1. What you get

Three things in the shared Drive folder:

| File | What it is for |
|---|---|
| **`review_book.pdf`** | 30 pages, one per species. Every candidate photo side by side, each with a big **#number**. This is what you look at. |
| **`image_review_sheet`** (Google Sheet) | The list you fill in. One row per photo, one drop-down to choose. |
| `images/` folder | The full-size photos. Only needed to zoom in on a photo you are unsure about (path is in the sheet). |

On the Google Sheet only the **yellow** columns are for you. Never change the grey ones.

---

## 2. How to review one species (the whole routine)

1. Open **`review_book.pdf`** at the species page (pages are in the same order as the sheet).
2. Read the **clue** under the species name and the orange line on the right ("Pick 3 photos ...").
3. Look at all the photos on the page and decide which **3 are best** (see section 3).
4. In the **Sheet**, find the rows with those **#numbers** (column `image_id`; rows are grouped by species)
   and choose in the yellow **`pick`** column:

   | pick | Use it for |
   |---|---|
   | **A-profile** | your **first choice**: the clearest side view of the fish |
   | **B-habitat** | the fish in its environment or doing something (behaviour) |
   | **C-detail** | a detail, or a colour or size variation |
   | **spare** | a good photo that is not in your best three (a reserve) |
   | **reject** | wrong fish, bad quality, market or dead fish, text on the picture ... |
   | **unsure** | you want a second look later (ignored when the sheet is imported) |

5. Use **each of A, B and C once** per species. Leave photos you did not look at empty.
6. Next species.

That is all. `notes` and `reviewer` are optional: put your name in `reviewer`, and write in `notes`
anything worth remembering ("need more photos", "tail only", "maybe another species").

> **Tip:** you do not have to mark every photo. Choose A, B, C for the three best, and mark `reject` on
> the obviously wrong ones. Leave the rest blank.

---

## 3. What makes a good card photo

Think of a **snorkeller** who has to recognise the fish from this photo alone.

**Good photo**
- the **whole fish** is visible and **sharp**, with its identifying features (see the clue);
- the fish is **in the middle** of the picture: the card is a landscape rectangle and the photo is cropped
  around the centre, so fish near the edges, or tall portrait photos, get cut;
- **natural setting**, ideally underwater.

**Reject it if**
- it is **not this species** (check the clue; when unsure, pick `unsure`, not A/B/C);
- the fish is on ice, in a market or a kitchen, on a hook, dead, cut or dissected;
- it is an **aquarium** photo (the page says "maybe aquarium"), unless there is nothing else;
- it shows only a **detail** that cannot be recognised (a bare tail, a fin) ... except for `C-detail`;
- people or hands are the main subject, or **text on the picture names the fish** (it would give the answer away);
- it is too dark, blurry, or has strange colours.

**Choosing three that differ.** The rules say each species has *three genuinely different photographs*, so
avoid choosing three almost identical shots, or three by the same photographer if you have a choice.

**Orange "!" notes under a photo** mean "look harder", not "reject":

| Note in the book | What it means |
|---|---|
| ! check species: file text does not name it | the file was found by category only; make sure it is the right fish |
| ! check species: found by text search | same: check carefully |
| ! variant is a guess | *Chromis chromis* "adult": the scraper assumed it; confirm it is really an adult |
| ! maybe aquarium/captive | usually reject |
| ! several species in title | check the right fish is the main subject |
| + iNaturalist community-verified | other naturalists agreed on the species: more likely correct (still look) |

---

## 4. The two special species

The game gives bonus points for recognising that these are the **same species**, so they need **both
variants** among their three photos.

| Species | Your 3 photos must include | What to look for |
|---|---|---|
| ***Chromis chromis*** (damselfish) | at least **1 adult + 1 juvenile** | adult: dark brown-black; juvenile: bright electric blue |
| ***Coris julis*** (rainbow wrasse) | at least **1 male + 1 female** | very different looks: the male is colourful with a broad orange zigzag band, the female is duller with a lighter stripe |
| ***Thalassoma pavo*** (ornate wrasse) | at least **1 male + 1 female** | the male is bright green-blue with orange and purple marks, the female is brownish-olive with a pale stripe along the side |

The book shows the variant stored for each photo ("stored: juvenile"). It can be wrong. If a photo's stored
variant is wrong (an "adult" photo that is clearly a juvenile, or a female labelled male), choose the right
one in the yellow **`variant_is`** column and pick the photo as usual. Leave `variant_is` empty otherwise.

---

## 5. The Google Sheet, column by column

| Column | Who fills it | Meaning |
|---|---|---|
| `image_id` | grey | the **#number** shown in the book |
| `species`, `stored_variant`, `warnings` | grey | what the system knows about the photo |
| `file (in retrieved/)` | grey | where the full-size photo is in the Drive folder (`images/<species>/<file>`) |
| `source_page` | grey | link to the original page, useful if you doubt the species |
| **`pick`** | **you** | the choice (section 2) |
| **`variant_is`** | **you** | only if the stored variant is wrong |
| `notes`, `reviewer` | you, optional | |

Other tabs: **Instructions** (a one-page summary), **Progress** (counts of your picks per species: the
"slots missing" column shows what is still left to do), **Clues** (the recognition clue for every species).

Handy: use the filter on the `species` column to show only the species you are working on.

---

## 6. Working together

- **Split the species** between reviewers (for example one takes species 1 to 10, the next 11 to 20) so
  nobody reviews the same photo twice. Write your name in `reviewer`.
- Everyone can edit the sheet at the same time. Do not sort or move rows.
- Do not edit the grey columns or the `image_id`: they are checked when the sheet is imported.

**Setup (project owner, once):** run `python main.py review export`, then upload to one Drive folder
the `retrieved/images/` folder, `review_book.pdf` and `image_review_sheet.xlsx` (open the xlsx with Google
Sheets and *Save as Google Sheets*). Share the **images folder and the book as Viewer** and the **sheet as
Editor**, to named people only (not "anyone with the link").

---

## 7. When you have finished

1. In Google Sheets: **File > Download > Microsoft Excel (.xlsx)**.
2. Send the file back (or save it as `retrieved/review/image_review_sheet.xlsx`).
3. The owner checks it: `python main.py review import --dry-run`, then applies it with
   `python main.py review import`. The report lists the species that still lack a photo, a variant, or a free slot.
4. Final cards: `python main.py cards` (uses your A, B, C picks, in that order).

If a species ends up with fewer than 3 usable photos, do not pick weak ones: write "need more photos" in the
notes. More candidates can be collected for it.

---

## Appendix: what each species looks like

Recognition clues from the master spreadsheet (Italian, as stored). The book prints the clue on every
species page. For doubtful cases use a reference such as [FishBase](https://www.fishbase.se/) or
[iNaturalist](https://www.inaturalist.org/).

| Species | English name | Clue |
|---|---|---|
| *Sparus aurata* | Gilthead seabream | Banda dorata tra gli occhi; macchia scura vicino all'opercolo. |
| *Oblada melanura* | Saddled seabream | Macchia nera a sella sul peduncolo caudale. |
| *Dicentrarchus labrax* | European seabass | Corpo allungato, bocca ampia, due pinne dorsali. |
| *Chromis chromis* | Damselfish | Adulto bruno-nero; giovane blu elettrico: stessa specie. |
| *Coris julis* | Mediterranean rainbow wrasse | Maschio e femmina hanno livree diverse; specie ermafrodita proterogina. |
| *Diplodus sargus* | White seabream | Corpo argenteo, barre verticali scure e fascia scura sulla coda. |
| *Diplodus vulgaris* | Common two-banded seabream | Due bande nere: dietro la testa e sul peduncolo caudale. |
| *Diplodus annularis* | Annular seabream | Piccolo sarago; macchia scura anulare alla base della coda, pinne spesso giallastre. |
| *Diplodus puntazzo* | Sharpsnout seabream | Muso appuntito e numerose linee/bande verticali nei giovani. |
| *Sarpa salpa* | Salema | Numerose linee longitudinali gialle sul corpo argenteo. |
| *Boops boops* | Bogue | Corpo affusolato argenteo con linee dorate longitudinali. |
| *Mullus surmuletus* | Striped red mullet | Barbigli sotto il mento; colorazione rossastra; cerca cibo sul fondo. |
| *Serranus cabrilla* | Comber | Bande verticali brune e corpo allungato. |
| *Serranus scriba* | Painted comber | Disegni blu/rossi sulla testa e macchia colorata sul ventre. |
| *Thalassoma pavo* | Ornate wrasse | Colori vivaci e disegni blu-verdi; dimorfismo sessuale. |
| *Symphodus tinca* | East Atlantic peacock wrasse | Labrido robusto, livrea variabile e marcature laterali. |
| *Symphodus mediterraneus* | Axillary wrasse | Macchia scura all'ascella della pinna pettorale, utile per riconoscerlo. |
| *Chelon labrosus* | Thicklip grey mullet | Labbro superiore spesso e corpo fusiforme grigio-argenteo. |
| *Atherina boyeri* | Big-scale sand smelt | Piccolo corpo traslucido con banda argentea laterale. |
| *Gobius auratus* | Golden goby | Piccolo ghiozzo bentonico; riconoscimento da forma, testa e colorazione. |
| *Tripterygion tripteronotum* | Red-black triplefin | Piccolo pesce posato sulle rocce; maschio con colorazione rossa/nera. |
| *Muraena helena* | Mediterranean moray | Corpo serpentiforme, maculato; spesso sporge da una tana. |
| *Scorpaena porcus* | Black scorpionfish | Testa spinosa, lembi cutanei e mimetismo sul fondo. |
| *Epinephelus marginatus* | Dusky grouper | Corpo robusto, bocca grande, pinne arrotondate; spesso vicino a tane. |
| *Dentex dentex* | Common dentex | Testa robusta, denti evidenti e corpo argenteo. |
| *Zeus faber* | John Dory | Corpo molto compresso e macchia scura circolare sui fianchi. |
| *Pagellus erythrinus* | Common pandora | Corpo rosato/argenteo, profilo tipico degli sparidi. |
| *Mullus barbatus* | Red mullet | Barbigli sotto il mento; muso e profilo diversi da *M. surmuletus*. |
| *Mugil cephalus* | Flathead grey mullet | Corpo robusto e testa appiattita; spesso in gruppi in bassofondo. |
| *Labrus merula* | Brown wrasse | Labrido robusto, spesso scuro, con labbra spesse. |

Some clues are short (for example *Gobius auratus*, *Pagellus erythrinus*): for those rely on a reference
rather than the clue alone.
