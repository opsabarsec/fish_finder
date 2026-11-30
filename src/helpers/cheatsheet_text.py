"""Cheat-sheet text for the 30 species: distinctive signs, habitat notes, depth and size.

Hand-written study notes (general field-guide knowledge, kept short and conservative), keyed by
scientific name. Habitat *associations* (primary/secondary) are not stored here: the renderer
reads them from the database so they always match the game. Edit this file, never the PDF.

``depth`` is the usual range in metres, ``size`` the usual adult length in cm, ``eaten`` whether it is commonly eaten (plate icon).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SpeciesNotes:
    signs: tuple[str, ...]
    habitat: str
    depth: str
    size: str
    caution: str = ""  # shown in red under the habitat notes (venomous / bites)
    eaten: bool = False  # commonly eaten in the Mediterranean: plate icon on the card


NOTES: dict[str, SpeciesNotes] = {
    "Sparus aurata": SpeciesNotes(
        eaten=True,
        signs=("Golden band between the eyes", "Dark spot at the top edge of the gill cover",
               "High, oval, silvery body"),
        habitat="Seagrass, sand and rocks; also lagoons", depth="0-30 m", size="30-50 cm"),
    "Oblada melanura": SpeciesNotes(
        eaten=True,
        signs=("Black \"saddle\" on the tail stalk", "Oval silvery body, thin dark lengthwise lines",
               "Small mouth, large eye"),
        habitat="Rocky shores and seagrass, in shoals near the surface", depth="0-30 m",
        size="15-25 cm"),
    "Dicentrarchus labrax": SpeciesNotes(
        eaten=True,
        signs=("Slender silver body, darker back", "Large mouth", "Two separate dorsal fins"),
        habitat="Coasts, lagoons and river mouths; rocky and sandy areas", depth="0-30 m",
        size="30-70 cm"),
    "Chromis chromis": SpeciesNotes(
        signs=("Adult: dark brown, darker scale edges", "Juvenile: bright electric blue",
               "Large eye, deeply forked tail"),
        habitat="Rocky reefs and boulders, in shoals above the bottom", depth="3-30 m",
        size="adult 8-15 cm, juvenile 3-6 cm"),
    "Coris julis": SpeciesNotes(
        signs=("Male: orange zigzag stripe, blue-green head", "Female: brownish, pale stripe on the side",
               "Pointed head, small mouth"),
        habitat="Rocks and seagrass; very common near the shore", depth="0-30 m",
        size="male up to 25 cm, female 12-18 cm"),
    "Diplodus sargus": SpeciesNotes(
        eaten=True,
        signs=("Silver-grey body with dark vertical bars", "Black band at the base of the tail",
               "Steep, pointed snout"),
        habitat="Rocky shores, even in breaking waves", depth="0-30 m", size="20-40 cm"),
    "Diplodus vulgaris": SpeciesNotes(
        eaten=True,
        signs=("Two black bands: behind the head and on the tail stalk", "Golden-silver oval body",
               "Dark band on the head, behind the eye"),
        habitat="Rocks and seagrass edges", depth="1-40 m", size="15-30 cm"),
    "Diplodus annularis": SpeciesNotes(
        eaten=True,
        signs=("Small, deep, silvery body", "Dark ring-shaped spot at the tail base",
               "Yellowish fins"),
        habitat="Seagrass meadows and sandy bottoms", depth="0-30 m", size="12-18 cm"),
    "Diplodus puntazzo": SpeciesNotes(
        eaten=True,
        signs=("Long, pointed, protruding snout", "Vertical dark bars, black ring at the tail base",
               "Front teeth like incisors"),
        habitat="Rocky coasts and sandy patches; less common", depth="0-30 m", size="25-40 cm"),
    "Sarpa salpa": SpeciesNotes(
        signs=("8-10 golden lengthwise stripes on a silver-grey body", "Small mouth, dark spot at the pectoral fin base",
               "Grazes algae in large shoals"),
        habitat="Seagrass and algae-covered rocks", depth="0-30 m", size="25-40 cm"),
    "Boops boops": SpeciesNotes(
        eaten=True,
        signs=("Slender, spindle-shaped body", "Golden lengthwise lines on silver",
               "Large eye; always in shoals"),
        habitat="Open water above seagrass and sand", depth="0-50 m", size="15-25 cm"),
    "Mullus surmuletus": SpeciesNotes(
        eaten=True,
        signs=("Two long barbels under the chin", "Reddish-brown body, dark lengthwise stripes",
               "Long, gently sloping snout"),
        habitat="Rocks, seagrass and sand; digs for food", depth="3-30 m", size="15-30 cm"),
    "Serranus cabrilla": SpeciesNotes(
        signs=("Elongated body with brown vertical bars", "Fine orange-brown lengthwise lines",
               "Large mouth"),
        habitat="Rocky bottoms and seagrass edges", depth="5-40 m", size="15-25 cm"),
    "Serranus scriba": SpeciesNotes(
        signs=("Blue and red wavy lines on the head", "Brown vertical bars on the body",
               "Pale blue-white patch on the belly"),
        habitat="Rocks and seagrass; rests on the bottom", depth="0-30 m", size="15-25 cm"),
    "Thalassoma pavo": SpeciesNotes(
        signs=("Marked sexual dimorphism",
               "Male: bright green-blue with orange and purple marks",
               "Female: brownish-olive, pale stripe along the side"),
        habitat="Warm, sunlit rocky reefs with algae", depth="0-20 m", size="12-20 cm"),
    "Symphodus tinca": SpeciesNotes(
        signs=("Robust body, pointed snout", "Greenish-brown, reddish belly; male bluish-green",
               "Often a dark spot at the tail base"),
        habitat="Seagrass meadows and algae-covered rocks", depth="1-30 m", size="20-25 cm"),
    "Symphodus mediterraneus": SpeciesNotes(
        signs=("Dark spot in the \"armpit\" of the pectoral fin", "Small, slender body, pointed head",
               "Greenish-brown, male with bluish fins"),
        habitat="Rocks and seagrass, close to cover", depth="1-30 m", size="10-15 cm"),
    "Chelon labrosus": SpeciesNotes(
        eaten=True,
        signs=("Thick upper lip", "Spindle-shaped, grey-silver body with faint stripes",
               "Two short dorsal fins"),
        habitat="Harbours, estuaries, sandy and rocky coasts", depth="0-10 m", size="30-50 cm"),
    "Atherina boyeri": SpeciesNotes(
        eaten=True,
        signs=("Tiny, slender, translucent body", "Silver band along the side",
               "Large eye; always in dense shoals"),
        habitat="Sheltered shallow water, lagoons and harbours", depth="0-5 m", size="8-10 cm"),
    "Gobius auratus": SpeciesNotes(
        signs=("Small bottom-sitting goby, big head", "Eyes high on the head",
               "Pelvic fins joined into a sucker disc"),
        habitat="Rocky and sandy-muddy bottoms; hard to spot", depth="10-50 m", size="6-12 cm"),
    "Tripterygion tripteronotum": SpeciesNotes(
        signs=("Tiny, perched on rocks", "Three separate dorsal fins",
               "Male: black front, red-orange rear in spring"),
        habitat="Shallow rocks, just below the surface", depth="0-5 m", size="4-6 cm"),
    "Muraena helena": SpeciesNotes(
        signs=("Snake-like body, no pectoral fins", "Mottled brown and yellow",
               "Gaping mouth, only the head out of a hole"),
        habitat="Rocky crevices and caves", depth="3-50 m", size="80-150 cm",
        caution="Strong bite: never touch or feed."),
    "Scorpaena porcus": SpeciesNotes(
        eaten=True,
        signs=("Spiny head with skin flaps", "Mottled brown-red camouflage",
               "Sits motionless on the bottom"),
        habitat="Rocks, seagrass and rubble", depth="0-30 m", size="15-25 cm",
        caution="Venomous spines: never touch."),
    "Epinephelus marginatus": SpeciesNotes(
        signs=("Stout body, huge mouth", "Brown with pale irregular blotches",
               "Rounded fins, lower jaw sticks out"),
        habitat="Rocky caves and ledges; best seen in protected areas", depth="8-50 m",
        size="50-100 cm"),
    "Dentex dentex": SpeciesNotes(
        eaten=True,
        signs=("Robust silver-pink body", "Steep forehead in adults, strong canine teeth",
               "Young: dark spots on the sides"),
        habitat="Rocky drop-offs; an occasional sighting", depth="5-50 m", size="30-70 cm"),
    "Zeus faber": SpeciesNotes(
        eaten=True,
        signs=("Very flat, disc-shaped body", "Large dark round spot ringed in pale on each side",
               "Long filaments on the dorsal fin"),
        habitat="Sandy and muddy bottoms; usually deeper", depth="10-100 m", size="25-40 cm"),
    "Pagellus erythrinus": SpeciesNotes(
        eaten=True,
        signs=("Pink to reddish body, silvery belly", "Large eye, small pointed mouth",
               "Typical sea-bream outline"),
        habitat="Sand, mud and seagrass edges", depth="10-60 m", size="20-35 cm"),
    "Mullus barbatus": SpeciesNotes(
        eaten=True,
        signs=("Two barbels under the chin", "Plain pale pink-red body, no stripes",
               "Steep, blunt snout"),
        habitat="Sandy and muddy bottoms; digs for food", depth="5-100 m", size="15-25 cm"),
    "Mugil cephalus": SpeciesNotes(
        eaten=True,
        signs=("Robust body, flattened head", "Silver, 6-7 dark lengthwise stripes",
               "Eyes covered by a fatty eyelid"),
        habitat="Shallow coasts, lagoons, estuaries and harbours, in groups", depth="0-20 m",
        size="30-50 cm"),
    "Labrus merula": SpeciesNotes(
        signs=("Robust, dark brown to blue-black body", "Thick lips",
               "Rounded tail"),
        habitat="Rocky bottoms with algae; shy", depth="1-30 m", size="20-40 cm"),
}
