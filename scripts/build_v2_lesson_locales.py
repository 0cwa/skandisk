#!/usr/bin/env python3
"""Build and verify 100%-complete localized bundles for learner-site/lessons-v2.json.

Generates `learner-site/locales/lessons/skandisk-v2/{project,sv,da,nb}.json`
with zero null fields across all 14 v2 lessons (title, summary, rules, examples,
evidence labels, and quizzes), bound by `source_sha256` to `lessons-v2.json`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "learner-site" / "lessons-v2.json"
OUT_DIR = ROOT / "learner-site" / "locales" / "lessons" / "skandisk-v2"
LOCALES = ("project", "sv", "da", "nb")

# Evidence label translations across locales
EVIDENCE_LABELS: dict[str, dict[str, str]] = {
    "v2 core": {"project": "v2-kjerne", "sv": "v2-kärna", "da": "v2-kerne", "nb": "v2-kjerne"},
    "v2 orthography": {"project": "v2-rettskriving", "sv": "v2-stavning", "da": "v2-retskrivning", "nb": "v2-rettskriving"},
    "v2 phonology": {"project": "v2-uttale", "sv": "v2-uttal", "da": "v2-udtale", "nb": "v2-uttale"},
    "v2 lexical choices": {"project": "v2-ordvalg", "sv": "v2-ordval", "da": "v2-ordvalg", "nb": "v2-ordvalg"},
    "v2 lexical choice": {"project": "v2-ordvalg", "sv": "v2-ordval", "da": "v2-ordvalg", "nb": "v2-ordvalg"},
    "Past tense": {"project": "Preteritum", "sv": "Preteritum", "da": "Datid", "nb": "Preteritum"},
    "Dual accepted forms": {"project": "To godkjente former", "sv": "Två godkända former", "da": "To godkendte former", "nb": "To godkjente former"},
    "v2 preposition": {"project": "v2-preposisjon", "sv": "v2-preposition", "da": "v2-forholdsord", "nb": "v2-preposisjon"},
    "V2 order": {"project": "V2-ordstilling", "sv": "V2-ordföljd", "da": "V2-ordstilling", "nb": "V2-ordstilling"},
    "Yes/no question": {"project": "Ja/nej-spørsmål", "sv": "Ja/nej-fråga", "da": "Ja/nej-spørgsmål", "nb": "Ja/nei-spørsmål"},
    "Wh-question": {"project": "Spørreordsspørsmål", "sv": "Frågeordsfråga", "da": "Hv-spørgsmål", "nb": "Spørreordsspørsmål"},
    "Main negation": {"project": "Hovedsetningsnektelse", "sv": "Huvudsatsnegation", "da": "Hovedsætningsnægtelse", "nb": "Hovedsetningsnektelse"},
    "Object + negation": {"project": "Objekt + nektelse", "sv": "Objekt + negation", "da": "Objekt + nægtelse", "nb": "Objekt + nektelse"},
    "Subordinate clause": {"project": "Leddsetning", "sv": "Bisats", "da": "Ledsætning", "nb": "Leddsetning"},
    "v2 2PL set": {"project": "v2 2. pers. flertall", "sv": "v2 2:a pers. plural", "da": "v2 2. pers. flertal", "nb": "v2 2. pers. flertall"},
    "v2 paradigm": {"project": "v2-bøyning", "sv": "v2-böjning", "da": "v2-bøjning", "nb": "v2-bøyning"},
    "v2 neuter -ene": {"project": "v2 intetkjønn -ene", "sv": "v2 neutrum -ene", "da": "v2 intetkøn -ene", "nb": "v2 intetkjønn -ene"},
    "Agreement": {"project": "Samsvar", "sv": "Kongruens", "da": "Kongruens", "nb": "Samsvar"},
    "Irregular forms": {"project": "Uregelrette former", "sv": "Oregelbundna former", "da": "Uregelmæssige former", "nb": "Uregelrette former"},
    "v2 jeres vs deres": {"project": "v2 jeres mot deres", "sv": "v2 jeres mot deres", "da": "v2 jeres mod deres", "nb": "v2 jeres mot deres"},
    "Genitive": {"project": "Genitiv", "sv": "Genitiv", "da": "Genitiv", "nb": "Genitiv"},
    "Modal + infinitive": {"project": "Modalverb + infinitiv", "sv": "Modalverb + infinitiv", "da": "Modalverbum + infinitiv", "nb": "Modalverb + infinitiv"},
    "Irregular comparison": {"project": "Uregelrett gradbøyning", "sv": "Oregelbunden komparation", "da": "Uregelmæssig gradbøjning", "nb": "Uregelrett gradbøyning"},
    "Regular comparison": {"project": "Regelrett gradbøyning", "sv": "Regelbunden komparation", "da": "Regelmæssig gradbøjning", "nb": "Regelrett gradbøyning"},
    "v2 -s passive": {"project": "v2 -s-passiv", "sv": "v2 -s-passiv", "da": "v2 -s-passiv", "nb": "v2 -s-passiv"},
    "Passive pattern": {"project": "Passivmønster", "sv": "Passivmönster", "da": "Passivmønster", "nb": "Passivmønster"},
    "v2 conflict avoidance": {"project": "v2 unngår falske venner", "sv": "v2 undviker falska vänner", "da": "v2 undgår falske venner", "nb": "v2 unngår falske venner"},
    "Numbers": {"project": "Tall", "sv": "Tal", "da": "Tal", "nb": "Tall"},
    "Ordinals": {"project": "Ordenstall", "sv": "Ordningstal", "da": "Ordenstal", "nb": "Ordenstall"},
    "Currency": {"project": "Valuta", "sv": "Valuta", "da": "Valuta", "nb": "Valuta"},
    "Dates": {"project": "Datoer", "sv": "Datum", "da": "Datoer", "nb": "Datoer"},
    "Practice": {"project": "Øving", "sv": "Övning", "da": "Øvelse", "nb": "Øving"},
}

# Full 14-lesson translations for all 4 locales: lesson_id -> locale -> dict
LESSONS: dict[str, dict[str, dict]] = {
    "first-words": {
        "project": {
            "title": "Begynn med personer",
            "summary": "Lær subjektpronomenene i Skandisk v2 og et viktig skille: ni betyr «dere/I/ni» (flertall), mens nio er tallet ni.",
            "rules": [
                "Subjektpronomenene er jeg (1. sg.), du (2. sg.), han, hun, vi, ni (2. pl.) og de.",
                "Bruk ni når du tiltaler mer enn en person som subjekt (svensk ni, dansk I, norsk dere).",
                "Hold ni /ˈniː/ (flertalls-«du») adskilt fra nio /ˈniː.ɔ/ (9) i både staving og uttale.",
                "Verbum i presens har samme form for alle personer: er brukes med jeg, du, han, hun, vi, ni og de.",
            ],
            "examples": [
                {"translation": "Hej! Jeg er Anna.", "note": "Jeg er subjektet; er er presens av være / väre."},
                {"translation": "Du er Anna.", "note": "Du tiltaler en person. Er endrer sig ikke."},
                {"translation": "Ni er Anna og Lars.", "note": "Ni tiltaler flere personer; verbum bøyes ikke i flertall."},
                {"translation": "ni (flertall subjekt) / nio (9)", "note": "To forskjellige ord i Skandisk v2 — hold pronomenet og tallet adskilt."},
            ],
            "quiz": {
                "question": "Hvilket ord tiltaler mer enn en person som subjekt?",
                "options": ["ni", "nio", "jer"],
                "explanation": "Ni er flertall subjekt; jer er flertall objekt og nio betyr 9.",
            },
        },
        "sv": {
            "title": "Börja med personer",
            "summary": "Lär dig subjektspronomenen i Skandisk v2 och en viktig skillnad: ni betyder «ni» (plural), medan nio är siffran 9.",
            "rules": [
                "Subjektspronomenen är jeg (jag), du, han, hun (hon), vi, ni och de.",
                "Använd ni när du tilltalar fler än en person som subjekt (svenska ni, danska I, norska dere).",
                "Håll isär ni /ˈniː/ (pluralt «du») och nio /ˈniː.ɔ/ (9) i både stavning och uttal.",
                "Verb i presens har samma form för alla personer: er fungerar med jeg, du, han, hun, vi, ni och de.",
            ],
            "examples": [
                {"translation": "Hej! Jag är Anna.", "note": "Jeg är subjektet; er är presens av være / väre."},
                {"translation": "Du är Anna.", "note": "Du tilltalar en person. Er förblir oförändrat."},
                {"translation": "Ni är Anna och Lars.", "note": "Ni tilltalar flera personer; verb böjs inte i plural."},
                {"translation": "ni (plural subjekt) / nio (9)", "note": "Två skilda ord i Skandisk v2 — håll isär pronomen och räkneord."},
            ],
            "quiz": {
                "question": "Vilket ord tilltalar fler än en person som subjekt?",
                "options": ["ni", "nio", "jer"],
                "explanation": "Ni är pluralt subjekt; jer är pluralt objekt och nio betyder nio.",
            },
        },
        "da": {
            "title": "Begynd med personer",
            "summary": "Lær grundledsstedsordene i Skandisk v2 og én vigtig forskel: ni betyder «I» (flertal), mens nio er tallet ni.",
            "rules": [
                "Grundledsstedordene er jeg, du, han, hun, vi, ni (I) og de.",
                "Brug ni når du tiltaler mere end én person som grundled (svensk ni, dansk I, norsk dere).",
                "Hold ni /ˈniː/ (flertal «I») adskilt fra nio /ˈniː.ɔ/ (9) i både stavning og udtale.",
                "Udsagnsord i nutid har samme form for alle personer: er bruges med jeg, du, han, hun, vi, ni og de.",
            ],
            "examples": [
                {"translation": "Hej! Jeg er Anna.", "note": "Jeg er grundleddet; er er nutid af være / väre."},
                {"translation": "Du er Anna.", "note": "Du tiltaler én person. Er forbliver uændret."},
                {"translation": "I er Anna og Lars.", "note": "Ni tiltaler flere personer; udsagnsord bøjes ikke i flertal."},
                {"translation": "I (flertal grundled) / ni (9)", "note": "To forskellige ord i Skandisk v2 — hold stedordet og tallet adskilt."},
            ],
            "quiz": {
                "question": "Hvilket ord tiltaler mere end én person som grundled?",
                "options": ["ni", "nio", "jer"],
                "explanation": "Ni er flertal grundled; jer er flertal genstandsled og nio betyder ni.",
            },
        },
        "nb": {
            "title": "Begynn med personer",
            "summary": "Lær subjektspronomenene i Skandisk v2 og ett viktig skille: ni betyr «dere» (flertall), mens nio er tallet ni.",
            "rules": [
                "Subjektspronomenene er jeg, du, han, hun, vi, ni (dere) og de.",
                "Bruk ni når du tiltaler mer enn én person som subjekt (svensk ni, dansk I, norsk dere).",
                "Hold ni /ˈniː/ (flertall «dere») adskilt fra nio /ˈniː.ɔ/ (9) i både staving og uttale.",
                "Verb i presens har samme form for alle personer: er brukes med jeg, du, han, hun, vi, ni og de.",
            ],
            "examples": [
                {"translation": "Hei! Jeg er Anna.", "note": "Jeg er subjektet; er er presens av være / väre."},
                {"translation": "Du er Anna.", "note": "Du tiltaler én person. Er endrer seg ikke."},
                {"translation": "Dere er Anna og Lars.", "note": "Ni tiltaler flere personer; verb bøyes ikke i flertall."},
                {"translation": "dere (flertall subjekt) / ni (9)", "note": "To forskjellige ord i Skandisk v2 — hold pronomenet og tallet adskilt."},
            ],
            "quiz": {
                "question": "Hvilket ord tiltaler mer enn én person som subjekt?",
                "options": ["ni", "nio", "jer"],
                "explanation": "Ni er flertall subjekt; jer er flertall objekt og nio betyr ni.",
            },
        },
    },
    "spelling": {
        "project": {
            "title": "Alfabet, staving og lyd",
            "summary": "Skandisk v2 godkjenner både å æ ø og å ä ö likestilt, forenkler æ/ä til e der beslektede ord bruker e, og har norskforankret tydelig uttale.",
            "rules": [
                "Begge nordiske bokstavsett er like gyldige overalt: norsk/dansk å æ ø lagres som standard, og svensk å ä ö er like godkjent (køre = köre, være = väre).",
                "Der et beslektet ord skriver e mot æ/ä, bruker Skandisk v2 e (tenke, egg). Der alle tre språk beholder æ/ä, blir det stående (nærhet / närhet).",
                "Uttalen er norskforankret og tydelig artikulert, uten krav om tonelag eller dansk stød.",
                "Myke konsonanter i hjemlige ord: k foran fremre vokaler er /kj/ (godkjent [ç, ɕ, kʲ]), g foran fremre vokaler er /j/ ([ɡ] godkjent), og hjemlig sk foran e/æ/i/y/ø er /ʃ/ ([sk] godkjent i sk+e/æ). Internasjonale lånord beholder hard /k, ɡ, sk/.",
            ],
            "examples": [
                {"translation": "Begge bokstavsett er likestilt i Skandisk v2.", "note": "Bruk tastaturet du foretrekker: køre / köre, være / väre, brød / bröd."},
                {"translation": "tenke / egg / nærhet (närhet)", "note": "e vinner over æ/ä når et beslektet ord skriver e (tenke, egg); æ/ä blir stående når alle tre beholder det (nærhet)."},
                {"translation": "køre / gøre / skip", "note": "Hjemlig myk k (/kj/), myk g (/j/) og myk sk (/ʃ/). Talervarianter [ç, ɕ, kʲ] og [ɡ] forstås."},
                {"translation": "morgenmad (frukost) · behøve (trenge)", "note": "Der et vanlig ord er en falsk venn (som frokost som betyr lunsj på dansk), velger v2 trygge former og godkjenner alternativer."},
            ],
            "quiz": {
                "question": "Hvordan behandler Skandisk v2 å æ ø mot å ä ö?",
                "options": ["Bare å ä ø er tillatt", "Både å æ ø og å ä ö er likestilt overalt", "Bare å æ ø godkjennes ved skriving"],
                "explanation": "Skandisk v2 lagrer å æ ø som standard og godkjenner å ä ö likestilt i hver oppføring og ved skriving.",
            },
        },
        "sv": {
            "title": "Alfabet, stavning och ljud",
            "summary": "Skandisk v2 godkänner både å æ ø och å ä ö på lika villkor, förenklar æ/ä till e där kognater använder e och har norskförankrat tydligt uttal.",
            "rules": [
                "Båda nordiska bokstavsuppsättningarna är lika giltiga överallt: norsk/dansk å æ ø lagras som referensstavning, och svensk å ä ö är lika godkänd (køre = köre, være = väre).",
                "Där en kognat skriver e mot æ/ä använder Skandisk v2 e (tenke, egg). Där alla tre språken behåller æ/ä står det kvar (nærhet / närhet).",
                "Uttalet är norskförankrat och tydligt artikulerat, utan krav på ordaccent eller danskt stød.",
                "Mjuka konsonanter i inhemska ord: k före främre vokaler är /kj/ (godkänt [ç, ɕ, kʲ]), g före främre vokaler är /j/ ([ɡ] godkänt) och inhemskt sk före e/æ/i/y/ø är /ʃ/ ([sk] godkänt i sk+e/æ). Internationella lånord behåller hårt /k, ɡ, sk/.",
            ],
            "examples": [
                {"translation": "Båda bokstavsuppsättningarna är lika godkända i Skandisk v2.", "note": "Använd det tangentbord du föredrar: køre / köre, være / väre, brød / bröd."},
                {"translation": "tänka / ägg / närhet", "note": "e vinner över æ/ä när någon kognat skriver e (tenke, egg); æ/ä behålls när alla tre har det (nærhet)."},
                {"translation": "köra / göra / skepp", "note": "Inhemskt mjukt k (/kj/), mjukt g (/j/) och mjukt sk (/ʃ/). Talarvarianter [ç, ɕ, kʲ] och [ɡ] förstås."},
                {"translation": "frukost · behöva", "note": "När ett vanligt ord är en falsk vän (som frokost = lunch på danska) väljer v2 säkra former och godkänner listade alternativ."},
            ],
            "quiz": {
                "question": "Hur behandlar Skandisk v2 å æ ø jämfört med å ä ö?",
                "options": ["Endast å ä ø är tillåtet", "Både å æ ø och å ä ö är lika godkända överallt", "Endast å æ ø godkänns som inmatning"],
                "explanation": "Skandisk v2 lagrar å æ ø som standard och godkänner å ä ö på lika villkor i alla poster och vid inmatning.",
            },
        },
        "da": {
            "title": "Alfabet, stavning og lyd",
            "summary": "Skandisk v2 sidestiller å æ ø og å ä ö overalt, forenkler æ/ä til e hvor kognater bruger e, og bruger norskforankret tydelig udtale.",
            "rules": [
                "Begge nordiske bogstavsæt er lige gyldige overalt: norsk/dansk å æ ø gemmes som standard, og svensk å ä ö er ligestillet (køre = köre, være = väre).",
                "Hvor en kognat skriver e over for æ/ä, bruger Skandisk v2 e (tenke, egg). Hvor alle tre sprog beholder æ/ä, bliver det stående (nærhet / närhet).",
                "Udtalen er norskforankret og tydeligt artikuleret, uden krav om ordaccent eller dansk stød.",
                "Bløde konsonanter i hjemlige ord: k foran fortungevokaler er /kj/ (godkendt [ç, ɕ, kʲ]), g foran fortungevokaler er /j/ ([ɡ] godkendt), og hjemligt sk foran e/æ/i/y/ø er /ʃ/ ([sk] godkendt i sk+e/æ). Internationale låneord beholder hårdt /k, ɡ, sk/.",
            ],
            "examples": [
                {"translation": "Begge bogstavsæt er ligestillede i Skandisk v2.", "note": "Brug det tastatur, du foretrækker: køre / köre, være / väre, brød / bröd."},
                {"translation": "tænke / æg / nærhed", "note": "e vinder over æ/ä når en kognat skriver e (tenke, egg); æ/ä bevares hvor alle tre beholder det (nærhet)."},
                {"translation": "køre / gøre / skib", "note": "Hjemligt blødt k (/kj/), blødt g (/j/) og blødt sk (/ʃ/). Talervarianter [ç, ɕ, kʲ] og [ɡ] forstås."},
                {"translation": "morgenmad · behøve", "note": "Hvor et hverdagsord er en falsk ven (som frokost = frokost/frokostmåltid på dansk mod morgenmad på norsk), vælger v2 sikre former og godkender alternativer."},
            ],
            "quiz": {
                "question": "Hvordan behandler Skandisk v2 å æ ø i forhold til å ä ö?",
                "options": ["Kun å ä ø er tilladt", "Både å æ ø og å ä ö er ligestillede overalt", "Kun å æ ø accepteres ved indtastning"],
                "explanation": "Skandisk v2 gemmer å æ ø som standard og accepterer å ä ö på lige fod i alle opslag og ved indtastning.",
            },
        },
        "nb": {
            "title": "Alfabet, staving og lyd",
            "summary": "Skandisk v2 likestiller å æ ø og å ä ö overalt, forenkler æ/ä til e der kognater bruker e, og har norskforankret tydelig uttale.",
            "rules": [
                "Begge nordiske bokstavsett er like gyldige overalt: norsk/dansk å æ ø lagres som referanse, og svensk å ä ö er likestilt (køre = köre, være = väre).",
                "Der et beslektet ord skriver e mot æ/ä, bruker Skandisk v2 e (tenke, egg). Der alle tre språk beholder æ/ä, blir det stående (nærhet / närhet).",
                "Uttalen er norskforankret og tydelig artikulert, uten krav om tonelag eller dansk stød.",
                "Myke konsonanter i hjemlige ord: k foran fremre vokaler er /kj/ (godkjent [ç, ɕ, kʲ]), g foran fremre vokaler er /j/ ([ɡ] godkjent), og hjemlig sk foran e/æ/i/y/ø er /ʃ/ ([sk] godkjent i sk+e/æ). Internasjonale lånord beholder hard /k, ɡ, sk/.",
            ],
            "examples": [
                {"translation": "Begge bokstavsett er likestilt i Skandisk v2.", "note": "Bruk tastaturet du foretrekker: køre / köre, være / väre, brød / bröd."},
                {"translation": "tenke / egg / nærhet", "note": "e vinner over æ/ä når et beslektet ord skriver e (tenke, egg); æ/ä blir stående når alle tre beholder det (nærhet)."},
                {"translation": "kjøre / gjøre / skip", "note": "Hjemlig myk k (/kj/), myk g (/j/) og myk sk (/ʃ/). Talervarianter [ç, ɕ, kʲ] og [ɡ] forstås."},
                {"translation": "frokost · behøve (trenge)", "note": "Der et vanlig ord er en falsk venn (som frokost som betyr lunsj på dansk), velger v2 trygge former og godkjenner alternativer."},
            ],
            "quiz": {
                "question": "Hvordan behandler Skandisk v2 å æ ø sammenlignet med å ä ö?",
                "options": ["Bare å ä ø er tillatt", "Både å æ ø og å ä ö er likestilt overalt", "Bare å æ ø godkjennes som inndata"],
                "explanation": "Skandisk v2 lagrer å æ ø som standard og godkjenner å ä ö likestilt i alle oppslag og ved skriving.",
            },
        },
    },
    "simple-clauses": {
        "project": {
            "title": "Bygg en enkel setning",
            "summary": "Lag hverdagslige subjekt–verbum–objekt-setninger med v2-kjerneverb, preposisjoner og godkjente dobbeltformer.",
            "rules": [
                "Grunnleggende ordstilling i hovedsetninger er subjekt–verbum–objekt (SVO). Det finitte verbet bærer tid.",
                "For «trenge/behøve» godkjenner Skandisk v2 både behøve (behøver) og trenge (trenger) rett foran substantiv eller infinitiv.",
                "For «spise» er både ete (eter) og spise (spiser) godkjent; for «arbeide» er både arbeide og jobbe godkjent.",
                "For «før (i tid)» bruker v2 innen eller føre (unngå før, som kolliderer med svensk för).",
            ],
            "examples": [
                {"translation": "Jeg bor i et hus.", "note": "Jeg = subjekt; bor = presens av bo; i et hus = stedsledd. Hus er intetkjønn."},
                {"translation": "Jeg har en bok.", "note": "Har er presens av ha. Bok er felleskjønn (en)."},
                {"translation": "Jeg spiser morgenmad og drikker kaffe.", "note": "Både morgenmad og frukost er godkjent; både ete og spise er godkjent."},
                {"translation": "Jeg fikk en bok fra Anna.", "note": "Fikk er preteritum av få (få / får / fikk / fått)."},
                {"translation": "Anna gav mig en bok.", "note": "Gav er preteritum av ge (ge / ger / gav / gitt); mig er objektsform av jeg."},
                {"translation": "Jeg behøver vann. / Jeg trenger vann.", "note": "Både behøve og trenge er godkjent i Skandisk v2."},
                {"translation": "Jeg kommer innen morgenmad.", "note": "Innen (eller føre) unngår kollisjonen mellom dansk/norsk før og svensk för."},
            ],
            "quiz": {
                "question": "I «Anna gav mig en bok», hvem får boken?",
                "options": ["Anna", "mig (den som taler)", "en bok"],
                "explanation": "Mig er mottakerobjektet; Anna er giveren og en bok er tingen.",
            },
        },
        "sv": {
            "title": "Bygg en enkel mening",
            "summary": "Bygg vardagliga subjekt–verb–objekt-meningar med v2:s kärnverb, prepositioner och godkända dubbelformer.",
            "rules": [
                "Grundordföljden i huvudsatser är subjekt–verb–objekt (SVO). Det finita verbet bär tempus.",
                "För «behöva» godkänner Skandisk v2 både behøve (behøver) och trenge (trenger) direkt före substantiv eller infinitiv.",
                "För «äta» godkänns både ete (eter) och spise (spiser); för «arbeta» godkänns både arbeide och jobbe.",
                "För «före/innan» används innen eller føre (undvik før, som krockar med svenska för).",
            ],
            "examples": [
                {"translation": "Jag bor i ett hus.", "note": "Jeg = subjekt; bor = presens av bo; i et hus = platsuttryck. Hus är neutrum."},
                {"translation": "Jag har en bok.", "note": "Har är presens av ha. Bok är utrum (en)."},
                {"translation": "Jag äter frukost och dricker kaffe.", "note": "Både morgenmad och frukost godkänns för frukost; både ete och spise för äta."},
                {"translation": "Jag fick en bok från Anna.", "note": "Fikk är preteritum av få (få / får / fikk / fått)."},
                {"translation": "Anna gav mig en bok.", "note": "Gav är preteritum av ge (ge / ger / gav / gitt); mig är objektsformen av jeg."},
                {"translation": "Jag behöver vatten.", "note": "Både behøve och trenge är godkända i Skandisk v2."},
                {"translation": "Jag kommer före frukost.", "note": "Innen (eller føre) undviker förväxlingen mellan før och för."},
            ],
            "quiz": {
                "question": "I «Anna gav mig en bok», vem tar emot boken?",
                "options": ["Anna", "mig (talaren)", "en bok"],
                "explanation": "Mig är mottagarobjektet; Anna är givaren och en bok är föremålet.",
            },
        },
        "da": {
            "title": "Byg en enkel sætning",
            "summary": "Byg hverdagslige grundled–udsagnsord–genstandsled-sætninger med v2's kerneverber, forholdsord og godkendte dobbeltformer.",
            "rules": [
                "Grundordstillingen i hovedsætninger er subjekt–verbum–objekt (SVO). Det finitte verbum bærer tid.",
                "For «behøve/have brug for» godkender Skandisk v2 både behøve (behøver) og trenge (trenger) direkte foran navneord eller infinitiv.",
                "For «spise» godkendes både ete (eter) og spise (spiser); for «arbejde» godkendes både arbeide og jobbe.",
                "For «før (i tid)» bruges innen eller føre (undgå før, der støder sammen med svensk för).",
            ],
            "examples": [
                {"translation": "Jeg bor i et hus.", "note": "Jeg = grundled; bor = nutid af bo; i et hus = stedsled. Hus er intetkøn."},
                {"translation": "Jeg har en bog.", "note": "Har er nutid af ha. Bok er fælleskøn (en)."},
                {"translation": "Jeg spiser morgenmad og drikker kaffe.", "note": "Både morgenmad og frukost godkendes; både ete og spise godkendes."},
                {"translation": "Jeg fik en bog fra Anna.", "note": "Fikk er datid af få (få / får / fikk / fått)."},
                {"translation": "Anna gav mig en bog.", "note": "Gav er datid af ge (ge / ger / gav / gitt); mig er genstandsledsform af jeg."},
                {"translation": "Jeg behøver vand.", "note": "Både behøve og trenge godkendes i Skandisk v2."},
                {"translation": "Jeg kommer inden morgenmad.", "note": "Innen (eller føre) undgår den skandinaviske før/för-kollision."},
            ],
            "quiz": {
                "question": "I «Anna gav mig en bok», hvem modtager bogen?",
                "options": ["Anna", "mig (den talende)", "en bok"],
                "explanation": "Mig er modtageren; Anna er giveren og en bok er tingen.",
            },
        },
        "nb": {
            "title": "Bygg en enkel setning",
            "summary": "Bygg hverdagslige subjekt–verb–objekt-setninger med v2s kjerneverb, preposisjoner og godkjente dobbeltformer.",
            "rules": [
                "Grunnordstillingen i hovedsetninger er subjekt–verb–objekt (SVO). Det finitte verbet bærer tid.",
                "For «trenge/behøve» godkjenner Skandisk v2 både behøve (behøver) og trenge (trenger) rett foran substantiv eller infinitiv.",
                "For «spise» godkjennes både ete (eter) og spise (spiser); for «arbeide» godkjennes både arbeide og jobbe.",
                "For «før (i tid)» bruker v2 innen eller føre (unngå før, som kolliderer med svensk för).",
            ],
            "examples": [
                {"translation": "Jeg bor i et hus.", "note": "Jeg = subjekt; bor = presens av bo; i et hus = stedsledd. Hus er intetkjønn."},
                {"translation": "Jeg har en bok.", "note": "Har er presens av ha. Bok er felleskjønn (en)."},
                {"translation": "Jeg spiser frokost og drikker kaffe.", "note": "Både morgenmad og frukost godkjennes for frokost; både ete og spise for spise."},
                {"translation": "Jeg fikk en bok fra Anna.", "note": "Fikk er preteritum av få (få / får / fikk / fått)."},
                {"translation": "Anna ga meg en bok.", "note": "Gav er preteritum av ge (ge / ger / gav / gitt); mig er objektsform av jeg."},
                {"translation": "Jeg trenger vann.", "note": "Både behøve og trenge er godkjent i Skandisk v2."},
                {"translation": "Jeg kommer før frokost.", "note": "Innen (eller føre) unngår kollisjonen mellom før og svensk för."},
            ],
            "quiz": {
                "question": "I «Anna gav mig en bok», hvem mottar boken?",
                "options": ["Anna", "mig (taleren)", "en bok"],
                "explanation": "Mig er mottakerobjektet; Anna er giveren og en bok er tingen.",
            },
        },
    },
    "verb-second": {
        "project": {
            "title": "Hold verbet på andre plass",
            "summary": "En hovedsetning kan begynne med et tids- eller stedsledd i stedet for subjektet, så lenge det finitte verbet blir stående på andre plass.",
            "rules": [
                "Verb-andre (V2) betyr andre setningsledd, ikke nødvendigvis andre ord. Et flerordsuttrykk som i dag teller som en enhet.",
                "Når du setter et adverb eller tidsledd først, plasserer du verbet rett etter det og flytter subjektet bak verbet.",
                "La aldri subjektet stå foran verbet etter et fremflyttet ledd i en hovedsetning.",
            ],
            "examples": [
                {"translation": "Jeg bor i et hus.", "note": "Subjektet jeg står først; det finitte verbet bor står som nummer to."},
                {"translation": "I et hus bor jeg.", "note": "I et hus teller som et åpningsledd, så bor står på andre plass foran jeg."},
                {"translation": "Jeg kørte bil i går.", "note": "Vanlig SVO-ordstilling med tidsleddet til slutt."},
                {"translation": "I går kørte jeg bil.", "note": "I går står først, så kørte blir stående på andre plass foran jeg."},
            ],
            "quiz": {
                "question": "Hvilken setning holder verbet på andre plass etter et tidsledd?",
                "options": ["I dag jeg fikk en bok.", "I dag fikk jeg en bok.", "I fikk dag jeg en bok."],
                "explanation": "I dag er et samlet åpningsledd, så fikk kommer rett etter det og foran jeg.",
            },
        },
        "sv": {
            "title": "Håll verbet på andra plats",
            "summary": "En huvudsats kan börja med ett tids- eller platsuttryck i stället för subjektet, så länge det finita verbet står kvar på andra plats.",
            "rules": [
                "V2-regeln gäller andra satsdelen, inte nödvändigtvis andra ordet. Ett flerordsuttryck som i dag räknas som en enhet.",
                "När du ställer ett adverb eller uttryck först placerar du verbet direkt efter det och flyttar subjektet bakom verbet.",
                "Lämna aldrig subjektet före verbet efter en framflyttad satsdel i en huvudsats.",
            ],
            "examples": [
                {"translation": "Jag bor i ett hus.", "note": "Subjektet jeg står först; finita verbet bor står som nummer två."},
                {"translation": "I ett hus bor jag.", "note": "I et hus räknas som en inledande satsdel, så bor står på andra plats före jeg."},
                {"translation": "Jag körde bil i går.", "note": "Standardordföljd (SVO) med tidsuttrycket sist."},
                {"translation": "I går körde jag bil.", "note": "I går står först, så kørte står kvar på andra plats före jeg."},
            ],
            "quiz": {
                "question": "Vilken mening håller verbet på andra plats efter ett tidsuttryck?",
                "options": ["I dag jeg fikk en bok.", "I dag fikk jeg en bok.", "I fikk dag jeg en bok."],
                "explanation": "I dag är en sammanhållen satsdel, så fikk kommer direkt efter den och före jeg.",
            },
        },
        "da": {
            "title": "Hold verbet på andenpladsen",
            "summary": "En hovedsætning kan begynde med et tids- eller stedsled i stedet for grundleddet, så længe udsagnsordet bliver stående på andenpladsen.",
            "rules": [
                "V2 betyder andet sætningsled, ikke nødvendigvis andet ord. Et udtryk på flere ord som i dag tæller som én enhed.",
                "Når du stiller et biord eller led forrest, sætter du udsagnsordet lige efter det og flytter grundleddet om bag udsagnsordet.",
                "Lad aldrig grundleddet stå foran udsagnsordet efter et foranstillet led i en hovedsætning.",
            ],
            "examples": [
                {"translation": "Jeg bor i et hus.", "note": "Grundleddet jeg står først; udsagnsordet bor står som nummer to."},
                {"translation": "I et hus bor jeg.", "note": "I et hus tæller som ét indledende led, så bor bliver på andenpladsen foran jeg."},
                {"translation": "Jeg kørte bil i går.", "note": "Almindelig SVO-ordstilling med tidsleddet til sidst."},
                {"translation": "I går kørte jeg bil.", "note": "I går står forrest, så kørte bliver på andenpladsen foran jeg."},
            ],
            "quiz": {
                "question": "Hvilken sætning holder udsagnsordet på andenpladsen efter et tidsled?",
                "options": ["I dag jeg fikk en bok.", "I dag fikk jeg en bok.", "I fikk dag jeg en bok."],
                "explanation": "I dag er ét samlet led, så fikk kommer lige efter det og foran jeg.",
            },
        },
        "nb": {
            "title": "Hold verbet på andre plass",
            "summary": "En hovedsetning kan begynne med et tids- eller stedsledd i stedet for subjektet, så lenge det finitte verbet blir stående på andre plass.",
            "rules": [
                "Verb-andre (V2) betyr andre setningsledd, ikke nødvendigvis andre ord. Et flerordsuttrykk som i dag teller som én enhet.",
                "Når du setter et adverb eller en frase først, plasserer du verbet rett etter og flytter subjektet bak verbet.",
                "La aldri subjektet stå foran verbet etter et fremflyttet ledd i en hovedsetning.",
            ],
            "examples": [
                {"translation": "Jeg bor i et hus.", "note": "Subjektet jeg står først; finitt verb bor står som nummer to."},
                {"translation": "I et hus bor jeg.", "note": "I et hus teller som ett åpningsledd, så bor blir på andre plass foran jeg."},
                {"translation": "Jeg kjørte bil i går.", "note": "Vanlig SVO-ordstilling med tidsleddet til slutt."},
                {"translation": "I går kjørte jeg bil.", "note": "I går står først, så kørte står på andre plass foran jeg."},
            ],
            "quiz": {
                "question": "Hvilken setning holder verbet på andre plass etter et tidsledd?",
                "options": ["I dag jeg fikk en bok.", "I dag fikk jeg en bok.", "I fikk dag jeg en bok."],
                "explanation": "I dag er én frase, så fikk kommer rett etter den og foran jeg.",
            },
        },
    },
    "questions-negation": {
        "project": {
            "title": "Still spørsmål og si nej",
            "summary": "Lag ja/nej-spørsmål og spørreordsspørsmål, og plasser ikke riktig i hovedsetninger og leddsetninger.",
            "rules": [
                "Start et ja/nej-spørsmål med det finitte verbet fulgt av subjektet (V1-ordstilling).",
                "I en hovedsetning står ikke etter det finitte verbet. Et kort utrykt objektspronomen (mig, dig, ham, henne, os, jer, dem) står foran ikke.",
                "I en leddsetning som begynner med at eller som, står ikke foran det finitte verbet.",
                "Kjerne-spørreord i Skandisk v2 er hvad /ˈvɑːd/, hvem /ˈvɛm/, hvor /ˈvʊr/, når /ˈnɔr/, hvordan og hvorfor.",
            ],
            "examples": [
                {"translation": "Bor du i et hus? — Ja.", "note": "Verbet bor står foran du. Ja svarer bekreftende."},
                {"translation": "Har du en bok? — Nej.", "note": "Bruk nej til svaret «nej», og ikke for at nekte en setning."},
                {"translation": "Hvor bor du? — Jeg bor i et hus.", "note": "Hvor spør om sted; bor kommer foran du."},
                {"translation": "Hvad gør ni i dag?", "note": "Hvad spør om en ting; gøre / gör har myk g /ˈjøː.rə/."},
                {"translation": "Hvem har en bok? — Anna har en bok.", "note": "Hvem er subjekt, så det står rett foran har."},
                {"translation": "Jeg har ikke en bok.", "note": "I en hovedsetning følger ikke etter har."},
                {"translation": "Jeg ser dig ikke.", "note": "Det korte objektspronomenet dig går foran ikke."},
                {"translation": "at jeg ikke har en bok", "note": "Inni en leddsetning kommer ikke foran har."},
            ],
            "quiz": {
                "question": "Hvilket spørsmål spør hvor noen bor?",
                "options": ["Hvor bor du?", "Hvem bor du?", "Hvad bor du?"],
                "explanation": "Hvor spør etter et sted, fulgt av verbet bor og subjektet du.",
            },
        },
        "sv": {
            "title": "Ställ frågor och säg nej",
            "summary": "Bilda ja/nej-frågor och frågeordsfrågor och placera ikke (inte) rätt i huvudsatser och bisatser.",
            "rules": [
                "Inled en ja/nej-fråga med det finita verbet följt av subjektet (V1-ordföljd).",
                "I en huvudsats står ikke efter det finita verbet. Ett kort obetonat objektspronomen (mig, dig, ham, henne, os, jer, dem) går före ikke.",
                "I en bisats som börjar med at eller som står ikke före det finita verbet.",
                "Grundläggande frågeord i Skandisk v2 är hvad /ˈvɑːd/ (vad), hvem /ˈvɛm/ (vem), hvor /ˈvʊr/ (var), når /ˈnɔr/ (när), hvordan (hur) och hvorfor (varför).",
            ],
            "examples": [
                {"translation": "Bor du i ett hus? — Ja.", "note": "Verbet bor står före du. Ja svarar «ja»."},
                {"translation": "Har du en bok? — Nej.", "note": "Använd nej som svar och ikke för att negera en sats."},
                {"translation": "Var bor du? — Jag bor i ett hus.", "note": "Hvor frågar efter plats; bor kommer före du."},
                {"translation": "Vad gör ni i dag?", "note": "Hvad frågar om något; gøre / gör har mjukt g /ˈjøː.rə/."},
                {"translation": "Vem har en bok? — Anna har en bok.", "note": "Hvem är subjekt och står därför direkt före har."},
                {"translation": "Jag har inte en bok.", "note": "I en huvudsats följer ikke efter har."},
                {"translation": "Jag ser dig inte.", "note": "Det korta objektspronomenet dig står före ikke."},
                {"translation": "att jag inte har en bok", "note": "Inne i en bisats kommer ikke före har."},
            ],
            "quiz": {
                "question": "Vilken fråga frågar var någon bor?",
                "options": ["Hvor bor du?", "Hvem bor du?", "Hvad bor du?"],
                "explanation": "Hvor frågar efter plats, följt av finita verbet bor och subjektet du.",
            },
        },
        "da": {
            "title": "Stil spørgsmål og sig nej",
            "summary": "Dan ja/nej-spørgsmål og hv-spørgsmål, og placer ikke rigtigt i hovedsætninger og ledsætninger.",
            "rules": [
                "Start et ja/nej-spørgsmål med det finitte verbum efterfulgt af grundleddet (V1-ordstilling).",
                "I en hovedsætning står ikke efter det finitte verbum. Et kort tryksvagt genstandsledsstedord (mig, dig, ham, henne, os, jer, dem) går foran ikke.",
                "I en ledsætning der begynder med at eller som, står ikke foran det finitte verbum.",
                "Kerne-spørgeord i Skandisk v2 er hvad /ˈvɑːd/, hvem /ˈvɛm/, hvor /ˈvʊr/, når /ˈnɔr/, hvordan og hvorfor.",
            ],
            "examples": [
                {"translation": "Bor du i et hus? — Ja.", "note": "Udsagnsordet bor står foran du. Ja svarer «ja»."},
                {"translation": "Har du en bog? — Nej.", "note": "Brug nej til svaret «nej», og ikke til at nægte en sætning."},
                {"translation": "Hvor bor du? — Jeg bor i et hus.", "note": "Hvor spørger om sted; bor kommer foran du."},
                {"translation": "Hvad laver I i dag?", "note": "Hvad spørger om en ting; gøre / gör har blødt g /ˈjøː.rə/."},
                {"translation": "Hvem har en bog? — Anna har en bog.", "note": "Hvem er grundled, så det står lige foran har."},
                {"translation": "Jeg har ikke en bog.", "note": "I en hovedsætning følger ikke efter har."},
                {"translation": "Jeg ser dig ikke.", "note": "Det korte stedord dig står foran ikke."},
                {"translation": "at jeg ikke har en bog", "note": "I en ledsætning kommer ikke foran har."},
            ],
            "quiz": {
                "question": "Hvilket spørgsmål spørger hvor nogen bor?",
                "options": ["Hvor bor du?", "Hvem bor du?", "Hvad bor du?"],
                "explanation": "Hvor spørger efter et sted, fulgt af udsagnsordet bor og grundleddet du.",
            },
        },
        "nb": {
            "title": "Still spørsmål og si nei",
            "summary": "Lag ja/nei-spørsmål og spørreordsspørsmål, og plasser ikke riktig i hovedsetninger og leddsetninger.",
            "rules": [
                "Start et ja/nei-spørsmål med det finitte verbet fulgt av subjektet (V1-ordstilling).",
                "I en hovedsetning står ikke etter det finitte verbet. Et kort trykklett objektspronomen (mig, dig, ham, henne, os, jer, dem) går foran ikke.",
                "I en leddsetning som starter med at eller som, står ikke foran det finitte verbet.",
                "Kjerne-spørreord i Skandisk v2 er hvad /ˈvɑːd/, hvem /ˈvɛm/, hvor /ˈvʊr/, når /ˈnɔr/, hvordan og hvorfor.",
            ],
            "examples": [
                {"translation": "Bor du i et hus? — Ja.", "note": "Verbet bor står foran du. Ja svarer «ja»."},
                {"translation": "Har du en bok? — Nei.", "note": "Bruk nej til svaret «nei», og ikke for å nekte en setning."},
                {"translation": "Hvor bor du? — Jeg bor i et hus.", "note": "Hvor spør om sted; bor kommer foran du."},
                {"translation": "Hva gjør dere i dag?", "note": "Hvad spør om en ting; gøre / gör har myk g /ˈjøː.rə/."},
                {"translation": "Hvem har en bok? — Anna har en bok.", "note": "Hvem er subjekt, så det står rett foran har."},
                {"translation": "Jeg har ikke en bok.", "note": "I en hovedsetning følger ikke etter har."},
                {"translation": "Jeg ser deg ikke.", "note": "Det korte objektspronomenet dig står foran ikke."},
                {"translation": "at jeg ikke har en bok", "note": "Inni en leddsetning kommer ikke foran har."},
            ],
            "quiz": {
                "question": "Hvilket spørsmål spør hvor noen bor?",
                "options": ["Hvor bor du?", "Hvem bor du?", "Hvad bor du?"],
                "explanation": "Hvor spør om sted, fulgt av det finitte verbet bor og subjektet du.",
            },
        },
    },
    "object-pronouns": {
        "project": {
            "title": "Bruk objektspronomen",
            "summary": "Pronomen bytter mellom subjekt-, objekt- og refleksivform etter rollen sin i setningen.",
            "rules": [
                "Objektspronomenene er mig, dig, ham, henne, oss / os, jer (flertall) og dem.",
                "Hold 2. person flertall samlet: ni (subjekt), jer (objekt) og jeres (eiendomsord).",
                "Det refleksive objektspronomenet er sig (for 3. person tilbake på subjektet: han, hun, de).",
                "Sjekk refleksive verbum i v2-ordboken for at se om sig hører til uttrykket.",
            ],
            "examples": [
                {"translation": "Anna gav mig en bok.", "note": "Anna er subjekt; mig er objekt."},
                {"translation": "Jeg ser dig. / Du ser mig.", "note": "Pronomen bytter mellom subjekt- og objektsform mens ser er uendret."},
                {"translation": "ni (subjekt) / jer (objekt) / jeres (eiendomsord)", "note": "Skandisk v2 holder ni, jer og jeres tydelig adskilt."},
                {"translation": "Jeg ser jer i morgen.", "note": "Jer er objektspronomenet i 2. person flertall."},
            ],
            "quiz": {
                "question": "Hvilket objektspronomen tiltaler flere personer i Skandisk v2?",
                "options": ["ni", "jer", "jeres"],
                "explanation": "Jer er flertall objektspronomen; ni er subjekt og jeres er eiendomsord.",
            },
        },
        "sv": {
            "title": "Använd objektspronomen",
            "summary": "Pronomen växlar mellan subjekts-, objekts- och reflexivform beroende på rollen i satsen.",
            "rules": [
                "Objektspronomenen är mig, dig, ham (honom), henne, oss / os, jer (er) och dem.",
                "Håll ihop 2:a person plural: ni (subjekt), jer (objekt) och jeres (possessivt «er/ert/era»).",
                "Det reflexiva objektspronomenet är sig (för 3:e person tillbaka på subjektet: han, hun, de).",
                "Kontrollera reflexiva verb i v2-ordboken för att se om sig ingår i uttrycket.",
            ],
            "examples": [
                {"translation": "Anna gav mig en bok.", "note": "Anna är subjekt; mig är objekt."},
                {"translation": "Jag ser dig. / Du ser mig.", "note": "Pronomen växlar mellan subjekts- och objektsform medan ser förblir oförändrat."},
                {"translation": "ni (subjekt) / er (objekt) / er, ert, era (possessivt)", "note": "Skandisk v2 håller ni, jer och jeres tydligt isär."},
                {"translation": "Jag ser er i morgon.", "note": "Jer är objektspronomenet i 2:a person plural."},
            ],
            "quiz": {
                "question": "Vilket objektspronomen tilltalar fler än en person i Skandisk v2?",
                "options": ["ni", "jer", "jeres"],
                "explanation": "Jer är pluralt objektspronomen; ni är subjekt och jeres är possessivt.",
            },
        },
        "da": {
            "title": "Brug genstandsledsstedord",
            "summary": "Stedord skifter mellem grundleds-, genstandsleds- og refleksiv form efter deres rolle i sætningen.",
            "rules": [
                "Genstandsledsstedordene er mig, dig, ham, henne (hende), oss / os, jer og dem.",
                "Hold 2. person flertal samlet: ni (grundled), jer (genstandsled) og jeres (ejestedord).",
                "Det refleksive stedord er sig (for 3. person tilbage på grundleddet: han, hun, de).",
                "Slå refleksive verber op i v2-ordbogen for at se, om sig hører til udtrykket.",
            ],
            "examples": [
                {"translation": "Anna gav mig en bog.", "note": "Anna er grundled; mig er genstandsled."},
                {"translation": "Jeg ser dig. / Du ser mig.", "note": "Stedord skifter mellem grundleds- og genstandsledsform mens ser ikke ændres."},
                {"translation": "I (grundled) / jer (genstandsled) / jeres (ejestedord)", "note": "Skandisk v2 holder ni, jer og jeres tydeligt adskilt."},
                {"translation": "Jeg ser jer i morgen.", "note": "Jer er genstandsledsstedordet i 2. person flertal."},
            ],
            "quiz": {
                "question": "Hvilket genstandsledsstedord tiltaler flere personer i Skandisk v2?",
                "options": ["ni", "jer", "jeres"],
                "explanation": "Jer er flertal genstandsled; ni er grundled og jeres er ejestedord.",
            },
        },
        "nb": {
            "title": "Bruk objektspronomen",
            "summary": "Pronomen veksler mellom subjekts-, objekts- og refleksiv form etter rollen sin i setningen.",
            "rules": [
                "Objektspronomenene er mig, dig, ham, henne, oss / os, jer (dere) og dem.",
                "Hold 2. person flertall samlet: ni (subjekt), jer (objekt) og jeres (eiendomsord).",
                "Det refleksive objektspronomenet er sig (for 3. person tilbake på subjektet: han, hun, de).",
                "Sjekk refleksive verb i v2-ordboken for å se om sig inngår i uttrykket.",
            ],
            "examples": [
                {"translation": "Anna ga meg en bok.", "note": "Anna er subjekt; mig er objekt."},
                {"translation": "Jeg ser deg. / Du ser meg.", "note": "Pronomen bytter mellom subjekts- og objektsform mens ser er uendret."},
                {"translation": "dere (subjekt) / dere (objekt) / deres (eiendomsord)", "note": "Skandisk v2 skiller tydelig mellom ni, jer og jeres."},
                {"translation": "Jeg ser dere i morgen.", "note": "Jer er objektspronomenet i 2. person flertall."},
            ],
            "quiz": {
                "question": "Hvilket objektspronomen tiltaler flere personer i Skandisk v2?",
                "options": ["ni", "jer", "jeres"],
                "explanation": "Jer er flertall objektspronomen; ni er subjekt og jeres er eiendomsord.",
            },
        },
    },
    "nouns": {
        "project": {
            "title": "Felleskjønn og intetkjønn",
            "summary": "Vanlige tellelige substantiv i Skandisk v2 har et fullt 8-formers mønster (ubestemt, bestemt, flertall og genitiv), mens 3 retningsord i entall bare viser de 4 entallsformene.",
            "rules": [
                "Felleskjønn i entall tar en; intetkjønn i entall tar den ubestemte artikkelen et (en bok, et hus). Hold tallordet ett adskilt fra artikkelen et.",
                "Bestemt entall legges til bak substantivet: -en (-n etter e) for felleskjønn, -et (-t etter e) for intetkjønn.",
                "Regelrette felleskjønnsord tar -er (-r etter e) i flertall og -erne i bestemt flertall. Regelrette enstavelses intetkjønnsord har ingen endelse i ubestemt flertall og -ene i bestemt flertall (hus → husene, bord → bordene).",
                "Vanlige tellelige substantiv i v2-ordboken viser alle 8 former (inkludert genitiv -s, eller apostrof etter s som hus') uten tomme celler. Tre retningsord som bare har entall (nord, syd, øst) viser bare de 4 entallsformene (nord / norden / nords / nordens) og utelater flertall.",
                "Utellelige ord som vann, mat, melk, kaffe og brød brukes uten en/et; uregelrette flertall som bok → bøker står direkte i ordboken.",
            ],
            "examples": [
                {"translation": "Jeg har en bok. / Jeg bor i et hus.", "note": "Bok er felleskjønn (en); hus er intetkjønn (et)."},
                {"translation": "en bok → boken → to bøker → bøkerne", "note": "Uregelrett omlydsflertall bøker, med regelrett bestemt flertall."},
                {"translation": "et hus → huset → to hus → husene", "note": "Intetkjønnsord tar -ene i bestemt flertall i Skandisk v2 (husene, bordene, eggene, skipene)."},
                {"translation": "en bil → bilen → to biler → bilerne", "note": "Regelrett felleskjønnsmønster."},
                {"translation": "Jeg drikker vann. / Jeg spiser frukt.", "note": "Utellelige substantiv brukes uten ubestemt artikkel."},
            ],
            "quiz": {
                "question": "Hvad er bestemt flertall av intetkjønnsordet hus i Skandisk v2?",
                "options": ["husen", "husene", "huserne"],
                "explanation": "Skandisk v2 bruker -ene for bestemt flertall i intetkjønn: et hus, huset, hus, husene.",
            },
        },
        "sv": {
            "title": "Utrum- och neutrumsubstantiv",
            "summary": "Vanliga räknebara substantiv i Skandisk v2 har ett fullständigt 8-formers paradigm (obestämd, bestämd, plural och genitiv), medan 3 väderstrecksord bara har de 4 singularformerna.",
            "rules": [
                "Utrum (en-ord) i singular tar en; neutrum (ett-ord) i singular tar den obestämda artikeln et (en bok, et hus). Skilj räkneordet ett från artikeln et.",
                "Bestämd singular sätts sist på substantivet: -en (-n efter e) för utrum, -et (-t efter e) för neutrum.",
                "Regelbundna utrumord får -er (-r efter e) i plural och -erne i bestämd plural. Regelbundna enstaviga neutrumord har nolländelse i obestämd plural och -ene i bestämd plural (hus → husene, bord → bordene).",
                "Vanliga räknebara substantiv i v2-ordboken anger alla 8 former (inklusive genitiv -s, eller apostrof efter s som hus') utan tomma celler. Tre väderstrecksord i singular (nord, syd, øst) har bara de 4 singularformerna (nord / norden / nords / nordens) och saknar plural.",
                "Ämnesord som vann, mat, melk, kaffe och brød står utan en/et; oregelbundna pluraler som bok → bøker står direkt i ordboken.",
            ],
            "examples": [
                {"translation": "Jag har en bok. / Jag bor i ett hus.", "note": "Bok är utrum (en); hus är neutrum (et)."},
                {"translation": "en bok → boken → två böcker → böckerna", "note": "Oregelbunden omljudsplural bøker, med regelbunden bestämd plural."},
                {"translation": "ett hus → huset → två hus → husen", "note": "Neutrumord tar -ene i bestämd plural i Skandisk v2 (husene, bordene, eggene, skipene)."},
                {"translation": "en bil → bilen → två bilar → bilarna", "note": "Regelbundet utrumparadigm."},
                {"translation": "Jag dricker vatten. / Jag äter frukt.", "note": "Ämnesord tar ingen obestämd artikel i vanliga påståenden."},
            ],
            "quiz": {
                "question": "Vad är bestämd plural av neutrumsubstantivet hus i Skandisk v2?",
                "options": ["husen", "husene", "huserne"],
                "explanation": "Skandisk v2 använder -ene för neutrum i bestämd plural: et hus, huset, hus, husene.",
            },
        },
        "da": {
            "title": "Fælleskøn og intetkøn",
            "summary": "Almindelige tællelige navneord i Skandisk v2 har et fuldt 8-formers paradigme (ubestemt, bestemt, flertal og genitiv), mens 3 verdenshjørner kun har de 4 entalsformer.",
            "rules": [
                "Fælleskøn i ental tager en; intetkøn i ental tager den ubestemte artikel et (en bok, et hus). Adskil talordet ett fra artiklen et.",
                "Bestemt ental hæftes på slutningen af navneordet: -en (-n efter e) for fælleskøn, -et (-t efter e) for intetkøn.",
                "Regelmæssige fælleskønsord får -er (-r efter e) i flertal og -erne i bestemt flertal. Regelmæssige enstavelses intetkønsord har nulendelse i ubestemt flertal og -ene i bestemt flertal (hus → husene, bord → bordene).",
                "Almindelige tællelige navneord i v2-ordbogen viser alle 8 former (inklusive genitiv -s, eller apostrof efter s som hus') uden tomme celler. Tre retningsord i ental (nord, syd, øst) har kun de 4 entalsformer (nord / norden / nords / nordens) og ingen flertalsformer.",
                "Stofnavne som vann, mat, melk, kaffe og brød står uden en/et; uregelmæssige flertalsformer som bok → bøker står direkte i ordbogen.",
            ],
            "examples": [
                {"translation": "Jeg har en bog. / Jeg bor i et hus.", "note": "Bok er fælleskøn (en); hus er intetkøn (et)."},
                {"translation": "en bog → bogen → to bøger → bøgerne", "note": "Uregelmæssig omlydsflertal bøker, med regelmæssig bestemt flertal."},
                {"translation": "et hus → huset → to huse → husene", "note": "Intetkønsord tager -ene i bestemt flertal i Skandisk v2 (husene, bordene, eggene, skipene)."},
                {"translation": "en bil → bilen → to biler → bilerne", "note": "Regelmæssigt fælleskønsparadigme."},
                {"translation": "Jeg drikker vand. / Jeg spiser frugt.", "note": "Stofnavne tager ingen ubestemt artikel i almindelige udsagn."},
            ],
            "quiz": {
                "question": "Hvad er bestemt flertal af intetkønsordet hus i Skandisk v2?",
                "options": ["husen", "husene", "huserne"],
                "explanation": "Skandisk v2 bruger -ene til bestemt flertal i intetkøn: et hus, huset, hus, husene.",
            },
        },
        "nb": {
            "title": "Felleskjønn og intetkjønn",
            "summary": "Vanlige tellelige substantiv i Skandisk v2 har et fullt 8-formers paradigme (ubestemt, bestemt, flertall og genitiv), mens 3 himmelretninger bare har de 4 entallsformene.",
            "rules": [
                "Felleskjønn i entall tar en; intetkjønn i entall tar den ubestemte artikkelen et (en bok, et hus). Skill tallordet ett fra artikkelen et.",
                "Bestemt entall legges til bak substantivet: -en (-n etter e) for felleskjønn, -et (-t etter e) for intetkjønn.",
                "Regelrette felleskjønnsord får -er (-r etter e) i flertall og -erne i bestemt flertall. Regelrette enstavelses intetkjønnsord har nullendelse i ubestemt flertall og -ene i bestemt flertall (hus → husene, bord → bordene).",
                "Vanlige tellelige substantiv i v2-ordboken oppgir alle 8 former (inkludert genitiv -s, eller apostrof etter s som hus') uten tomme celler. Tre retningsord som bare står i entall (nord, syd, øst) har bare de 4 entallsformene (nord / norden / nords / nordens) og utelater flertall.",
                "Masseord som vann, mat, melk, kaffe og brød står uten en/et; uregelrette flertall som bok → bøker står direkte i ordboken.",
            ],
            "examples": [
                {"translation": "Jeg har en bok. / Jeg bor i et hus.", "note": "Bok er felleskjønn (en); hus er intetkjønn (et)."},
                {"translation": "en bok → boken → to bøker → bøkene", "note": "Uregelrett omlydsflertall bøker, med regelrett bestemt flertall."},
                {"translation": "et hus → huset → to hus → husene", "note": "Intetkjønnsord tar -ene i bestemt flertall i Skandisk v2 (husene, bordene, eggene, skipene)."},
                {"translation": "en bil → bilen → to biler → bilene", "note": "Regelrett felleskjønnsparadigme."},
                {"translation": "Jeg drikker vann. / Jeg spiser frukt.", "note": "Masseord tar ingen ubestemt artikkel i vanlige utsagn."},
            ],
            "quiz": {
                "question": "Hva er bestemt flertall av intetkjønnsordet hus i Skandisk v2?",
                "options": ["husen", "husene", "huserne"],
                "explanation": "Skandisk v2 bruker -ene for bestemt flertall i intetkjønn: et hus, huset, hus, husene.",
            },
        },
    },
    "adjectives": {
        "project": {
            "title": "Bøy adjektiv etter substantiv",
            "summary": "Adjektiv samsvarer med felleskjønn, intetkjønn, flertall og bestemt form, og hvert v2-adjektiv viser formene som hører til klassen sin.",
            "rules": [
                "Bruk grunnformen med felleskjønn entall (en stor bok). Legg til -t for intetkjønn entall (et stort hus).",
                "Legg til -e for flertall og bestemte substantiv (to store bøker, den store boken).",
                "Påpekende pronomen er den (felleskjønn), det (intetkjønn) og de (flertall).",
                "Uregelrette kjerneadjektiv står fullt oppført i v2: liten / lite / små / bestemt lille; god / godt / gode; stor / stort / store.",
            ],
            "examples": [
                {"translation": "Jeg har en stor bok.", "note": "Felleskjønn entall bok tar grunnformen stor."},
                {"translation": "Jeg bor i et stort hus.", "note": "Intetkjønn entall hus tar stort."},
                {"translation": "Jeg har to store bøker.", "note": "Flertall bøker tar store."},
                {"translation": "en god bok / et godt hus / to gode bøker", "note": "Regelrett samsvar i felleskjønn, intetkjønn og flertall."},
                {"translation": "en liten bok / et lite hus / to små bøker / den lille boken", "note": "Liten → lite → små → lille er uregelrett; alle former står i v2."},
            ],
            "quiz": {
                "question": "Hvilket uttrykk bruker riktig intetkjønnsform av liten?",
                "options": ["et litent hus", "et lite hus", "et små hus"],
                "explanation": "Intetkjønn entall av liten er lite; små er flertall og lille er bestemt form.",
            },
        },
        "sv": {
            "title": "Anpassa adjektiv efter substantiv",
            "summary": "Adjektiv böjs efter utrum, neutrum, plural och bestämd form, och varje v2-adjektiv visar formerna som gäller för dess klass.",
            "rules": [
                "Använd grundformen med utrum singular (en stor bok). Lägg till -t för neutrum singular (et stort hus).",
                "Lägg till -e för plural och bestämd form (to store bøker, den store boken).",
                "Demonstrativa pronomen är den (utrum), det (neutrum) och de (plural).",
                "Oregelbundna kärnadjektiv finns helt utskrivna i v2: liten / lite / små / bestämd lille; god / godt / gode; stor / stort / store.",
            ],
            "examples": [
                {"translation": "Jag har en stor bok.", "note": "Utrum singular bok tar grundformen stor."},
                {"translation": "Jag bor i ett stort hus.", "note": "Neutrum singular hus tar stort."},
                {"translation": "Jag har två stora böcker.", "note": "Plural bøker tar store."},
                {"translation": "en bra bok / ett bra hus / två bra böcker", "note": "Regelbunden kongruens i utrum, neutrum och plural."},
                {"translation": "en liten bok / ett litet hus / två små böcker / den lilla boken", "note": "Liten → lite → små → lille är oregelbundet; alla former finns i v2."},
            ],
            "quiz": {
                "question": "Vilket uttryck använder rätt neutrumform av liten?",
                "options": ["et litent hus", "et lite hus", "et små hus"],
                "explanation": "Neutrum singular av liten är lite; små är plural och lille är bestämd form.",
            },
        },
        "da": {
            "title": "Bøj tillægsord efter navneord",
            "summary": "Tillægsord retter sig efter fælleskøn, intetkøn, flertal og bestemt form, og hvert v2-tillægsord viser de former der hører til dets klasse.",
            "rules": [
                "Brug grundformen med fælleskøn ental (en stor bok). Tilføj -t for intetkøn ental (et stort hus).",
                "Tilføj -e for flertal og bestemte navneord (to store bøker, den store boken).",
                "Påpegende stedord er den (fælleskøn), det (intetkøn) og de (flertal).",
                "Uregelmæssige kernetillægsord er fuldt opført i v2: liten / lite / små / bestemt lille; god / godt / gode; stor / stort / store.",
            ],
            "examples": [
                {"translation": "Jeg har en stor bog.", "note": "Fælleskøn ental bok tager grundformen stor."},
                {"translation": "Jeg bor i et stort hus.", "note": "Intetkøn ental hus tager stort."},
                {"translation": "Jeg har to store bøger.", "note": "Flertal bøker tager store."},
                {"translation": "en god bog / et godt hus / to gode bøger", "note": "Regelmæssig kongruens i fælleskøn, intetkøn og flertal."},
                {"translation": "en lille bog / et lille hus / to små bøger / den lille bog", "note": "Liten → lite → små → lille er uregelmæssigt; alle former står i v2."},
            ],
            "quiz": {
                "question": "Hvilket udtryk bruger den rigtige intetkønsform af liten?",
                "options": ["et litent hus", "et lite hus", "et små hus"],
                "explanation": "Intetkøn ental af liten er lite; små er flertal og lille er bestemt form.",
            },
        },
        "nb": {
            "title": "Bøy adjektiv etter substantiv",
            "summary": "Adjektiv samsvarer med felleskjønn, intetkjønn, flertall og bestemt form, og hvert v2-adjektiv viser formene som hører til klassen sin.",
            "rules": [
                "Bruk grunnformen med felleskjønn entall (en stor bok). Legg til -t for intetkjønn entall (et stort hus).",
                "Legg til -e for flertall og bestemte substantiv (to store bøker, den store boken).",
                "Demonstrativer er den (felleskjønn), det (intetkjønn) og de (flertall).",
                "Uregelrette kjerneadjektiv står fullstendig oppført i v2: liten / lite / små / bestemt lille; god / godt / gode; stor / stort / store.",
            ],
            "examples": [
                {"translation": "Jeg har en stor bok.", "note": "Felleskjønn entall bok tar grunnformen stor."},
                {"translation": "Jeg bor i et stort hus.", "note": "Intetkjønn entall hus tar stort."},
                {"translation": "Jeg har to store bøker.", "note": "Flertall bøker tar store."},
                {"translation": "en god bok / et godt hus / to gode bøker", "note": "Regelrett samsvar i felleskjønn, intetkjønn og flertall."},
                {"translation": "en liten bok / et lite hus / to små bøker / den lille boken", "note": "Liten → lite → små → lille er uregelrett; alle former står i v2."},
            ],
            "quiz": {
                "question": "Hvilket uttrykk bruker riktig intetkjønnsform av liten?",
                "options": ["et litent hus", "et lite hus", "et små hus"],
                "explanation": "Intetkjønn entall av liten er lite; små er flertall og lille er bestemt form.",
            },
        },
    },
    "possession": {
        "project": {
            "title": "Vis eierskap",
            "summary": "Eiendomsord markerer eieren, bøyes i kjønn og tall der det trengs, og bruker jeres for flertalls-«deres» (2. person).",
            "rules": [
                "Eiendomsord med kjønns- og tallbøyning: min/mitt/mine, din/ditt/dine, vår/vårt/våre og refleksivt sin/sitt/sine.",
                "Jeres /ˈjeː.rəs/ er Skandisk v2s ubøyelige flertalls-«deres» (2. person; deres, er og era forstås som inndata). Deres betyr 3. person flertall og endres ikke.",
                "Etter et eiendomsord tar adjektiv -e og substantivet står i ubestemt form (min store bok, jeres hus).",
                "Legg til -s for vanlig genitiv (Annas bok, bilens). Etter ord som slutter på s, x eller z brukes apostrof (hus') eller til + eier (en bok til Lars).",
            ],
            "examples": [
                {"translation": "Det er min bok. / Det er mitt hus.", "note": "Min samsvarer med felleskjønn bok; mitt med intetkjønn hus."},
                {"translation": "Det er mine bøker.", "note": "Mine er flertall og samsvarer med bøker."},
                {"translation": "Det er jeres hus. / Det er deres bil.", "note": "Jeres er 2. person flertall i Skandisk v2; deres er 3. person flertall."},
                {"translation": "Det er Annas bok. / Det er en bok til Lars.", "note": "Vanlig -s på Anna; til + Lars unngår dobbel -s etter Lars."},
            ],
            "quiz": {
                "question": "Hvilket ord betyr 2. person flertall eiendomsord («jeres / er / deres») i Skandisk v2?",
                "options": ["jer", "jeres", "deres"],
                "explanation": "Jeres er flertalls-«din/er» i Skandisk v2; jer er flertall objektspronomen, og deres betyr 3. person flertall.",
            },
        },
        "sv": {
            "title": "Visa ägande",
            "summary": "Possessiva pronomen anger ägaren, böjs efter genus och numerus där det behövs och använder jeres för pluralt «er/ert/era».",
            "rules": [
                "Possessiva pronomen med genus- och numerusböjning: min/mitt/mine, din/ditt/dine, vår/vårt/våre och reflexivt sin/sitt/sine.",
                "Jeres /ˈjeː.rəs/ är Skandisk v2:s oböjliga plurala «er/ert/era» (deres, er och era förstås vid inmatning). Deres betyder «deras» och ändras inte.",
                "Efter ett possessivt pronomen tar adjektiv -e och substantivet står i obestämd form (min store bok, jeres hus).",
                "Lägg till -s för vanlig genitiv (Annas bok, bilens). Efter ord som slutar på s, x eller z används apostrof (hus') eller til + ägare (en bok til Lars).",
            ],
            "examples": [
                {"translation": "Det är min bok. / Det är mitt hus.", "note": "Min hör till utrum bok; mitt till neutrum hus."},
                {"translation": "Det är mina böcker.", "note": "Mine är plural och stämmer med bøker."},
                {"translation": "Det är ert hus. / Det är deras bil.", "note": "Jeres betyder «er/ert/era» i Skandisk v2; deres betyder «deras»."},
                {"translation": "Det är Annas bok. / Det är en bok till Lars.", "note": "Vanligt -s på Anna; til + Lars undviker dubbelt -s efter Lars."},
            ],
            "quiz": {
                "question": "Vilket ord betyder pluralt «er/ert/era» i Skandisk v2?",
                "options": ["jer", "jeres", "deres"],
                "explanation": "Jeres är pluralt «er/ert/era» i Skandisk v2; jer är pluralt objektspronomen och deres betyder «deras».",
            },
        },
        "da": {
            "title": "Vis ejerskab",
            "summary": "Ejestedord viser ejeren, bøjes i køn og tal hvor det kræves, og bruger jeres for 2. person flertal.",
            "rules": [
                "Ejestedord med køns- og talbøjning: min/mitt/mine, din/ditt/dine, vår/vårt/våre og refleksivt sin/sitt/sine.",
                "Jeres /ˈjeː.rəs/ er Skandisk v2's ubøjelige ejestedord i 2. person flertal (deres, er og era forstås som input). Deres betyder 3. person flertal og forbliver uændret.",
                "Efter et ejestedord tager tillægsord -e, og navneordet står i ubestemt form (min store bok, jeres hus).",
                "Tilføj -s ved almindelig ejefald (Annas bok, bilens). Efter ord der ender på s, x eller z bruges apostrof (hus') eller til + ejer (en bok til Lars).",
            ],
            "examples": [
                {"translation": "Det er min bog. / Det er mit hus.", "note": "Min passer til fælleskøn bok; mitt til intetkøn hus."},
                {"translation": "Det er mine bøger.", "note": "Mine er flertal og passer til bøker."},
                {"translation": "Det er jeres hus. / Det er deres bil.", "note": "Jeres er 2. person flertal i Skandisk v2; deres er 3. person flertal."},
                {"translation": "Det er Annas bog. / Det er en bog til Lars.", "note": "Almindeligt -s på Anna; til + Lars undgår et ekstra -s efter Lars."},
            ],
            "quiz": {
                "question": "Hvilket ord betyder «jeres» (2. person flertal) i Skandisk v2?",
                "options": ["jer", "jeres", "deres"],
                "explanation": "Jeres er 2. person flertal ejestedord i Skandisk v2; jer er genstandsled og deres er 3. person flertal.",
            },
        },
        "nb": {
            "title": "Vis eierskap",
            "summary": "Eiendomsord markerer eieren, bøyes i kjønn og tall der det kreves, og bruker jeres for 2. person flertall.",
            "rules": [
                "Eiendomsord med kjønns- og tallbøyning: min/mitt/mine, din/ditt/dine, vår/vårt/våre og refleksivt sin/sitt/sine.",
                "Jeres /ˈjeː.rəs/ er Skandisk v2s ubøyelige 2. person flertall («deres» til flere personer; deres, er og era forstås som inndata). Deres betyr 3. person flertall.",
                "Etter et eiendomsord får adjektiv -e og substantivet står i ubestemt form (min store bok, jeres hus).",
                "Legg til -s for vanlig genitiv (Annas bok, bilens). Etter ord som ender på s, x eller z brukes apostrof (hus') eller til + eier (en bok til Lars).",
            ],
            "examples": [
                {"translation": "Det er min bok. / Det er mitt hus.", "note": "Min samsvarer med felleskjønn bok; mitt med intetkjønn hus."},
                {"translation": "Det er mine bøker.", "note": "Mine er flertall og samsvarer med bøker."},
                {"translation": "Det er deres (2. pl.) hus. / Det er deres (3. pl.) bil.", "note": "Jeres er 2. person flertall i Skandisk v2; deres er 3. person flertall."},
                {"translation": "Det er Annas bok. / Det er en bok til Lars.", "note": "Vanlig -s på Anna; til + Lars unngår dobbel -s etter Lars."},
            ],
            "quiz": {
                "question": "Hvilket ord betyr 2. person flertall eiendomsord («deres» om flere tiltalte) i Skandisk v2?",
                "options": ["jer", "jeres", "deres"],
                "explanation": "Jeres er 2. person flertall eiendomsord i Skandisk v2; jer er objektspronomen og deres betyr 3. person flertall.",
            },
        },
    },
    "verbs-time": {
        "project": {
            "title": "Bruk verbumformer",
            "summary": "Enkeltordsverbum i v2 har et 9-formers mønster (infinitiv, presens, preteritum, supinum, imperativ, partisipp og passiv), mens flerordsuttrykk (som gå fra) har 7 aktive former.",
            "rules": [
                "Bruk at foran en frittstående infinitiv. Etter et modalverb (kan, vil, skal, må, bør) utelates at.",
                "Regelrett presens legger til -r på infinitiv. Uregelrette presensformer som er (av være), gør (av gøre) og modalpresens (kan, vil, skal, må, bør) står oppført i v2.",
                "Preteritum og supinum (brukt etter har / hadde) er oppført for hvert eneste verbum i v2-ordboken — både svake (-te/-t eller -et/-et) og sterke/uregelrette (få/fikk/fått, ge/gav/gitt, se/så/sett, sove/sov/sovet).",
                "Presens partisipp slutter på -ende (lesende, sovende, kørende). Imperativ sløyfer utlydende -e på regelrette stammer (les, kør, sov).",
            ],
            "examples": [
                {"translation": "Jeg kan lese en bok.", "note": "Modalverbet kan + ren infinitiv lese — ingen at mellom dem."},
                {"translation": "at lese / leser / leste / har lest", "note": "Fullt mønster for svakt verbum i Skandisk v2."},
                {"translation": "at sove / sover / sov / har sovet", "note": "Sterkt verbum med full preteritum og supinum i v2."},
                {"translation": "at ge / ger / gav / har gitt", "note": "Fullt mønster for ge (myk g /ˈjeː/)."},
                {"translation": "at få / får / fikk / har fått", "note": "Fullt mønster for få."},
                {"translation": "at behøve / behøver / behøvde / har behøvd", "note": "Trenge (trenger / trengte / trengt) er også godkjent."},
            ],
            "quiz": {
                "question": "Hvordan danner du perfektum («har lest») i Skandisk v2?",
                "options": ["har + infinitiv (har lese)", "har + supinum (har lest)", "er + presens partisipp (er lesende)"],
                "explanation": "Bruk har (eller preteritum hadde) pluss verbets supinumform (har lest, har sovet, har fått).",
            },
        },
        "sv": {
            "title": "Använd verbformer",
            "summary": "Enkla verb i v2 har ett 9-formers paradigm (infinitiv, presens, preteritum, supinum, imperativ, particip och passiv), medan flerordsverb (som gå fra) har 7 aktiva former.",
            "rules": [
                "Använd at före en fristående infinitiv («att …»). Efter ett modalverb (kan, vil, skal, må, bør) utelämnas at.",
                "Regelbundet presens lägger till -r på infinitiven. Oregelbundna presensformer som er (av være), gør (av gøre) och modalpresens (kan, vil, skal, må, bør) listas i v2.",
                "Preteritum och supinum (efter har / hadde) finns för varje verb i v2-ordboken — både svaga (-te/-t eller -et/-et) och starka/oregelbundna (få/fikk/fått, ge/gav/gitt, se/så/sett, sove/sov/sovet).",
                "Presens particip slutar på -ende (lesende, sovende, kørende). Imperativ tar bort slut-e på regelbundna stammar (les, kør, sov).",
            ],
            "examples": [
                {"translation": "Jag kan läsa en bok.", "note": "Modalverbet kan + ren infinitiv lese — inget at emellan."},
                {"translation": "att läsa / läser / läste / har läst", "note": "Fullständigt svagt verbparadigm i Skandisk v2."},
                {"translation": "att sova / sover / sov / har sovit", "note": "Starkt verb med full preteritum och supinum i v2."},
                {"translation": "att ge / ger / gav / har gett", "note": "Fullständigt paradigm för ge (mjukt g /ˈjeː/)."},
                {"translation": "att få / får / fick / har fått", "note": "Fullständigt paradigm för få."},
                {"translation": "att behöva / behöver / behövde / har behövt", "note": "Trenge (trenger / trengte / trengt) är också godkänt."},
            ],
            "quiz": {
                "question": "Hur bildar du perfekt («har läst») i Skandisk v2?",
                "options": ["har + infinitiv (har lese)", "har + supinum (har lest)", "er + presens particip (er lesende)"],
                "explanation": "Använd har (eller preteritum hadde) plus verbets supinumform (har lest, har sovet, har fått).",
            },
        },
        "da": {
            "title": "Brug udsagnsordsformer",
            "summary": "Enkeltordsverber i v2 har et 9-formers paradigme (infinitiv, nutid, datid, kort tillægsform, bydemåde, tillægsformer og passiv), mens flerordsudtryk (som gå fra) har 7 aktive former.",
            "rules": [
                "Brug at foran en selvstændig infinitiv. Efter et modalverbum (kan, vil, skal, må, bør) udelades at.",
                "Regelmæssig nutid tilføjer -r til infinitiven. Uregelmæssige nutidsformer som er (af være), gør (af gøre) og modalnutid (kan, vil, skal, må, bør) står opført i v2.",
                "Datid og kort tillægsform (efter har / hadde) findes for hvert eneste udsagnsord i v2-ordbogen — både svage (-te/-t eller -et/-et) og stærke/uregelmæssige (få/fikk/fått, ge/gav/gitt, se/så/sett, sove/sov/sovet).",
                "Lang tillægsform ender på -ende (lesende, sovende, kørende). Bydemåde fjerner udlydende -e på regelmæssige stammer (les, kør, sov).",
            ],
            "examples": [
                {"translation": "Jeg kan læse en bog.", "note": "Modalverbet kan + ren infinitiv lese — intet at imellem."},
                {"translation": "at læse / læser / læste / har læst", "note": "Komplet svagt verbeparadigme i Skandisk v2."},
                {"translation": "at sove / sover / sov / har sovet", "note": "Stærkt udsagnsord med fuld datid og førnutid i v2."},
                {"translation": "at give / giver / gav / har givet", "note": "Komplet paradigme for ge (blødt g /ˈjeː/)."},
                {"translation": "at få / får / fik / har fået", "note": "Komplet paradigme for få."},
                {"translation": "at behøve / behøver / behøvede / har behøvet", "note": "Trenge (trenger / trengte / trengt) er også godkendt."},
            ],
            "quiz": {
                "question": "Hvordan danner du førnutid («har læst») i Skandisk v2?",
                "options": ["har + infinitiv (har lese)", "har + supinum / kort tillægsform (har lest)", "er + lang tillægsform (er lesende)"],
                "explanation": "Brug har (eller datid hadde) plus verbets supinumform (har lest, har sovet, har fått).",
            },
        },
        "nb": {
            "title": "Bruk verbformer",
            "summary": "Enkeltordsverb i v2 har et 9-formers paradigme (infinitiv, presens, preteritum, supinum, imperativ, partisipper og passiv), mens flerordsverb (som gå fra) har 7 aktive former.",
            "rules": [
                "Bruk at foran en frittstående infinitiv («å …»). Etter et modalverb (kan, vil, skal, må, bør) utelates at.",
                "Regelrett presens legger til -r på infinitiv. Uregelrette presensformer som er (av være), gør (av gøre) og modalpresens (kan, vil, skal, må, bør) står oppført i v2.",
                "Preteritum og supinum (etter har / hadde) er oppført for hvert eneste verb i v2-ordboken — både svake (-te/-t eller -et/-et) og sterke/uregelrette (få/fikk/fått, ge/gav/gitt, se/så/sett, sove/sov/sovet).",
                "Presens partisipp ender på -ende (lesende, sovende, kørende). Imperativ sløyfer -e på regelrette stammer (les, kør, sov).",
            ],
            "examples": [
                {"translation": "Jeg kan lese en bok.", "note": "Modalverbet kan + ren infinitiv lese — ingen at mellom dem."},
                {"translation": "å lese / leser / leste / har lest", "note": "Fullstendig svakt verbparadigme i Skandisk v2."},
                {"translation": "å sove / sover / sov / har sovet", "note": "Sterkt verb med full preteritum og supinum i v2."},
                {"translation": "å gi / gir / ga / har gitt", "note": "Fullstendig paradigme for ge (myk g /ˈjeː/)."},
                {"translation": "å få / får / fikk / har fått", "note": "Fullstendig paradigme for få."},
                {"translation": "å behøve / behøver / behøvde / har behøvd", "note": "Trenge (trenger / trengte / trengt) er også godkjent."},
            ],
            "quiz": {
                "question": "Hvordan danner du perfektum («har lest») i Skandisk v2?",
                "options": ["har + infinitiv (har lese)", "har + supinum (har lest)", "er + presens partisipp (er lesende)"],
                "explanation": "Bruk har (eller preteritum hadde) pluss verbets supinumform (har lest, har sovet, har fått).",
            },
        },
    },
    "comparison": {
        "project": {
            "title": "Sammenlign ting",
            "summary": "Lag komparativ og superlativ med -ere/-est, uregelrette stammer eller mer/mest for lengre adjektiv.",
            "rules": [
                "De fleste korte gradbøyelige adjektiv tar -ere (komparativ) og -est eller -st (superlativ, med -st på -ig og -som som kunstig → kunstigere → kunstigst). Fjorten ikke-gradbøyelige adjektivformer (som ordenstallene første, andre, tredje, samt neste, nuværende, aktuell, ubestemt viss og fel) viser bare de 4 positivformene uten gradbøyning.",
                "Uregelrette kjerneformer er god → bedre → best, stor → større → størst, liten → mindre → minst og få → færre → færrest.",
                "Lengre adjektiv og partisipp-adjektiv bruker mer og mest. Foran et bestemt substantiv legger regelrette syntetiske superlativ til -e (den beste boken, det største huset, den kunstigste løsningen), mens analytiske bruker mest + bestemt form.",
                "Sjekk v2-ordboken for at se oppgitte komparativ- og superlativformer — og utelat gradbøyning på ikke-gradbøyelige oppslag.",
            ],
            "examples": [
                {"translation": "en god bok → en bedre bok → den beste boken", "note": "God / bedre / best er uregelrett."},
                {"translation": "et stort hus → et større hus → det største huset", "note": "Stor / større / størst."},
                {"translation": "et lite hus → et mindre hus → det minste huset", "note": "Liten (intetkjønn lite) / mindre / minst."},
                {"translation": "kunstig / kunstigere / kunstigst", "note": "Regelrett -ig-gradbøyning (-ere / -st) oppført i v2; foran et bestemt substantiv legges -e til (den kunstigste). Konstgjord er også godkjent."},
            ],
            "quiz": {
                "question": "Hvad er komparativformen av god i Skandisk v2?",
                "options": ["godere", "bedre", "større"],
                "explanation": "God har den uregelrette gradbøyningen god → bedre → best.",
            },
        },
        "sv": {
            "title": "Jämför saker",
            "summary": "Bilda komparativ och superlativ med -ere/-est, oregelbundna stammar eller mer/mest för längre adjektiv.",
            "rules": [
                "De flesta korta komparerbara adjektiv tar -ere (komparativ) och -est eller -st (superlativ, med -st på -ig och -som som kunstig → kunstigere → kunstigst). Fjorton icke-komparerbara adjektivformer (som ordningstalen første, andre, tredje samt neste, nuværende, aktuell, obestämt viss och fel) visar bara de 4 positivformerna utan komparation.",
                "Oregelbundna kärnformer är god → bedre → best, stor → større → størst, liten → mindre → minst och få → færre → færrest.",
                "Längre adjektiv och participadjektiv använder mer och mest. Före ett bestämt substantiv lägger regelbundna syntetiska superlativ till -e (den beste boken, det største huset, den kunstigste …), medan analytiska använder mest + bestämd form.",
                "Kontrollera i v2-ordboken vilka komparativ- och superlativformer som anges — och undvik komparation på icke-komparerbara poster.",
            ],
            "examples": [
                {"translation": "en bra bok → en bättre bok → den bästa boken", "note": "God / bedre / best är oregelbundet."},
                {"translation": "ett stort hus → ett större hus → det största huset", "note": "Stor / større / størst."},
                {"translation": "ett litet hus → ett mindre hus → det minsta huset", "note": "Liten (neutrum lite) / mindre / minst."},
                {"translation": "konstgjord / mer konstgjord / mest konstgjord", "note": "Regelbunden -ig-komparation (-ere / -st) listad i v2; före bestämt substantiv läggs -e till (den kunstigste). Konstgjord godkänns också."},
            ],
            "quiz": {
                "question": "Vad är komparativformen av god i Skandisk v2?",
                "options": ["godere", "bedre", "større"],
                "explanation": "God har den oregelbundna komparationen god → bedre → best.",
            },
        },
        "da": {
            "title": "Sammenlign ting",
            "summary": "Dan komparativ og superlativ med -ere/-est, uregelmæssige stammer eller mer/mest ved længere tillægsord.",
            "rules": [
                "De fleste korte gradbøjelige tillægsord tager -ere (komparativ) og -est eller -st (superlativ, med -st på -ig og -som som kunstig → kunstigere → kunstigst). Fjorten ikke-gradbøjelige tillægsordsformer (som ordenstallene første, andre, tredje samt neste, nuværende, aktuell, ubestemt viss og fel) viser kun de 4 grundformer uden gradbøjning.",
                "Uregelmæssige kerneformer er god → bedre → best, stor → større → størst, liten → mindre → minst og få → færre → færrest.",
                "Længere tillægsord og tillægsformer bruger mer og mest. Foran et bestemt navneord tilføjer regelmæssige syntetiske superlativer -e (den beste boken, det største huset, den kunstigste …), mens analytiske bruger mest + bestemt form.",
                "Slå op i v2-ordbogen for at se de angivne komparativ- og superlativformer — og udelad gradbøjning ved ikke-gradbøjelige opslag.",
            ],
            "examples": [
                {"translation": "en god bog → en bedre bog → den bedste bog", "note": "God / bedre / best er uregelmæssigt."},
                {"translation": "et stort hus → et større hus → det største hus", "note": "Stor / større / størst."},
                {"translation": "et lille hus → et mindre hus → det mindste hus", "note": "Liten (intetkøn lite) / mindre / minst."},
                {"translation": "kunstig / kunstigere / kunstigst", "note": "Regelmæssig -ig-gradbøjning (-ere / -st) opført i v2; foran et bestemt navneord tilføjes -e (den kunstigste). Konstgjord er også godkendt."},
            ],
            "quiz": {
                "question": "Hvad er komparativformen af god i Skandisk v2?",
                "options": ["godere", "bedre", "større"],
                "explanation": "God har den uregelmæssige gradbøjning god → bedre → best.",
            },
        },
        "nb": {
            "title": "Sammenlign ting",
            "summary": "Lag komparativ og superlativ med -ere/-est, uregelrette stammer eller mer/mest for lengre adjektiv.",
            "rules": [
                "De fleste korte gradbøyelige adjektiv tar -ere (komparativ) og -est eller -st (superlativ, med -st på -ig og -som som kunstig → kunstigere → kunstigst). Fjorten ikke-gradbøyelige adjektivformer (som ordenstallene første, andre, tredje samt neste, nuværende, aktuell, ubestemt viss og fel) viser bare de 4 positivformene uten gradbøyning.",
                "Uregelrette kjerneformer er god → bedre → best, stor → større → størst, liten → mindre → minst og få → færre → færrest.",
                "Lengre adjektiv og partisipp-adjektiv bruker mer og mest. Foran et bestemt substantiv legger regelrette syntetiske superlativer til -e (den beste boken, det største huset, den kunstigste …), mens analytiske bruker mest + bestemt form.",
                "Sjekk v2-ordboken for å se oppgitte komparativ- og superlativformer — og utelat gradbøyning på ikke-gradbøyelige oppslag.",
            ],
            "examples": [
                {"translation": "en god bok → en bedre bok → den beste boken", "note": "God / bedre / best er uregelrett."},
                {"translation": "et stort hus → et større hus → det største huset", "note": "Stor / større / størst."},
                {"translation": "et lite hus → et mindre hus → det minste huset", "note": "Liten (intetkjønn lite) / mindre / minst."},
                {"translation": "kunstig / kunstigere / kunstigst", "note": "Regelrett -ig-gradbøyning (-ere / -st) oppført i v2; foran et bestemt substantiv legges -e til (den kunstigste). Konstgjord er også godkjent."},
            ],
            "quiz": {
                "question": "Hva er komparativformen av god i Skandisk v2?",
                "options": ["godere", "bedre", "større"],
                "explanation": "God har den uregelrette gradbøyningen god → bedre → best.",
            },
        },
    },
    "passive-wordbuilding": {
        "project": {
            "title": "Passiv, sammensetninger og falske venner",
            "summary": "Bruk -s-passiv eller bli + perfektum partisipp rent, og pass på de skandinaviske falske vennene som v2 sporer.",
            "rules": [
                "Enkeltordsverbum i v2 viser -s-passiv infinitiv og presens (leses, køres, gjøres) samt perfektum partisipp for bli + partisipp; flerordsuttrykk som gå fra har ikke automatisk -s-passiv.",
                "Når du taler til blandede skandinaviske lyttere, velg aktive setninger eller tydelige passivformer fra ordboken.",
                "Skandisk v2 sporer 604 oppslag med 763 strukturerte merknader om falske venner og homografer for engelske, danske, svenske og norske talere.",
                "Viktige v2-løsninger mot falske venner: morgenmad/frukost (unngår dansk frokost = lunsj), innen/føre (unngår før), gutt/dreng (unngår svensk kille), damm (unngår svensk dam), gruve/mine, gå fra/forlade.",
            ],
            "examples": [
                {"translation": "Boken leses av mange.", "note": "-s-passiv presens leses, rett fra v2-verbtabellen."},
                {"translation": "bli + [perfektum partisipp]", "note": "Bruk bli + perfektum partisipp for hendelser eller endringer."},
                {"translation": "gutt (dreng) · damm · gruve (mine)", "note": "Valgt for at unngå kollisjoner mellom språkene; velg ditt eget språk i v2-ordboken for at markere fellene dine."},
            ],
            "quiz": {
                "question": "Hvorfor bruker Skandisk v2 morgenmad (eller frukost) i stedet for frokost?",
                "options": [
                    "Frokost betyr «lunsj» på dansk og skaper en alvorlig falsk venn",
                    "Frokost kan ikke uttales på norsk",
                    "Morgenmad er det eneste ordet på svensk",
                ],
                "explanation": "Frokost betyr morgenmåltid på norsk men lunsj på dansk; morgenmad og frukost unngår kollisjonen.",
            },
        },
        "sv": {
            "title": "Passiv, sammansättningar och falska vänner",
            "summary": "Använd s-passiv eller bli + perfekt particip rent, och håll koll på de skandinaviska falska vänner som v2 spårar.",
            "rules": [
                "Enkla v2-verb listar s-passiv i infinitiv och presens (leses, køres, gjøres) samt perfekt particip för bli + particip; flerordsverb som gå fra saknar automatisk s-passiv.",
                "När du talar till blandade skandinaviska lyssnare, välj aktiva meningar eller tydliga passivformer från ordboken.",
                "Skandisk v2 spårar 604 poster med 763 strukturerade varningar om falska vänner och homografer för engelska, danska, svenska och norska talare.",
                "Viktiga v2-val mot falska vänner: morgenmad/frukost (undviker danskt frokost = lunch), innen/føre (undviker før), gutt/dreng (undviker kille), damm (undviker dam), gruve/mine, gå fra/forlade.",
            ],
            "examples": [
                {"translation": "Boken läses av många.", "note": "s-passiv presens leses, direkt från v2-verbtabellen."},
                {"translation": "bli + [perfekt particip]", "note": "Använd bli + perfekt particip för händelser eller förändringar."},
                {"translation": "pojke · damm · gruva", "note": "Valda för att undvika krockar mellan språken; välj ditt språk i v2-ordboken för att markera dina fällor."},
            ],
            "quiz": {
                "question": "Varför använder Skandisk v2 morgenmad (eller frukost) i stället för frokost?",
                "options": [
                    "Frokost betyder «lunch» på danska och blir en allvarlig falsk vän",
                    "Frokost kan inte uttalas på norska",
                    "Morgenmad är det enda ordet på svenska",
                ],
                "explanation": "Frokost betyder frukost på norska men lunch på danska; morgenmad och frukost undviker krocken.",
            },
        },
        "da": {
            "title": "Passiv, sammensætninger og falske venner",
            "summary": "Brug s-passiv eller bli + kort tillægsform rent, og hold øje med de skandinaviske falske venner som v2 registrerer.",
            "rules": [
                "Enkeltordsverber i v2 viser s-passiv i infinitiv og nutid (leses, køres, gjøres) samt kort tillægsform til bli + tillægsform; flerordsudtryk som gå fra har ikke automatisk s-passiv.",
                "Når du taler til blandede skandinaviske lyttere, foretræk aktive sætninger eller tydelige passivformer fra ordbogen.",
                "Skandisk v2 sporer 604 opslag med 763 strukturerede noter om falske venner og homografer for engelske, danske, svenske og norske talere.",
                "Vigtige v2-løsninger mod falske venner: morgenmad/frukost (undgår frokost-forveksling), innen/føre (undgår før), gutt/dreng (undgår svensk kille), damm (undgår svensk dam), gruve/mine, gå fra/forlade.",
            ],
            "examples": [
                {"translation": "Bogen læses af mange.", "note": "s-passiv nutid leses, direkte fra v2-verbetabellen."},
                {"translation": "blive + [kort tillægsform]", "note": "Brug bli + kort tillægsform ved hændelser eller ændringer."},
                {"translation": "dreng · dam · mine", "note": "Valgt for at undgå kollisioner mellem sprogene; vælg dit sprog i v2-ordbogen for at fremhæve dine fælder."},
            ],
            "quiz": {
                "question": "Hvorfor bruger Skandisk v2 morgenmad (eller frukost) i stedet for frokost?",
                "options": [
                    "Frokost betyder middagsmad på dansk og skaber en alvorlig falsk ven",
                    "Frokost kan ikke udtales på norsk",
                    "Morgenmad er det eneste ord på svensk",
                ],
                "explanation": "Frokost betyder morgenmad på norsk men frokost på dansk; morgenmad og frukost undgår kollisionen.",
            },
        },
        "nb": {
            "title": "Passiv, sammensetninger og falske venner",
            "summary": "Bruk s-passiv eller bli + perfektum partisipp rent, og pass på de skandinaviske falske vennene som v2 sporer.",
            "rules": [
                "Enkeltordsverb i v2 viser s-passiv infinitiv og presens (leses, køres, gjøres) samt perfektum partisipp for bli + partisipp; flerordsverb som gå fra mangler automatisk s-passiv.",
                "Når du snakker til blandede skandinaviske lyttere, velg aktive setninger eller tydelige passivformer fra ordboken.",
                "Skandisk v2 sporer 604 oppslag med 763 strukturerte merknader om falske venner og homografer for engelske, danske, svenske og norske talere.",
                "Viktige v2-løsninger mot falske venner: morgenmad/frukost (unngår dansk frokost = lunsj), innen/føre (unngår før), gutt/dreng (unngår svensk kille), damm (unngår svensk dam), gruve/mine, gå fra/forlade.",
            ],
            "examples": [
                {"translation": "Boken leses av mange.", "note": "s-passiv presens leses, rett fra v2-verbtabellen."},
                {"translation": "bli + [perfektum partisipp]", "note": "Bruk bli + perfektum partisipp ved hendelser eller endringer."},
                {"translation": "gutt · dam · gruve", "note": "Valgt for å unngå kollisjoner mellom språkene; velg ditt eget språk i v2-ordboken for å markere fellene dine."},
            ],
            "quiz": {
                "question": "Hvorfor bruker Skandisk v2 morgenmad (eller frukost) i stedet for frokost?",
                "options": [
                    "Frokost betyr «lunsj» på dansk og skaper en alvorlig falsk venn",
                    "Frokost kan ikke uttales på norsk",
                    "Morgenmad er det eneste ordet på svensk",
                ],
                "explanation": "Frokost betyr frokost på norsk men lunsj på dansk; morgenmad og frukost unngår kollisjonen.",
            },
        },
    },
    "numbers": {
        "project": {
            "title": "Tall, datoer og penger",
            "summary": "Sammensatte tall setter tiere foran enere, og datoer, klokkeslett og beløp følger tydelige nordiske formater.",
            "rules": [
                "Nul til ti: nul, en/ett, to, tre, fire, fem, seks, sju, åtte, nio, ti. Hold tallordet ett (intetkjønn «1») adskilt fra den ubestemte artikkelen et (som i et hus).",
                "Sett tiere foran enere: tjugo to (22). Unngå dansk omvendt rekkefølge (toogtyve).",
                "Skriv ordenstall som sifre med punktum: 1., 2., 21. Bruk oppførte v2-ord som første, andre, tredje når du skriver dem med bokstaver.",
                "Skriv datoer som ÅÅÅÅ-MM-DD eller DD.MM.ÅÅÅÅ (unngå skråstreker). Bruk 24-timers klokke med tidssone ved behov.",
                "Bruk desimalkomma, mellomrom mellom tusener og ISO-valutakode (NOK, SEK, DKK, EUR).",
            ],
            "examples": [
                {"translation": "Jeg har to bøker og tre hus.", "note": "Tallord står foran flertallssubstantiv (bøker, hus)."},
                {"translation": "tjugo to (22)", "note": "Tiere foran enere (tjugo + to)."},
                {"translation": "21.", "note": "Standard nordisk skriftformat for ordenstall."},
                {"translation": "12 345,67 norske kroner", "note": "Mellomrom for tusener, desimalkomma, ISO-valutakode."},
                {"translation": "26. desember 2026", "note": "ISO 8601-datoformat."},
            ],
            "quiz": {
                "question": "Hvordan skrives tallet 22 i Skandisk v2?",
                "options": ["to tjugo", "tjugo to", "nio tjugo"],
                "explanation": "Tiere står alltid foran enere: tjugo to (av tjugo + to).",
            },
        },
        "sv": {
            "title": "Tal, datum och pengar",
            "summary": "Sammansatta tal sätter tiotal före ental, och datum, tider och belopp följer tydliga nordiska format.",
            "rules": [
                "Noll till tio: nul, en/ett, to, tre, fire, fem, seks, sju, åtte, nio, ti. Skilj räkneordet ett från den obestämda artikeln et (som i et hus).",
                "Sätt tiotal före ental: tjugo to (tjugotvå). Undvik dansk omvänd ordning (toogtyve).",
                "Skriv ordningstal som siffror med punkt: 1., 2., 21. Skriv ut ordningstal med listade v2-ord som første, andre, tredje.",
                "Skriv datum som ÅÅÅÅ-MM-DD eller DD.MM.ÅÅÅÅ (undvik snedstreck). Använd 24-timmarsklocka med tidszon vid behov.",
                "Använd decimalkomma, mellanslag som tusentalsavgränsare och ISO-valutakod (NOK, SEK, DKK, EUR).",
            ],
            "examples": [
                {"translation": "Jag har två böcker och tre hus.", "note": "Räkneord står före substantiv i plural (bøker, hus)."},
                {"translation": "tjugotvå (22)", "note": "Tiotal före ental (tjugo + to)."},
                {"translation": "21:a", "note": "Nordiskt skriftformat för ordningstal."},
                {"translation": "12 345,67 norska kronor", "note": "Mellanslag för tusental, decimalkomma, ISO-valutakod."},
                {"translation": "26 december 2026", "note": "ISO 8601-datumformat."},
            ],
            "quiz": {
                "question": "Hur skrivs tjugotvå (22) i Skandisk v2?",
                "options": ["to tjugo", "tjugo to", "nio tjugo"],
                "explanation": "Tiotal står alltid före ental: tjugo to (av tjugo + to).",
            },
        },
        "da": {
            "title": "Tal, datoer og penge",
            "summary": "Sammensatte tal sætter tiere foran enere, og datoer, klokkeslæt og beløb følger tydelige nordiske formater.",
            "rules": [
                "Nul til ti: nul, en/ett, to, tre, fire, fem, seks, sju, åtte, nio, ti. Adskil talordet ett fra den ubestemte artikel et (som i et hus).",
                "Sæt tiere foran enere: tjugo to (toogtyve, 22). Undgå dansk omvendt rækkefølge (toogtyve).",
                "Skriv ordenstal som cifre med punktum: 1., 2., 21. Skriv ordenstal med bogstaver ved hjælp af opførte v2-ord som første, andre, tredje.",
                "Skriv datoer som ÅÅÅÅ-MM-DD eller DD.MM.ÅÅÅÅ (undgå skråstreger). Brug 24-timers ur med tidszone ved behov.",
                "Brug decimalkomma, mellemrum ved tusinder og ISO-valutakode (NOK, SEK, DKK, EUR).",
            ],
            "examples": [
                {"translation": "Jeg har to bøger og tre huse.", "note": "Talord står foran navneord i flertal (bøker, hus)."},
                {"translation": "toogtyve (22)", "note": "Tiere foran enere (tjugo + to)."},
                {"translation": "21.", "note": "Nordisk skriftformat for ordenstal."},
                {"translation": "12 345,67 norske kroner", "note": "Mellemrum ved tusinder, decimalkomma, ISO-valutakode."},
                {"translation": "26. december 2026", "note": "ISO 8601-datoformat."},
            ],
            "quiz": {
                "question": "Hvordan skrives toogtyve (22) i Skandisk v2?",
                "options": ["to tjugo", "tjugo to", "nio tjugo"],
                "explanation": "Tiere kommer altid foran enere: tjugo to (af tjugo + to).",
            },
        },
        "nb": {
            "title": "Tall, datoer og penger",
            "summary": "Sammensatte tall setter tiere foran enere, og datoer, klokkeslett og beløp følger tydelige nordiske formater.",
            "rules": [
                "Null til ti: nul, en/ett, to, tre, fire, fem, seks, sju, åtte, nio, ti. Skill tallordet ett fra den ubestemte artikkelen et (som i et hus).",
                "Sett tiere foran enere: tjugo to (tjueto, 22). Unngå dansk omvendt rekkefølge (toogtyve).",
                "Skriv ordenstall som sifre med punktum: 1., 2., 21. Bruk oppførte v2-ord som første, andre, tredje med bokstaver.",
                "Skriv datoer som ÅÅÅÅ-MM-DD eller DD.MM.ÅÅÅÅ (unngå skråstreker). Bruk 24-timers klokke med tidssone ved behov.",
                "Bruk desimalkomma, mellomrom mellom tusener og ISO-valutakode (NOK, SEK, DKK, EUR).",
            ],
            "examples": [
                {"translation": "Jeg har to bøker og tre hus.", "note": "Tallord står foran substantiv i flertall (bøker, hus)."},
                {"translation": "tjueto (22)", "note": "Tiere foran enere (tjugo + to)."},
                {"translation": "21.", "note": "Standard nordisk format for ordenstall."},
                {"translation": "12 345,67 norske kroner", "note": "Mellomrom for tusener, desimalkomma, ISO-valutakode."},
                {"translation": "26. desember 2026", "note": "ISO 8601-datoformat."},
            ],
            "quiz": {
                "question": "Hvordan skrives tjueto (22) i Skandisk v2?",
                "options": ["to tjugo", "tjugo to", "nio tjugo"],
                "explanation": "Tiere kommer alltid foran enere: tjugo to (av tjugo + to).",
            },
        },
    },
    "study-next": {
        "project": {
            "title": "Slik lærer du videre",
            "summary": "Sett sammen v2-ordboken, Piper-lyden, Anki-kortene og oversetteren i en enkel daglig rutine.",
            "rules": [
                "Åpne v2-ordboken (3 201 begreper som dekker 3 226 kilde-ID-er) og velg ditt eget språk (engelsk, dansk, svensk eller norsk) for at markere falske venner som gjelder dig.",
                "Bytt fritt mellom å æ ø og å ä ö — begge stavemåter er likestilt i ordboken, oversetteren og Anki-kortene.",
                "Last ned Skandisk v2 Anki-kortene (.apkg) med innebygd Piper TTS-lyd for at øve ord i frekvensrekkefølge (bånd 1 først).",
                "Husk at v2-betydninger, bøyninger og syntetisk Piper-lyd er automatiske utkast og ennå ikke er validert av morsmålstalere.",
            ],
            "examples": [
                {"translation": "Jeg bor i et lite hus.", "note": "Kombinerer bo → bor, intetkjønn hus og uregelrett adjektiv lite."},
                {"translation": "Hvad drikker du? — Jeg drikker melk.", "note": "Spørreord + presens + utellelig substantiv."},
                {"translation": "Jeg behøver vann. / Jeg trenger vann.", "note": "Begge godkjente v2-former fungerer rett foran et substantiv."},
                {"translation": "Jeg fikk en bok i dag. → I dag fikk jeg en bok.", "note": "Legg merke til at fikk står på andre plass når i dag flyttes først."},
            ],
            "quiz": {
                "question": "Hvad bør du sjekke i v2-ordboken når et ord ser kjent ut fra ditt eget språk?",
                "options": [
                    "Betydning, bøyninger, IPA og advarsler om falske venner for ditt språk",
                    "Bare stavingen",
                    "Bare rangnummeret",
                ],
                "explanation": "Kjente ord kan være falske venner mellom engelsk, svensk, dansk og norsk — v2 merker 604 oppslag med talerspesifikke konfliktmerknader.",
            },
        },
        "sv": {
            "title": "Så lär du dig vidare",
            "summary": "Kombinera v2-ordboken, Piper-ljudet, Anki-kortleken och översättaren i en enkel daglig studierutin.",
            "rules": [
                "Öppna v2-ordboken (3 201 begrepp som täcker 3 226 käll-ID) och välj ditt modersmål (engelska, danska, svenska eller norska) för att markera falska vänner som berör dig.",
                "Växla fritt mellan å æ ø och å ä ö — båda stavningarna är likställda i ordboken, översättaren och Anki-kortleken.",
                "Ladda ner Skandisk v2 Anki-kortleken (.apkg) med inbäddat Piper TTS-ljud för att öva ord i frekvensordning (band 1 först).",
                "Kom ihåg att v2-betydelser, böjningar och syntetiskt Piper-ljud är automatiska utkast och ännu inte har granskats av modersmålstalare.",
            ],
            "examples": [
                {"translation": "Jag bor i ett litet hus.", "note": "Kombinerar bo → bor, neutrum hus och oregelbundet adjektiv lite."},
                {"translation": "Vad dricker du? — Jag dricker mjölk.", "note": "Frågeord + presens + ämnesord."},
                {"translation": "Jag behöver vatten.", "note": "Båda godkända v2-formerna fungerar direkt före ett substantiv."},
                {"translation": "Jag fick en bok i dag. → I dag fick jag en bok.", "note": "Lägg märke till att fikk står kvar på andra plats när i dag flyttas fram."},
            ],
            "quiz": {
                "question": "Vad bör du kontrollera i v2-ordboken när ett ord ser bekant ut från ditt eget språk?",
                "options": [
                    "Betydelse, böjningar, IPA och varningar för falska vänner för ditt språk",
                    "Bara stavningen",
                    "Bara rangnumret",
                ],
                "explanation": "Bekanta ord kan vara falska vänner mellan engelska, svenska, danska och norska — v2 flaggar 604 poster med talarspecifika konfliktnoter.",
            },
        },
        "da": {
            "title": "Sådan lærer du videre",
            "summary": "Saml v2-ordbogen, Piper-lyden, Anki-sættet og oversætteren i en enkel daglig studierutine.",
            "rules": [
                "Åbn v2-ordbogen (3.201 begreber som dækker 3.226 kilde-ID'er) og vælg dit modersmål (engelsk, dansk, svensk eller norsk) for at fremhæve falske venner for netop dig.",
                "Skift frit mellem å æ ø og å ä ö — begge stavemåder er ligestillede i ordbogen, oversætteren og Anki-sættet.",
                "Download Skandisk v2 Anki-sættet (.apkg) med indlejret Piper TTS-lyd for at øve ord i frekvensorden (bånd 1 først).",
                "Husk at v2-betydninger, bøjninger og syntetisk Piper-lyd er automatiske udkast og endnu ikke er valideret af modersmålstalere.",
            ],
            "examples": [
                {"translation": "Jeg bor i et lille hus.", "note": "Kombinerer bo → bor, intetkøn hus og uregelmæssigt tillægsord lite."},
                {"translation": "Hvad drikker du? — Jeg drikker mælk.", "note": "Hv-spørgsmål + nutid + stofnavn."},
                {"translation": "Jeg behøver vand.", "note": "Begge godkendte v2-former fungerer direkte foran et navneord."},
                {"translation": "Jeg fik en bog i dag. → I dag fik jeg en bog.", "note": "Bemærk hvordan fikk bliver på andenpladsen når i dag flyttes forrest."},
            ],
            "quiz": {
                "question": "Hvad bør du tjekke i v2-ordbogen når et ord ser bekendt ud fra dit eget sprog?",
                "options": [
                    "Betydning, bøjninger, IPA og advarsler om falske venner for dit sprog",
                    "Kun stavningen",
                    "Kun rangnummeret",
                ],
                "explanation": "Bekendte ord kan være falske venner mellem engelsk, svensk, dansk og norsk — v2 markerer 604 opslag med talerspecifikke konfliktnoter.",
            },
        },
        "nb": {
            "title": "Slik lærer du videre",
            "summary": "Sett sammen v2-ordboken, Piper-lyden, Anki-kortstokken og oversetteren i en enkel daglig rutine.",
            "rules": [
                "Åpne v2-ordboken (3 201 begreper som dekker 3 226 kilde-ID-er) og velg morsmålet ditt (engelsk, dansk, svensk eller norsk) for å fremheve falske venner som gjelder deg.",
                "Bytt fritt mellom å æ ø og å ä ö — begge skrivemåter er likestilt i ordboken, oversetteren og Anki-kortstokken.",
                "Last ned Skandisk v2 Anki-kortstokken (.apkg) med innebygd Piper TTS-lyd for å øve ord i frekvensrekkefølge (bånd 1 først).",
                "Husk at v2-betydninger, bøyninger og syntetisk Piper-lyd er automatiske utkast og ennå ikke er validert av morsmålstalere.",
            ],
            "examples": [
                {"translation": "Jeg bor i et lite hus.", "note": "Kombinerer bo → bor, intetkjønn hus og uregelrett adjektiv lite."},
                {"translation": "Hva drikker du? — Jeg drikker melk.", "note": "Spørreord + presens + masseord."},
                {"translation": "Jeg trenger vann.", "note": "Begge godkjente v2-former fungerer rett foran et substantiv."},
                {"translation": "Jeg fikk en bok i dag. → I dag fikk jeg en bok.", "note": "Legg merke til at fikk blir på andre plass når i dag flyttes først."},
            ],
            "quiz": {
                "question": "Hva bør du sjekke i v2-ordboken når et ord ser kjent ut fra ditt eget språk?",
                "options": [
                    "Betydning, bøyninger, IPA og advarsler om falske venner for ditt språk",
                    "Bare stavingen",
                    "Bare rangnummeret",
                ],
                "explanation": "Kjente ord kan være falske venner mellom engelsk, svensk, dansk og norsk — v2 merker 604 oppslag med talerspesifikke konfliktmerknader.",
            },
        },
    },
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_bundles() -> dict[str, bytes]:
    raw = SOURCE.read_bytes()
    source_sha = sha256_bytes(raw)
    source = json.loads(raw.decode("utf-8"))
    source_lessons = source["lessons"]
    source_ids = [l["id"] for l in source_lessons]
    if set(source_ids) != set(LESSONS):
        raise ValueError(f"Lesson ID mismatch: {set(source_ids) ^ set(LESSONS)}")

    bundles = {}
    for loc in LOCALES:
        localized_lessons = {}
        for lesson in source_lessons:
            lid = lesson["id"]
            tr = LESSONS[lid][loc]
            if len(tr["rules"]) != len(lesson["rules"]):
                raise ValueError(f"{loc}/{lid}: rule count mismatch")
            if len(tr["examples"]) != len(lesson["examples"]):
                raise ValueError(f"{loc}/{lid}: example count mismatch")
            if len(tr["quiz"]["options"]) != len(lesson["quiz"]["options"]):
                raise ValueError(f"{loc}/{lid}: quiz option count mismatch")

            examples_out = []
            for orig_ex, tr_ex in zip(lesson["examples"], tr["examples"], strict=True):
                ev_label = orig_ex.get("evidence_label")
                localized_ev = None
                if ev_label:
                    if ev_label not in EVIDENCE_LABELS:
                        raise ValueError(f"Missing evidence_label translation: {ev_label}")
                    localized_ev = EVIDENCE_LABELS[ev_label][loc]
                examples_out.append({
                    "translation": tr_ex["translation"],
                    "note": tr_ex["note"],
                    "evidence_label": localized_ev,
                })

            localized_lessons[lid] = {
                "title": tr["title"],
                "summary": tr["summary"],
                "rules": tr["rules"],
                "examples": examples_out,
                "quiz": tr["quiz"],
            }

        payload = {
            "schema": "skandisk_v2_lesson_locale_v1",
            "edition": source["edition"],
            "locale": loc,
            "source_sha256": source_sha,
            "lessons": localized_lessons,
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
