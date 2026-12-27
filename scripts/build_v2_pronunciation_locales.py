#!/usr/bin/env python3
"""Build and verify localized bundles for Skandisk v2 pronunciation (`locales/v2-pronunciation/`)."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "learner-site" / "data" / "v2-pronunciation.json"
OUT_DIR = ROOT / "learner-site" / "locales" / "v2-pronunciation"
LOCALES = ("project", "sv", "da", "nb")

CLAIM_BOUNDARY_TEMPLATES = {
    "project": "Norskforankret tydelig IPA-guide fra Skandisk v2-ordboken ({count} begreper). IPA-mål og syntetiske Piper TTS-klipp er automatiske utkast og er ennå ikke validert av morsmålstalere.",
    "sv": "Norskförankrad tydlig IPA-guide från Skandisk v2-ordboken ({count} begrepp). IPA-mål och syntetiska Piper TTS-klipp är automatiska utkast och har ännu inte granskats av modersmålstalare.",
    "da": "Norskforankret tydelig IPA-guide fra Skandisk v2-ordbogen ({count} begreber). IPA-mål og syntetiske Piper TTS-klip er automatiske udkast og er endnu ikke valideret af modersmålstalere.",
    "nb": "Norskforankret tydelig IPA-guide fra Skandisk v2-ordboken ({count} begreper). IPA-mål og syntetiske Piper TTS-klipp er automatiske utkast og er ennå ikke validert av morsmålstalere.",
}


def format_concept_count(locale: str, count: int) -> str:
    formatted = f"{count:,}"
    if locale == "da":
        return formatted.replace(",", ".")
    return formatted.replace(",", " ")

RULES: dict[str, dict[str, tuple[str, str]]] = {
    "anchor": {
        "project": (
            "Norskforankret tydelig uttale",
            "Hvert ord i Skandisk v2 har et tydelig uttalt, norskforankret IPA-mål. Verken svensk/norsk tonelag eller dansk stød kreves.",
        ),
        "sv": (
            "Norskförankrat tydligt uttal",
            "Varje ord i Skandisk v2 har ett tydligt uttalat, norskförankrat IPA-mål. Varken svensk/norsk ordaccent (tonalitet) eller dansk stød krävs.",
        ),
        "da": (
            "Norskforankret tydelig udtale",
            "Hvert ord i Skandisk v2 har et tydeligt udtalt, norskforankret IPA-mål. Hverken svensk/norsk ordaccent eller dansk stød kræves.",
        ),
        "nb": (
            "Norskforankret tydelig uttale",
            "Hvert ord i Skandisk v2 har ett tydelig uttalt, norskforankret IPA-mål. Verken svensk/norsk tonelag eller dansk stød kreves.",
        ),
    },
    "orthography": {
        "project": (
            "å æ ø og å ä ö uttales likt",
            "Om et ord skrives med norsk/dansk å æ ø eller svensk å ä ö (f.eks. køre / köre, være / väre), er uttalen helt den samme.",
        ),
        "sv": (
            "å æ ø och å ä ö uttalas likadant",
            "Oavsett om ett ord skrivs med norsk/dansk å æ ø eller svensk å ä ö (t.ex. køre / köre, være / väre) är uttalet exakt detsamma.",
        ),
        "da": (
            "å æ ø og å ä ö udtales ens",
            "Uanset om et ord skrives med norsk/dansk å æ ø eller svensk å ä ö (fx køre / köre, være / väre), er udtalen den samme.",
        ),
        "nb": (
            "å æ ø og å ä ö uttales likt",
            "Enten et ord skrives med norsk/dansk å æ ø eller svensk å ä ö (f.eks. køre / köre, være / väre), er uttalen helt lik.",
        ),
    },
    "soft-k": {
        "project": (
            "Myk k foran fremre vokaler: /kj/ (godkjent: [ç, ɕ, kʲ])",
            "I hjemlige ord uttales k foran i, y, ø/ö eller ei/øy som /kj/. Norsk [ç], svensk [ɕ] og palatalisert [kʲ] er alle godkjente talervarianter.",
        ),
        "sv": (
            "Mjukt k före främre vokaler: /kj/ (godkänt: [ç, ɕ, kʲ])",
            "I inhemska ord uttalas k före i, y, ø/ö eller ei/øy som /kj/. Norskt [ç], svenskt [ɕ] och palataliserat [kʲ] är alla godkända talarvarianter.",
        ),
        "da": (
            "Blødt k foran fortungevokaler: /kj/ (godkendt: [ç, ɕ, kʲ])",
            "I hjemlige ord udtales k foran i, y, ø/ö eller ei/øy som /kj/. Norsk [ç], svensk [ɕ] og palataliseret [kʲ] er alle godkendte talervarianter.",
        ),
        "nb": (
            "Myk k foran fremre vokaler: /kj/ (godkjent: [ç, ɕ, kʲ])",
            "I hjemlige ord uttales k foran i, y, ø/ö eller ei/øy som /kj/. Norsk [ç], svensk [ɕ] og palatalisert [kʲ] er alle godkjente talervarianter.",
        ),
    },
    "soft-g": {
        "project": (
            "Myk g foran fremre vokaler: /j/ (godkjent: [ɡ])",
            "I hjemlige ord uttales g foran i, y, ø/ö eller ei/øy som /j/. Hard [ɡ] er en godkjent talervariant.",
        ),
        "sv": (
            "Mjukt g före främre vokaler: /j/ (godkänt: [ɡ])",
            "I inhemska ord uttalas g före i, y, ø/ö eller ei/øy som /j/. Hårt [ɡ] är en godkänd talarvariant.",
        ),
        "da": (
            "Blødt g foran fortungevokaler: /j/ (godkendt: [ɡ])",
            "I hjemlige ord udtales g foran i, y, ø/ö eller ei/øy som /j/. Hårdt [ɡ] er en godkendt talervariant.",
        ),
        "nb": (
            "Myk g foran fremre vokaler: /j/ (godkjent: [ɡ])",
            "I hjemlige ord uttales g foran i, y, ø/ö eller ei/øy som /j/. Hard [ɡ] er en godkjent talervariant.",
        ),
    },
    "soft-sk": {
        "project": (
            "Hjemlig sk + fremre vokal: /ʃ/ (lånord beholder hard /sk/)",
            "Hjemlige ord med sk foran e/æ/i/y/ø/øy bruker /ʃ/ (med [sk] godkjent i sk+e/æ). Internasjonale lånord beholder hard /sk/.",
        ),
        "sv": (
            "Inhemskt sk + främre vokal: /ʃ/ (lånord behåller hårt /sk/)",
            "Inhemska ord med sk före e/æ/i/y/ø/øy använder /ʃ/ (med [sk] godkänt i sk+e/æ). Internationella lånord behåller hårt /sk/.",
        ),
        "da": (
            "Hjemligt sk + fortungevokal: /ʃ/ (låneord beholder hårdt /sk/)",
            "Hjemlige ord med sk foran e/æ/i/y/ø/øy bruger /ʃ/ (med [sk] godkendt i sk+e/æ). Internationale låneord beholder hårdt /sk/.",
        ),
        "nb": (
            "Hjemlig sk + fremre vokal: /ʃ/ (lånord beholder hard /sk/)",
            "Hjemlige ord med sk foran e/æ/i/y/ø/øy bruker /ʃ/ (med [sk] godkjent i sk+e/æ). Internasjonale lånord beholder hard /sk/.",
        ),
    },
    "length-stress": {
        "project": (
            "Trykk og vokallengde",
            "ˈ markerer hovedtrykk, ˌ markerer bitrykk, og ː markerer lang vokal. Utrykt -e i slutten av ord uttales som schwa /ə/.",
        ),
        "sv": (
            "Betoning och vokallängd",
            "ˈ markerar huvudbetoning, ˌ markerar bibetoning och ː markerar lång vokal. Obetonat slut-e uttalas som schwa /ə/.",
        ),
        "da": (
            "Tryk og vokallængde",
            "ˈ markerer hovedtryk, ˌ markerer bitryk, og ː markerer lang vokal. Utrykt udlydende -e udtales som schwa /ə/.",
        ),
        "nb": (
            "Trykk og vokallengde",
            "ˈ markerer hovedtrykk, ˌ markerer bitrykk, og ː markerer lang vokal. Utrykt -e i utlyd uttales som schwa /ə/.",
        ),
    },
}

# All 33 active IPA categories: ipa -> locale -> (plain_name, how_to_make, common_confusion)
PHONEMES: dict[str, dict[str, tuple[str, str, str]]] = {
    "i": {
        "project": ("trang fremre urundet vokal", "Løft tungen høyt og frem; hold leppene urundet, som i «tid» /tiː/.", "ɪ er kortere og litt lavere."),
        "sv": ("sluten främre orundad vokal", "Lyft tungan högt och framåt; håll läpparna orundade, som i «tid» /tiː/.", "ɪ är kortare och något lägre."),
        "da": ("lukket urundet fortungevokal", "Løft tungen højt og frem; hold læberne urundede, som i «tid» /tiː/.", "ɪ er kortere og lidt lavere."),
        "nb": ("trang fremre urundet vokal", "Løft tungen høyt og frem; hold leppene urundet, som i «tid» /tiː/.", "ɪ er kortere og litt lavere."),
    },
    "ɪ": {
        "project": ("halvtrang fremre urundet vokal", "Hold tungen høyt og fremme, litt mer avslappet enn /i/, som i «min» /mɪn/.", "i er høyere og oftest lang (/iː/)."),
        "sv": ("nästan sluten främre orundad vokal", "Håll tungan högt och framåt, något mer avslappnad än /i/, som i «min» /mɪn/.", "i är högre och oftast lång (/iː/)."),
        "da": ("næsten lukket urundet fortungevokal", "Hold tungen højt og fremme, lidt mere afslappet end /i/, som i «min» /mɪn/.", "i er højere og oftest lang (/iː/)."),
        "nb": ("halvtrang fremre urundet vokal", "Hold tungen høyt og fremme, litt mer avslappet enn /i/, som i «min» /mɪn/.", "i er høyere og oftest lang (/iː/)."),
    },
    "e": {
        "project": ("halvtrang fremre urundet e-vokal", "Plasser tungen fremme i middels høy stilling med urundede lepper, som i «del» /deːl/.", "ɛ er mer åpen."),
        "sv": ("halvsluten främre orundad vokal", "Placera tungan framåt på medelhög nivå med orundade läppar, som i «del» /deːl/.", "ɛ är öppnare."),
        "da": ("halvlukket urundet fortungevokal", "Placér tungen fremme i mellemhøj stilling med urundede læber, som i «del» /deːl/.", "ɛ er mere åben."),
        "nb": ("halvtrang fremre urundet e-vokal", "Plasser tungen fremme i middels høy stilling med urundede lepper, som i «del» /deːl/.", "ɛ er mer åpen."),
    },
    "ɛ": {
        "project": ("halvåpen fremre urundet vokal", "Senk fremre del av tungen til middels lav stilling med urundede lepper, som i «den» /dɛn/.", "e er høyere; æ er mer åpen."),
        "sv": ("halvöppen främre orundad vokal", "Sänk främre delen av tungan till medellåg nivå med orundade läppar, som i «den» /dɛn/.", "e är högre; æ är öppnare."),
        "da": ("halvåben urundet fortungevokal", "Sænk den forreste del af tungen til mellemlav stilling med urundede læber, som i «den» /dɛn/.", "e er højere; æ er mere åben."),
        "nb": ("halvåpen fremre urundet vokal", "Senk fremre del av tungen til middels lav stilling med urundede lepper, som i «den» /dɛn/.", "e er høyere; æ er mer åpen."),
    },
    "æ": {
        "project": ("åpen fremre urundet vokal", "Åpne munnen bredere enn for /ɛ/ med tungen fremme, som i «være» /ˈvæː.rə/.", "ɛ er litt høyere; ɑ ligger lenger bak."),
        "sv": ("nästan öppen främre orundad vokal", "Öppna munnen mer än för /ɛ/ med tungan framåt, som i «være» /ˈvæː.rə/.", "ɛ är något högre; ɑ ligger längre bak."),
        "da": ("næsten åben urundet fortungevokal", "Åbn munden mere end ved /ɛ/ med tungen fremme, som i «være» /ˈvæː.rə/.", "ɛ er lidt højere; ɑ ligger længere tilbage."),
        "nb": ("åpen fremre urundet vokal", "Åpne munnen bredere enn for /ɛ/ med tungen fremme, som i «være» /ˈvæː.rə/.", "ɛ er litt høyere; ɑ ligger lenger bak."),
    },
    "y": {
        "project": ("trang fremre rundet vokal", "Si /i/ med tungen høyt og fremme, og rund leppene tydelig, som i «by» /byː/.", "i har urundede lepper; ʉ er sentral."),
        "sv": ("sluten främre rundad vokal", "Säg /i/ med tungan högt och framåt och runda läpparna tydligt, som i «by» /byː/.", "i har orundade läppar; ʉ är central."),
        "da": ("lukket rundet fortungevokal", "Sig /i/ med tungen højt og fremme, og rund læberne tydeligt, som i «by» /byː/.", "i har urundede læber; ʉ er central."),
        "nb": ("trang fremre rundet vokal", "Si /i/ med tungen høyt og fremme, og rund leppene tydelig, som i «by» /byː/.", "i har urundede lepper; ʉ er sentral."),
    },
    "ʏ": {
        "project": ("halvtrang fremre rundet vokal", "Litt mer avslappet og kortere enn /y/ med rundede lepper, som i «høj» /hœʏ/.", "y er høyere og oftest lang."),
        "sv": ("nästan sluten främre rundad vokal", "Något mer avslappnad och kortare än /y/ med rundade läppar, som i «høj» /hœʏ/.", "y är högre och oftast lång."),
        "da": ("næsten lukket rundet fortungevokal", "Lidt mere afslappet og kortere end /y/ med rundede læber, som i «høj» /hœʏ/.", "y er højere og oftest lang."),
        "nb": ("halvtrang fremre rundet vokal", "Litt mer avslappet og kortere enn /y/ med rundede lepper, som i «høj» /hœʏ/.", "y er høyere og oftest lang."),
    },
    "ø": {
        "project": ("halvtrang fremre rundet ø-vokal", "Si /e/ med tungen fremme og rund leppene, som i «dø» /døː/.", "œ er litt mer åpen; o ligger bak."),
        "sv": ("halvsluten främre rundad vokal", "Säg /e/ med tungan framåt och runda läpparna, som i «dø» /døː/.", "œ är något öppnare; o är bakre."),
        "da": ("halvlukket rundet fortungevokal", "Sig /e/ med tungen fremme og rund læberne, som i «dø» /døː/.", "œ er lidt mere åben; o er bagtunge."),
        "nb": ("halvtrang fremre rundet ø-vokal", "Si /e/ med tungen fremme og rund leppene, som i «dø» /døː/.", "œ er litt mer åpen; o ligger bak."),
    },
    "œ": {
        "project": ("halvåpen fremre rundet vokal", "Si /ɛ/ med rundede lepper, som i «høj» /hœʏ/ eller «større» /ˈstœ.rə/.", "ø er høyere; ɔ ligger bak."),
        "sv": ("halvöppen främre rundad vokal", "Säg /ɛ/ med rundade läppar, som i «høj» /hœʏ/ eller «større» /ˈstœ.rə/.", "ø är högre; ɔ är bakre."),
        "da": ("halvåben rundet fortungevokal", "Sig /ɛ/ med rundede læber, som i «høj» /hœʏ/ eller «større» /ˈstœ.rə/.", "ø er højere; ɔ er bagtunge."),
        "nb": ("halvåpen fremre rundet vokal", "Si /ɛ/ med rundede lepper, som i «høj» /hœʏ/ eller «større» /ˈstœ.rə/.", "ø er høyere; ɔ ligger bak."),
    },
    "ʉ": {
        "project": ("trang sentral rundet vokal", "Løft tungen høyt nær midten av munnen med rundede lepper, som i «hus» /hʉːs/ eller «hun» /hʉn/.", "u ligger lenger bak; y ligger lenger frem."),
        "sv": ("sluten central rundad vokal", "Lyft tungan högt nära mitten av munnen med rundade läppar, som i «hus» /hʉːs/ eller «hun» /hʉn/.", "u ligger längre bak; y ligger längre fram."),
        "da": ("lukket rundet midttungevokal", "Løft tungen højt nær midten af munden med rundede læber, som i «hus» /hʉːs/ eller «hun» /hʉn/.", "u ligger længere tilbage; y ligger længere fremme."),
        "nb": ("trang sentral rundet vokal", "Løft tungen høyt nær midten av munnen med rundede lepper, som i «hus» /hʉːs/ eller «hun» /hʉn/.", "u ligger lenger bak; y ligger lenger frem."),
    },
    "u": {
        "project": ("trang bakre rundet vokal", "Løft bakre del av tungen høyt og rund leppene tett, som i «bo» /buː/.", "ʊ er litt lavere; ʉ er sentral."),
        "sv": ("sluten bakre rundad vokal", "Lyft bakre delen av tungan högt och runda läpparna tätt, som i «bo» /buː/.", "ʊ är något lägre; ʉ är central."),
        "da": ("lukket rundet bagtungevokal", "Løft bagtungen højt og rund læberne tæt, som i «bo» /buː/.", "ʊ er lidt lavere; ʉ er central."),
        "nb": ("trang bakre rundet vokal", "Løft bakre del av tungen høyt og rund leppene tett, som i «bo» /buː/.", "ʊ er litt lavere; ʉ er sentral."),
    },
    "ʊ": {
        "project": ("halvtrang bakre rundet vokal", "Bakre rundet vokal, litt mer avslappet enn /u/, som i «hos» /hʊs/.", "u er høyere; ɔ er mer åpen."),
        "sv": ("nästan sluten bakre rundad vokal", "Bakre rundad vokal, något mer avslappnad än /u/, som i «hos» /hʊs/.", "u är högre; ɔ är öppnare."),
        "da": ("næsten lukket rundet bagtungevokal", "Rundet bagtungevokal, lidt mere afslappet end /u/, som i «hos» /hʊs/.", "u er højere; ɔ er mere åben."),
        "nb": ("halvtrang bakre rundet vokal", "Bakre rundet vokal, litt mer avslappet enn /u/, som i «hos» /hʊs/.", "u er høyere; ɔ er mer åpen."),
    },
    "o": {
        "project": ("halvtrang bakre rundet å-vokal", "Middels høy bakre vokal med rundede lepper, som i «på» /poː/ eller «så» /soː/.", "ɔ er mer åpen; u er høyere."),
        "sv": ("halvsluten bakre rundad vokal", "Medelhög bakre vokal med rundade läppar, som i «på» /poː/ eller «så» /soː/.", "ɔ är öppnare; u är högre."),
        "da": ("halvlukket rundet bagtungevokal", "Mellemhøj rundet bagtungevokal, som i «på» /poː/ eller «så» /soː/.", "ɔ er mere åben; u er højere."),
        "nb": ("halvtrang bakre rundet å-vokal", "Middels høy bakre vokal med rundede lepper, som i «på» /poː/ eller «så» /soː/.", "ɔ er mer åpen; u er høyere."),
    },
    "ɔ": {
        "project": ("halvåpen bakre rundet vokal", "Middels lav bakre vokal med rundede lepper, som i «komme» /ˈkɔ.mə/.", "o er høyere; ɑ er urundet."),
        "sv": ("halvöppen bakre rundad vokal", "Medellåg bakre vokal med rundade läppar, som i «komme» /ˈkɔ.mə/.", "o är högre; ɑ är orundad."),
        "da": ("halvåben rundet bagtungevokal", "Mellemlav rundet bagtungevokal, som i «komme» /ˈkɔ.mə/.", "o er højere; ɑ er urundet."),
        "nb": ("halvåpen bakre rundet vokal", "Middels lav bakre vokal med rundede lepper, som i «komme» /ˈkɔ.mə/.", "o er høyere; ɑ er urundet."),
    },
    "ɑ": {
        "project": ("åpen bakre urundet vokal", "Åpne munnen vidt med tungen lavt og litt bak, som i «dag» /dɑːɡ/.", "ɔ er rundet og litt høyere."),
        "sv": ("öppen bakre orundad vokal", "Öppna munnen brett med tungan lågt och något bakåt, som i «dag» /dɑːɡ/.", "ɔ är rundad och något högre."),
        "da": ("åben urundet bagtungevokal", "Åbn munden bredt med tungen lavt og let tilbage, som i «dag» /dɑːɡ/.", "ɔ er rundet og lidt højere."),
        "nb": ("åpen bakre urundet vokal", "Åpne munnen vidt med tungen lavt og litt bak, som i «dag» /dɑːɡ/.", "ɔ er rundet og litt høyere."),
    },
    "ə": {
        "project": ("sentral utrykt vokal (schwa)", "Slapp av med tungen midt i munnen for utrykte endelser, som i «bare» /ˈbɑː.rə/.", "Bærer aldri hovedtrykk."),
        "sv": ("central obetonad vokal (schwa)", "Slappna av med tungan mitt i munnen i obetonade ändelser, som i «bare» /ˈbɑː.rə/.", "Bär aldrig huvudbetoning."),
        "da": ("central tryksvag vokal (schwa)", "Slap af med tungen midt i munden i tryksvage endelser, som i «bare» /ˈbɑː.rə/.", "Bærer aldrig hovedtryk."),
        "nb": ("sentral utrykt vokal (schwa)", "Slapp av med tungen midt i munnen for utrykte endelser, som i «bare» /ˈbɑː.rə/.", "Bærer aldri hovedtrykk."),
    },
    "p": {
        "project": ("ustemt bilabial plosiv", "Lukk begge leppene og slipp ut et tydelig pust, som i «på» /poː/.", "b er stemt."),
        "sv": ("tonlös bilabial klusil", "Slut båda läpparna och släpp ut en tydlig luftpust, som i «på» /poː/.", "b är tonande."),
        "da": ("ustemt bilabial lukkelyd", "Luk begge læber og slip et tydeligt pust ud, som i «på» /poː/.", "b er stemt."),
        "nb": ("ustemt bilabial plosiv", "Lukk begge leppene og slipp ut et tydelig pust, som i «på» /poː/.", "b er stemt."),
    },
    "b": {
        "project": ("stemt bilabial plosiv", "Lukk begge leppene og slipp med stemme, som i «bok» /buːk/.", "p er ustemt."),
        "sv": ("tonande bilabial klusil", "Slut båda läpparna och släpp med stämbandston, som i «bok» /buːk/.", "p är tonlös."),
        "da": ("stemt bilabial lukkelyd", "Luk begge læber og slip med stemme, som i «bok» /buːk/.", "p er ustemt."),
        "nb": ("stemt bilabial plosiv", "Lukk begge leppene og slipp med stemme, som i «bok» /buːk/.", "p er ustemt."),
    },
    "t": {
        "project": ("ustemt alveolar plosiv", "Sett tungespissen bak overtennene og slipp rent, som i «tid» /tiː/.", "d er stemt."),
        "sv": ("tonlös alveolar klusil", "Sätt tungspetsen bakom övertänderna och släpp rent, som i «tid» /tiː/.", "d är tonande."),
        "da": ("ustemt alveolar lukkelyd", "Sæt tungespidsen bag fortænderne og slip rent, som i «tid» /tiː/.", "d er stemt."),
        "nb": ("ustemt alveolar plosiv", "Sett tungespissen bak overtennene og slipp rent, som i «tid» /tiː/.", "d er stemt."),
    },
    "d": {
        "project": ("stemt alveolar plosiv", "Sett tungespissen bak overtennene med stemme, som i «dag» /dɑːɡ/.", "Tydelig plosiv — dansk bløtt d [ð] kreves ikke."),
        "sv": ("tonande alveolar klusil", "Sätt tungspetsen bakom övertänderna med röst, som i «dag» /dɑːɡ/.", "Tydlig klusil — danskt mjukt d [ð] krävs inte."),
        "da": ("stemt alveolar lukkelyd", "Sæt tungespidsen bag fortænderne med stemme, som i «dag» /dɑːɡ/.", "Tydelig lukkelyd — dansk blødt d [ð] kræves ikke."),
        "nb": ("stemt alveolar plosiv", "Sett tungespissen bak overtennene med stemme, som i «dag» /dɑːɡ/.", "Tydelig plosiv — dansk bløtt d [ð] kreves ikke."),
    },
    "k": {
        "project": ("ustemt velar plosiv", "Løft bakre del av tungen mot den bløte ganen, som i «kan» /kɑn/. Foran fremre vokaler i hjemlige ord, se myk k (/kj/).", "ɡ er stemt."),
        "sv": ("tonlös velar klusil", "Lyft tungryggen mot mjuka gommen, som i «kan» /kɑn/. Före främre vokaler i inhemska ord, se mjukt k (/kj/).", "ɡ är tonande."),
        "da": ("ustemt velar lukkelyd", "Løft bagtungen mod den bløde gane, som i «kan» /kɑn/. Foran fortungevokaler i hjemlige ord, se blødt k (/kj/).", "ɡ er stemt."),
        "nb": ("ustemt velar plosiv", "Løft bakre del av tungen mot den bløte ganen, som i «kan» /kɑn/. Foran fremre vokaler i hjemlige ord, se myk k (/kj/).", "ɡ er stemt."),
    },
    "ɡ": {
        "project": ("stemt velar plosiv", "Løft bakre del av tungen mot den bløte ganen med stemme, som i «god» /ɡuː/. Foran fremre vokaler i hjemlige ord, se myk g (/j/).", "k er ustemt."),
        "sv": ("tonande velar klusil", "Lyft tungryggen mot mjuka gommen med röst, som i «god» /ɡuː/. Före främre vokaler i inhemska ord, se mjukt g (/j/).", "k är tonlös."),
        "da": ("stemt velar lukkelyd", "Løft bagtungen mod den bløde gane med stemme, som i «god» /ɡuː/. Foran fortungevokaler i hjemlige ord, se blødt g (/j/).", "k er ustemt."),
        "nb": ("stemt velar plosiv", "Løft bakre del av tungen mot den bløte ganen med stemme, som i «god» /ɡuː/. Foran fremre vokaler i hjemlige ord, se myk g (/j/).", "k er ustemt."),
    },
    "f": {
        "project": ("ustemt labiodental frikativ", "Hvil overtennene lett mot underleppen og blås luft igjennom, som i «få» /foː/.", "v er stemt."),
        "sv": ("tonlös labiodental frikativa", "Låt övertänderna vila lätt mot underläppen och blås luft igenom, som i «få» /foː/.", "v är tonande."),
        "da": ("ustemt labiodental frikativ", "Hvil overmundens tænder let på underlæben og blæs luft igennem, som i «få» /foː/.", "v er stemt."),
        "nb": ("ustemt labiodental frikativ", "Hvil overtennene lett mot underleppen og blås luft igjennom, som i «få» /foː/.", "v er stemt."),
    },
    "v": {
        "project": ("stemt labiodental frikativ", "Samme leppestilling som /f/, men med stemme, som i «vann» /vɑn/.", "f er ustemt."),
        "sv": ("tonande labiodental frikativa", "Samma läppställning som /f/, men med röst, som i «vann» /vɑn/.", "f är tonlös."),
        "da": ("stemt labiodental frikativ", "Samme læbestilling som /f/, men med stemme, som i «vann» /vɑn/.", "f er ustemt."),
        "nb": ("stemt labiodental frikativ", "Samme leppestilling som /f/, men med stemme, som i «vann» /vɑn/.", "f er ustemt."),
    },
    "s": {
        "project": ("ustemt alveolar frikativ", "La luften hvisle forbi tungespissen bak overtennene, som i «se» /seː/.", "ʃ ligger lenger bak med lett lepperunding."),
        "sv": ("tonlös alveolar frikativa", "Låt luften väsa förbi tungspetsen bakom övertänderna, som i «se» /seː/.", "ʃ ligger längre bak med lätt läpprundning."),
        "da": ("ustemt alveolar frikativ", "Lad luften hvisle forbi tungespidsen bag fortænderne, som i «se» /seː/.", "ʃ ligger længere tilbage med let læberunding."),
        "nb": ("ustemt alveolar frikativ", "La luften hvisle forbi tungespissen bak overtennene, som i «se» /seː/.", "ʃ ligger lenger bak med lett lepperunding."),
    },
    "ʃ": {
        "project": ("ustemt postalveolar frikativ", "Trekk tungen litt tilbake fra /s/ med lett lepperunding (sj-lyd), brukt for hjemlig sk foran fremre vokaler og sj/skj, som i «skje» /ʃeː/.", "Godkjent variant [sk] i ord med sk+e/æ; lånord beholder hard /sk/."),
        "sv": ("tonlös postalveolar frikativa", "Dra tungan något bakåt från /s/ med lätt läpprundning (sje-ljud), använt för inhemskt sk före främre vokaler och sj/skj, som i «skje» /ʃeː/.", "Godkänd variant [sk] i ord med sk+e/æ; lånord behåller hårt /sk/."),
        "da": ("ustemt postalveolar frikativ", "Træk tungen lidt tilbage fra /s/ med let læberunding (sj-lyd), brugt for hjemligt sk foran fortungevokaler og sj/skj, som i «skje» /ʃeː/.", "Godkendt variant [sk] i ord med sk+e/æ; låneord beholder hårdt /sk/."),
        "nb": ("ustemt postalveolar frikativ", "Trekk tungen litt tilbake fra /s/ med lett lepperunding (sj-lyd), brukt for hjemlig sk foran fremre vokaler og sj/skj, som i «skje» /ʃeː/.", "Godkjent variant [sk] i ord med sk+e/æ; lånord beholder hard /sk/."),
    },
    "h": {
        "project": ("ustemt glottal frikativ", "Pust rolig ut med åpen hals foran en vokal, som i «hus» /hʉːs/.", "Stum foran v/j i ord som «hvad» /vɑːd/ og «hjem» /jɛm/."),
        "sv": ("tonlös glottal frikativa", "Andas ut lätt med öppen hals före en vokal, som i «hus» /hʉːs/.", "Stum före v/j i ord som «hvad» /vɑːd/ och «hjem» /jɛm/."),
        "da": ("ustemt glottal frikativ", "Ånd let ud med åben hals foran en vokal, som i «hus» /hʉːs/.", "Stumt foran v/j i ord som «hvad» /vɑːd/ og «hjem» /jɛm/."),
        "nb": ("ustemt glottal frikativ", "Pust rolig ut med åpen hals foran en vokal, som i «hus» /hʉːs/.", "Stum foran v/j i ord som «hvad» /vɑːd/ og «hjem» /jɛm/."),
    },
    "m": {
        "project": ("bilabial nasal", "Lukk begge leppene og la lyden klinge gjennom nesen, som i «min» /mɪn/.", "n bruker tungespissen."),
        "sv": ("bilabial nasal", "Slut båda läpparna och låt ljudet ljuda genom näsan, som i «min» /mɪn/.", "n använder tungspetsen."),
        "da": ("bilabial nasal", "Luk begge læber og lad lyden klinge gennem næsen, som i «min» /mɪn/.", "n bruger tungespidsen."),
        "nb": ("bilabial nasal", "Lukk begge leppene og la lyden klinge gjennom nesen, som i «min» /mɪn/.", "n bruker tungespissen."),
    },
    "n": {
        "project": ("alveolar nasal", "Sett tungespissen bak overtennene og la lyden klinge gjennom nesen, som i «ni» /niː/.", "ŋ bruker bakre del av tungen."),
        "sv": ("alveolar nasal", "Sätt tungspetsen bakom övertänderna och låt ljudet ljuda genom näsan, som i «ni» /niː/.", "ŋ använder tungryggen."),
        "da": ("alveolar nasal", "Sæt tungespidsen bag fortænderne og lad lyden klinge gennem næsen, som i «ni» /niː/.", "ŋ bruger bagtungen."),
        "nb": ("alveolar nasal", "Sett tungespissen bak overtennene og la lyden klinge gjennom nesen, som i «ni» /niː/.", "ŋ bruker bakre del av tungen."),
    },
    "ŋ": {
        "project": ("velar nasal", "Løft bakre del av tungen som ved /ɡ/ og la lyden klinge gjennom nesen (ng-lyd), som i «lang» /lɑŋ/.", "Ingen hard /ɡ/-uttale til slutt."),
        "sv": ("velar nasal", "Lyft tungryggen som vid /ɡ/ och låt ljudet ljuda genom näsan (ng-ljud), som i «lang» /lɑŋ/.", "Inget hårt /ɡ/ i slutet."),
        "da": ("velar nasal", "Løft bagtungen som ved /ɡ/ og lad lyden klinge gennem næsen (ng-lyd), som i «lang» /lɑŋ/.", "Ingen hård /ɡ/-lyd til sidst."),
        "nb": ("velar nasal", "Løft bakre del av tungen som ved /ɡ/ og la lyden klinge gjennom nesen (ng-lyd), som i «lang» /lɑŋ/.", "Ingen hard /ɡ/-uttale til slutt."),
    },
    "l": {
        "project": ("alveolar lateral approksimant", "Sett tungespissen bak overtennene og la luften slippe forbi på sidene, som i «liv» /liːv/.", "Hold den lys og tydelig."),
        "sv": ("alveolar lateral approximant", "Sätt tungspetsen bakom övertänderna och låt luften passera på sidorna, som i «liv» /liːv/.", "Håll den ljus och tydlig."),
        "da": ("alveolar lateral approksimant", "Sæt tungespidsen bag fortænderne og lad luften passere på siderne, som i «liv» /liːv/.", "Hold den lys og tydelig."),
        "nb": ("alveolar lateral approksimant", "Sett tungespissen bak overtennene og la luften slippe forbi på sidene, som i «liv» /liːv/.", "Hold den lys og tydelig."),
    },
    "r": {
        "project": ("r-lyd (tungespiss-r)", "En lett tungespiss-r er den norskforankrede standarden, som i «rett» /rɛt/.", "Skarre-r /ʁ/ (dansk/sørsvensk) forstås like godt."),
        "sv": ("r-ljud (tungspets-r)", "Ett lätt tungspets-r är den norskförankrade standarden, som i «rett» /rɛt/.", "Skorrande r /ʁ/ (danska/sydsvenska) förstås lika väl."),
        "da": ("r-lyd (tungespids-r)", "Et let tungespids-r er den norskforankrede standard, som i «rett» /rɛt/.", "Bagtunge-r /ʁ/ (dansk/sydsvensk) forstås lige så godt."),
        "nb": ("r-lyd (tungespiss-r)", "En lett tungespiss-r er den norskforankrede standarden, som i «rett» /rɛt/.", "Skarre-r /ʁ/ (dansk/sørsvensk) forstås like godt."),
    },
    "j": {
        "project": ("palatal approksimant", "Løft midten av tungen opp mot den harde ganen, som i «ja» /jɑː/ og myk g i «ge» /jeː/.", "Danner også /kj/ ved myk k (som i «køre» /ˈkjøː.rə/)."),
        "sv": ("palatal approximant", "Lyft mitten av tungan upp mot hårda gommen, som i «ja» /jɑː/ och mjukt g i «ge» /jeː/.", "Bildar även /kj/ vid mjukt k (som i «køre» /ˈkjøː.rə/)."),
        "da": ("palatal approksimant", "Løft midten af tungen op mod den hårde gane, som i «ja» /jɑː/ og blødt g i «ge» /jeː/.", "Danner også /kj/ ved blødt k (som i «køre» /ˈkjøː.rə/)."),
        "nb": ("palatal approksimant", "Løft midten av tungen opp mot den harde ganen, som i «ja» /jɑː/ og myk g i «ge» /jeː/.", "Danner også /kj/ ved myk k (som i «køre» /ˈkjøː.rə/)."),
    },
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_bundles() -> dict[str, bytes]:
    raw = SOURCE.read_bytes()
    source_sha = sha256_bytes(raw)
    data = json.loads(raw.decode("utf-8"))
    rule_ids = [r["id"] for r in data["rules"]]
    cat_ipas = [c["ipa"] for c in data["categories"]]
    if set(rule_ids) != set(RULES):
        raise ValueError(f"Rule ID mismatch: {set(rule_ids) ^ set(RULES)}")
    if set(cat_ipas) != set(PHONEMES):
        raise ValueError(f"Phoneme mismatch: {set(cat_ipas) ^ set(PHONEMES)}")

    concepts_count = int(data["counts"]["concepts"])
    bundles = {}
    for loc in LOCALES:
        payload = {
            "schema": "skandisk_v2_pronunciation_locale_v1",
            "locale": loc,
            "source_sha256": source_sha,
            "claim_boundary": CLAIM_BOUNDARY_TEMPLATES[loc].format(count=format_concept_count(loc, concepts_count)),
            "rules": {
                rid: {"title": RULES[rid][loc][0], "rule": RULES[rid][loc][1]}
                for rid in rule_ids
            },
            "categories": {
                ipa: {
                    "plain_name": PHONEMES[ipa][loc][0],
                    "how_to_make": PHONEMES[ipa][loc][1],
                    "common_confusion": PHONEMES[ipa][loc][2],
                }
                for ipa in cat_ipas
            },
        }
        bundles[loc] = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return bundles


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    bundles = build_bundles()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for loc, content in bundles.items():
        target = OUT_DIR / f"{loc}.json"
        if args.check:
            if not target.is_file() or target.read_bytes() != content:
                print(f"MISMATCH: {target}", file=sys.stderr)
                return 1
        else:
            target.write_bytes(content)
    print(json.dumps({loc: sha256_bytes(b) for loc, b in bundles.items()}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
