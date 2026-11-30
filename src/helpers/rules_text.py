"""Text of the game rules in English, Italian and French.

The three versions have the same twelve sections in the same order and describe the cards exactly
as they are printed (see ``make_cards.py``):

- 30 name cards (latin name, then English / French / Italian names; no habitat),
- 90 photo cards (3 per species) with a QR code on the back,
- 4 double-sided environment cards (illustration on the front, hidden species list on the back),
- 124 cards in total.

If the rules or the cards change, change all three languages together.

Terminology: the environment cards are printed in Italian/English (Rocce / Rocky shores ...). The
French text links the French names to those card titles in the contents section.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

FISH_GAME_DIR = Path(__file__).resolve().parents[2] / "fish_game"


@dataclass(frozen=True)
class Rules:
    code: str
    filename: str
    title: str
    subtitle: str
    sections: tuple[tuple[str, str], ...]
    note: str
    document_title: str


ENGLISH = Rules(
    code="en",
    filename="Rules_Mediterranean_Fish_Game_EN_A4.pdf",
    document_title="Mediterranean Fish - Rules",
    title="MEDITERRANEAN FISH",
    subtitle="Rules • Memory, identification and habitats",
    sections=(
        (
            "AIM",
            "Identify Mediterranean fish from different photographs, match each image to its "
            "scientific name, and place it in the correct habitat. The highest-scoring player wins.",
        ),
        (
            "CONTENTS",
            "30 name cards (one per species: the scientific name, with the English, French and "
            "Italian common names); 90 photo cards (three per species), each with a QR code on the "
            "back; 4 double-sided environment cards (Rocky shores, Posidonia meadows, Sandy "
            "bottoms, Open water), with an illustration on the front and the list of associated "
            "species on the back. 124 cards in total.",
        ),
        (
            "SET-UP",
            "Shuffle the 90 photo cards and place them face down. Put the 30 name cards face up in "
            "a reference area, or face down for expert mode. Place the 4 environment cards "
            "illustration side up; the species list on the back of each card stays hidden.",
        ),
        (
            "A TURN",
            "Turn over one photo card, identify the fish and match it to the name card showing the "
            "correct scientific name. In beginner mode, name cards remain face up; in expert mode, "
            "players must recall the name without help. Name cards show names only, not habitats: "
            "the environment is a second, separate guess.",
        ),
        (
            "PLACE THE FISH IN ITS HABITAT",
            "After matching the name, place the photo under the environment card you think is "
            "correct. The primary habitat awards H points (Rocky shores 1; Sandy bottoms 2; Open "
            "water 2; Posidonia 3). A valid secondary habitat awards +1 habitat point. An unrelated "
            "habitat awards 0 habitat points. The list on the back of each environment card shows "
            "which species belong there (primary habitat in bold, secondary habitats marked with "
            "o): a species may appear in more than one habitat.",
        ),
        (
            "CHECKING THE ANSWERS",
            "Make both guesses, species and environment, before checking. To check, scan the QR "
            "code on the back of the photo card with any phone: it shows the scientific name, the "
            "common names and the habitats (the primary habitat is marked \"main\"). The list on "
            "the back of the environment card gives the same associations. The QR code is for "
            "checking only: do not scan it before the photo has been placed.",
        ),
        (
            "THREE PHOTOS PER SPECIES",
            "Each species has three genuinely different photographs. Its name card stays in play "
            "and can collect all three matching photos: side profile, behaviour/habitat, and a "
            "detail or size/colour variation.",
        ),
        (
            "SCORING",
            "For each photo: E + I + habitat points. E = encounter frequency (1 very common, 2 "
            "common, 3 occasional, 4 uncommon). I = identification difficulty (1 very easy, 2 easy, "
            "3 medium, 4 difficult). Primary habitat: H (1–3 points according to habitat); valid "
            "secondary habitat: +1; unrelated habitat: 0. Second and third photos of the same "
            "species: +2 bonus points each. These are provisional game values, not scientific "
            "abundance measurements.",
        ),
        (
            "BIOLOGY BONUSES",
            "+3: recognise adult and juvenile Chromis chromis as the same species. +3: distinguish "
            "male and female Coris julis and recognise them as the same species. +2: explain one "
            "feature that separates the fish from a similar species. Each bonus can be scored once "
            "per challenge.",
        ),
        (
            "WINNING AND GAME LENGTH",
            "The highest score wins after all photos have been matched. Short game: choose 10 "
            "species (30 photos). Full game: 30 species (90 photos).",
        ),
        (
            "EASY MODE (CHEAT SHEETS ONLY)",
            "For beginners and younger players. Leave the 30 name cards in the box and play with "
            "the cheat sheets instead (one entry per species: photo, scientific name, English, "
            "French and Italian names, distinctive signs and habitat). Set-up and turns are as "
            "above, but you identify the fish by looking it up on the cheat sheets, using its "
            "photo and distinctive signs, rather than matching a name card. The cheat sheets also "
            "show the habitat, so place the photo under an environment card before you read the "
            "Habitat panel (cover it if needed): the environment stays a separate guess. Scoring, "
            "checking with the QR code and bonuses are unchanged.",
        ),
        (
            "NATURAL HISTORY NOTE",
            "Adult and juvenile damselfish, and male and female rainbow wrasse, are different "
            "appearances of the same species. The four environments are teaching categories: many "
            "fish use more than one habitat and may change habitat as they grow.",
        ),
    ),
    note=(
        "Nota editoriale: prima della stampa definitiva, verificare tassonomia e nomi comuni "
        "locali. Usare fotografie reali con licenza di riutilizzo verificata e crediti del "
        "fotografo. / Editorial note: verify taxonomy and local common names; use real photographs "
        "with verified reuse licences and photographer credits."
    ),
)


ITALIAN = Rules(
    code="it",
    filename="Regolamento_Pesci_Mediterraneo_IT_A4.pdf",
    document_title="Pesci del mar Mediterraneo - Regolamento",
    title="PESCI DEL MAR MEDITERRANEO",
    subtitle="Regolamento • Memory, riconoscimento e habitat",
    sections=(
        (
            "OBIETTIVO",
            "Riconoscere i pesci mediterranei da fotografie diverse, abbinarli al nome scientifico "
            "e collocarli nell’ambiente corretto. Vince chi totalizza più punti.",
        ),
        (
            "CONTENUTO",
            "30 carte nome (una per specie: il nome scientifico, con i nomi comuni in inglese, "
            "francese e italiano); 90 carte fotografiche (3 per specie), ciascuna con un codice QR "
            "sul retro; 4 carte ambiente fronte-retro (Rocce, Praterie di Posidonia, Fondi "
            "sabbiosi, Acque libere), con un’illustrazione sul fronte e l’elenco delle specie "
            "associate sul retro. In totale 124 carte.",
        ),
        (
            "PREPARAZIONE",
            "Mescolate le 90 carte foto e disponetele coperte. Disponete le 30 carte nome scoperte "
            "in una zona di consultazione, oppure coperte per la modalità esperti. Disponete le 4 "
            "carte ambiente con l’illustrazione visibile; l’elenco delle specie sul retro di "
            "ciascuna carta resta nascosto.",
        ),
        (
            "TURNO",
            "Il giocatore gira una carta foto, identifica il pesce e la abbina alla carta nome con "
            "il nome scientifico corretto. In modalità principianti, le carte nome restano "
            "scoperte; in modalità esperti, il giocatore deve ricordare il nome senza aiuto. Le "
            "carte nome mostrano solo i nomi, non gli habitat: l’ambiente è una seconda scelta, "
            "indipendente.",
        ),
        (
            "COLLOCAZIONE NELL’HABITAT",
            "Dopo l’abbinamento, il giocatore colloca la foto sotto la carta ambiente che ritiene "
            "corretta. L’habitat primario assegna i punti H (Rocce 1; Fondi sabbiosi 2; Acque "
            "libere 2; Posidonia 3). Un habitat secondario valido assegna +1 punto habitat. Un "
            "habitat non associato assegna 0 punti habitat. L’elenco sul retro di ogni carta "
            "ambiente mostra le specie che vi appartengono (habitat primario in grassetto, "
            "secondari contrassegnati da o): una specie può comparire in più ambienti.",
        ),
        (
            "VERIFICA DELLE RISPOSTE",
            "Fate entrambe le scelte, specie e ambiente, prima di controllare. Per verificare, "
            "inquadrate con uno smartphone il codice QR sul retro della carta foto: mostra il nome "
            "scientifico, i nomi comuni e gli habitat (l’habitat primario è indicato con "
            "\"main\"). L’elenco sul retro della carta ambiente riporta le stesse associazioni. Il "
            "codice QR serve solo per il controllo: non inquadratelo prima di aver collocato la "
            "foto.",
        ),
        (
            "TRE FOTO PER SPECIE",
            "Ogni specie ha tre fotografie realmente diverse. La carta nome resta in gioco e può "
            "raccogliere tutte e tre le fotografie corrispondenti: profilo, comportamento/habitat "
            "e dettaglio o variante di taglia/colore.",
        ),
        (
            "PUNTEGGIO",
            "Per ogni foto: E + I + punti habitat. E = frequenza d’incontro (1 molto comune, 2 "
            "comune, 3 occasionale, 4 rara). I = difficoltà di riconoscimento (1 molto facile, 2 "
            "facile, 3 media, 4 difficile). Habitat primario: H (1–3 punti secondo l’ambiente); "
            "habitat secondario valido: +1; habitat non associato: 0. Seconda e terza foto della "
            "stessa specie: +2 punti bonus ciascuna. I valori sono provvisori per il gioco, non "
            "misure scientifiche di abbondanza.",
        ),
        (
            "BONUS BIOLOGICI",
            "+3: riconoscere adulto e giovane di Chromis chromis come la stessa specie. +3: "
            "distinguere maschio e femmina di Coris julis e riconoscerli come la stessa specie. "
            "+2: spiegare una caratteristica che distingue il pesce da una specie simile. Ogni "
            "bonus si assegna una sola volta per sfida.",
        ),
        (
            "VITTORIA E DURATA",
            "Vince chi totalizza più punti dopo l’abbinamento delle fotografie. Partita breve: "
            "scegliete 10 specie (30 foto). Partita completa: 30 specie (90 foto).",
        ),
        (
            "MODALITÀ FACILE (SOLO SCHEDE)",
            "Per principianti e giocatori più giovani. Lasciate le 30 carte nome nella scatola e "
            "giocate con le schede riassuntive (una per specie: foto, nome scientifico, nomi in "
            "inglese, francese e italiano, segni distintivi e habitat). Preparazione e turni sono "
            "come sopra, ma il pesce si identifica cercandolo nelle schede, usando la foto e i "
            "segni distintivi, invece di abbinare una carta nome. Le schede mostrano anche "
            "l’habitat: collocate la foto sotto una carta ambiente prima di leggere il riquadro "
            "Habitat (copritelo se serve): l’ambiente resta una scelta separata. Punteggio, "
            "verifica con il codice QR e bonus non cambiano.",
        ),
        (
            "NOTA NATURALISTICA",
            "Castagnola adulta/giovane e donzella maschio/femmina sono varianti della stessa "
            "specie. I quattro ambienti sono categorie didattiche: molte specie usano più habitat "
            "e possono cambiare ambiente durante la crescita.",
        ),
    ),
    note=ENGLISH.note,
)


FRENCH = Rules(
    code="fr",
    filename="Regles_Poissons_Mediterranee_FR_A4.pdf",
    document_title="Poissons de Méditerranée - Règles du jeu",
    title="POISSONS DE MÉDITERRANÉE",
    subtitle="Règles • Mémoire, identification et habitats",
    sections=(
        (
            "BUT DU JEU",
            "Identifier des poissons méditerranéens à partir de photographies différentes, associer "
            "chaque image à son nom scientifique et la placer dans le bon habitat. Le joueur qui "
            "totalise le plus de points gagne.",
        ),
        (
            "CONTENU",
            "30 cartes nom (une par espèce : le nom scientifique, avec les noms communs en anglais, "
            "français et italien) ; 90 cartes photo (trois par espèce), chacune avec un code QR au "
            "dos ; 4 cartes environnement recto-verso (Côtes rocheuses = Rocce, Herbiers de "
            "posidonie = Praterie di Posidonia, Fonds sableux = Fondi sabbiosi, Pleine eau = Acque "
            "libere), avec une illustration au recto et la liste des espèces associées au verso. "
            "124 cartes au total.",
        ),
        (
            "MISE EN PLACE",
            "Mélangez les 90 cartes photo et posez-les face cachée. Placez les 30 cartes nom face "
            "visible dans une zone de référence, ou face cachée pour le mode expert. Disposez les 4 "
            "cartes environnement côté illustration visible ; la liste d'espèces au verso de "
            "chaque carte reste cachée.",
        ),
        (
            "UN TOUR",
            "Retournez une carte photo, identifiez le poisson et associez-le à la carte nom portant "
            "le bon nom scientifique. En mode débutant, les cartes nom restent face visible ; en "
            "mode expert, les joueurs doivent retrouver le nom de mémoire, sans aide. Les cartes "
            "nom n'indiquent que des noms, pas les habitats : l'environnement est un second choix, "
            "indépendant.",
        ),
        (
            "PLACER LE POISSON DANS SON HABITAT",
            "Après avoir associé le nom, placez la photo sous la carte environnement que vous "
            "jugez correcte. L'habitat principal rapporte H points (Côtes rocheuses 1 ; Fonds "
            "sableux 2 ; Pleine eau 2 ; Posidonie 3). Un habitat secondaire valide rapporte +1 "
            "point d'habitat. Un habitat sans rapport avec l'espèce rapporte 0 point d'habitat. La "
            "liste au verso de chaque carte environnement indique les espèces qui y appartiennent "
            "(habitat principal en gras, habitats secondaires marqués d'un o) : une espèce peut "
            "apparaître dans plusieurs habitats.",
        ),
        (
            "VÉRIFIER LES RÉPONSES",
            "Faites les deux choix, espèce et environnement, avant de vérifier. Pour vérifier, "
            "scannez avec un téléphone le code QR au dos de la carte photo : il affiche le nom "
            "scientifique, les noms communs et les habitats (l'habitat principal est indiqué par "
            "\"main\"). La liste au verso de la carte environnement donne les mêmes associations. "
            "Le code QR sert uniquement à vérifier : ne le scannez pas avant d'avoir placé la "
            "photo.",
        ),
        (
            "TROIS PHOTOS PAR ESPÈCE",
            "Chaque espèce possède trois photographies réellement différentes. Sa carte nom reste "
            "en jeu et peut recueillir ses trois photos : profil de côté, comportement/habitat, et "
            "un détail ou une variation de taille/couleur.",
        ),
        (
            "SCORE",
            "Pour chaque photo : E + I + points d'habitat. E = fréquence de rencontre (1 très "
            "commune, 2 commune, 3 occasionnelle, 4 peu commune). I = difficulté d'identification "
            "(1 très facile, 2 facile, 3 moyenne, 4 difficile). Habitat principal : H (1 à 3 "
            "points selon l'habitat) ; habitat secondaire valide : +1 ; habitat sans rapport : 0. "
            "Les deuxième et troisième photos d'une même espèce rapportent chacune +2 points de "
            "bonus. Ces valeurs sont provisoires, propres au jeu, et ne mesurent pas l'abondance "
            "scientifique des espèces.",
        ),
        (
            "BONUS DE BIOLOGIE",
            "+3 : reconnaître l'adulte et le juvénile de Chromis chromis comme une seule et même "
            "espèce. +3 : distinguer le mâle et la femelle de Coris julis et les reconnaître comme "
            "une seule et même espèce. +2 : expliquer un critère qui distingue le poisson d'une "
            "espèce proche. Chaque bonus ne peut être marqué qu'une seule fois par défi.",
        ),
        (
            "VICTOIRE ET DURÉE DE LA PARTIE",
            "Le meilleur score l'emporte une fois toutes les photos associées. Partie courte : "
            "choisissez 10 espèces (30 photos). Partie complète : 30 espèces (90 photos).",
        ),
        (
            "MODE FACILE (FICHES SEULEMENT)",
            "Pour les débutants et les plus jeunes. Laissez les 30 cartes nom dans la boîte et "
            "jouez avec les fiches récapitulatives (une entrée par espèce : photo, nom "
            "scientifique, noms en anglais, français et italien, signes distinctifs et habitat). "
            "La mise en place et les tours sont les mêmes, mais on identifie le poisson en le "
            "cherchant sur les fiches, grâce à sa photo et à ses signes distinctifs, au lieu de "
            "l'associer à une carte nom. Les fiches indiquent aussi l'habitat : placez la photo "
            "sous une carte environnement avant de lire l'encadré Habitat (cachez-le si "
            "besoin) : l'environnement reste un choix séparé. Le score, la vérification par code "
            "QR et les bonus ne changent pas.",
        ),
        (
            "NOTE NATURALISTE",
            "La castagnole adulte et juvénile, ainsi que la girelle mâle et femelle, sont des "
            "aspects différents d'une même espèce. Les quatre environnements sont des catégories "
            "pédagogiques : de nombreux poissons utilisent plusieurs habitats et peuvent en "
            "changer en grandissant.",
        ),
    ),
    note=(
        "Note éditoriale : avant l'impression définitive, vérifier la taxonomie et les noms "
        "communs locaux. Utiliser de vraies photographies dont la licence de réutilisation est "
        "vérifiée, avec les crédits des photographes."
    ),
)

ALL_RULES = (ENGLISH, ITALIAN, FRENCH)
