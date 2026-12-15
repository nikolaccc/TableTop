"""
Operation Code Red — sadržaj vežbe (scenario, faze, pitanja, ključ).

Sve što se menja u sadržaju menja se OVDE, ne u codered.py.
Format koraka:
  kind = "lobby"     — čekanje, timovi se prijavljuju
  kind = "phase"     — 2 pitanja sa ponuđenim odgovorima (po 5 poena) + otvoreno pitanje (0–10)
  kind = "statement" — saopštenje za javnost (0–15)
  kind = "bonus"     — kratak otvoreni odgovor (0 ili 5)
  kind = "end"       — kraj vežbe
"""

MAX_TEAMS = 10          # gornja granica broja timova
TEAM_NAME_MIN, TEAM_NAME_MAX = 2, 24

INTRO = {
    "title": "Bolnica pod napadom – 24 sata za odluku",
    "clock": "22.12.2026. • 08:00",
    "text": (
        "U velikoj državnoj bolnici zaposleni gube pristup elektronskim kartonima, "
        "laboratorijskim nalazima i zakazivanju pregleda. Dnevno se leči oko 1.500 pacijenata, "
        "a sistem sadrži podatke o više od 80.000 građana. Bolnica je operator IKT sistema "
        "od posebnog značaja. Na ekranima piše: YOUR FILES ARE ENCRYPTED – imate 24 sata "
        "da platite 100.000 evra, inače objavljujemo zdravstvene kartone."
    ),
}

STEPS = [
    {
        "id": "lobby", "kind": "lobby",
        "label": "Prijava timova",
        "title": INTRO["title"], "clock": INTRO["clock"], "inject": INTRO["text"],
    },
    {
        "id": "f1", "kind": "phase", "label": "Faza 1",
        "title": "Da sačekamo ili da prijavimo?", "clock": "08:30",
        "inject": (
            "IT služba je potvrdila sajber napad. Direktor bolnice poručuje: "
            "„Nemojte nikome još prijavljivati. Dajmo IT službi 48 sati. "
            "Ako saznaju mediji, imaćemo veliki skandal.“"
        ),
        "mc": [
            {
                "q": "Kada nastaje obaveza prijavljivanja incidenta?",
                "opts": {
                    "A": "Nakon što policija utvrdi da postoji krivično delo.",
                    "B": "Nakon što se utvrdi identitet napadača.",
                    "C": "Bez odlaganja, najkasnije 24 sata od saznanja za incident koji ispunjava zakonske kriterijume.",
                    "D": "Nakon završetka interne analize.",
                },
                "correct": "C",
            },
            {
                "q": "Da li prijava incidenta po Zakonu o informacionoj bezbednosti zamenjuje prijavu krivičnog dela?",
                "opts": {
                    "A": "Da.",
                    "B": "Ne, to su različiti postupci i obaveze.",
                    "C": "Da, ukoliko CERT sarađuje sa policijom.",
                    "D": "Zavisi isključivo od odluke direktora bolnice.",
                },
                "correct": "B",
            },
        ],
        "open": "Navedite tri konkretne aktivnosti koje biste preduzeli odmah i pravni osnov svake od njih.",
        "open_max": 10,
        "lesson": "Informaciono-bezbednosni incident i krivično delo nisu sinonimi – postupci teku paralelno.",
    },
    {
        "id": "f2", "kind": "phase", "label": "Faza 2",
        "title": "Čiji su zapravo podaci?", "clock": "10:15",
        "inject": (
            "Napadači su objavili 50 zdravstvenih kartona (JMBG, adrese, dijagnoze). "
            "Pacijentkinja Ana M. (fiktivno lice): „Neko je objavio moj karton. Ljudi mi šalju uvredljive "
            "poruke i prete da će ga poslati mom poslodavcu.“ Direktor ne želi da obaveštava ostale pacijente."
        ),
        "mc": [
            {
                "q": "Da li postoji obaveza obaveštavanja Poverenika?",
                "opts": {
                    "A": "Da, bez nepotrebnog odlaganja i, ako je moguće, u roku od 72 časa od saznanja za povredu.",
                    "B": "Ne, jer bolnica nije izvršilac napada.",
                    "C": "Tek nakon pravnosnažne sudske presude.",
                    "D": "Samo ako se pacijenti prethodno žale Povereniku.",
                },
                "correct": "A",
            },
            {
                "q": "Da li postoji obaveza obaveštavanja pacijenata kada povreda proizvodi visok rizik po njihova prava?",
                "opts": {
                    "A": "Ne, dovoljno je obavestiti policiju.",
                    "B": "Da, bez nepotrebnog odlaganja, osim u zakonom predviđenim slučajevima.",
                    "C": "Tek nakon završetka istrage.",
                    "D": "O tome odlučuje direktor isključivo prema interesima bolnice.",
                },
                "correct": "B",
            },
        ],
        "open": "Navedite najmanje dva ugrožena prava pacijentkinje i dve konkretne mere kojima bolnica može da joj pomogne.",
        "open_max": 10,
        "lesson": "To što je bolnica žrtva napada ne oslobađa je odgovornosti za zaštitu podataka pacijenata.",
    },
    {
        "id": "f3", "kind": "phase", "label": "Faza 3",
        "title": "Svi znamo ko je kriv. Ili ipak ne?", "clock": "12:00",
        "inject": (
            "Pre napada korišćen je nalog zaposlenog Marka P., koji tvrdi da nema veze sa napadom. "
            "Direktor traži da policija odmah pregleda Markov privatni telefon, novinari traže njegovo ime, "
            "a IT služba hoće da obriše kompromitovane računare i vrati ih u rad."
        ),
        "mc": [
            {
                "q": "Da li je korišćenje Markovog naloga dovoljan dokaz da je on izvršio krivično delo?",
                "opts": {
                    "A": "Da, nalog je registrovan na njegovo ime.",
                    "B": "Da, ukoliko direktor potvrdi njegov identitet.",
                    "C": "Ne, treba utvrditi ko je zaista koristio nalog i prikupiti druge dokaze.",
                    "D": "Da, ukoliko zaposleni odbije da preda telefon.",
                },
                "correct": "C",
            },
            {
                "q": "Ko izdaje naredbu za pretresanje uređaja za automatsku obradu podataka u krivičnom postupku?",
                "opts": {
                    "A": "Direktor bolnice.",
                    "B": "Nacionalni CERT.",
                    "C": "Policija samostalno.",
                    "D": "Sud.",
                },
                "correct": "D",
            },
        ],
        "open": "Kako omogućiti nastavak rada bolnice, a sprečiti uništavanje dokaza i povredu prava zaposlenog?",
        "open_max": 10,
        "lesson": "Nalog ≠ identitet. Oduzimanje ≠ pretresanje. Dokaz ≠ zakonit dokaz.",
        "twist": "Novo saznanje: Markov nalog je bio kompromitovan. Za sada nema dokaza da je Marko učestvovao u napadu.",
    },
    {
        "id": "f4", "kind": "phase", "label": "Faza 4",
        "title": "Cena pogrešne odluke", "clock": "18:00",
        "inject": (
            "Ultimatum: 100.000 € ili objava preostalih kartona. Oporavak traje najmanje pet dana, "
            "deo pacijenata se preusmerava. Direktor želi da plati, osnivač upozorava na javna sredstva, "
            "policija kaže da nema garancije. Mediji traže izjavu za 30 minuta."
        ),
        "mc": [
            {
                "q": "Koji se krivičnopravni problem nameće zbog zahteva za novcem uz pretnju objavljivanjem podataka?",
                "opts": {
                    "A": "Neovlašćeno fotografisanje.",
                    "B": "Iznuda, odnosno mogući pokušaj iznude.",
                    "C": "Isključivo krađa.",
                    "D": "Nema krivičnog dela jer novac još nije uplaćen.",
                },
                "correct": "B",
            },
            {
                "q": "Da li bi plaćanjem i vraćanjem pristupa sistemu prestale sve obaveze bolnice?",
                "opts": {
                    "A": "Da, jer je problem tehnički rešen.",
                    "B": "Da, ako napadači obećaju brisanje podataka.",
                    "C": "Ne, obaveze prema incidentu, podacima i nadležnim organima ne prestaju automatski.",
                    "D": "Da, ako direktor proglasi kraj incidenta.",
                },
                "correct": "C",
            },
        ],
        "open": "Direktor traži vašu preporuku o otkupnini. Donesite odluku i navedite najmanje tri pravna ili praktična razloga.",
        "open_max": 10,
        "lesson": "Pravno dozvoljena odluka nije nužno dobra, a najbrže rešenje nije nužno zakonito.",
    },
    {
        "id": "saopstenje", "kind": "statement", "label": "Saopštenje",
        "title": "Objasnite svoje odluke javnosti", "clock": "23:00",
        "inject": (
            "VANREDNE VESTI: Hiljade građana strahuje za svoje zdravstvene podatke. "
            "Ko je odgovoran? Da li su pacijenti bezbedni? Da li su nadležni organi reagovali?"
        ),
        "open": (
            "Napišite saopštenje za javnost (najviše 100 reči) koje ne prikriva incident, ne otkriva nove podatke "
            "o pacijentima, ne ugrožava istragu i ne krši pretpostavku nevinosti. U poslednjoj rečenici navedite "
            "koju odluku tokom dana smatrate najvažnijom."
        ),
        "open_max": 15,
        "max_words": 120,
    },
    {
        "id": "bonus", "kind": "bonus", "label": "Bonus",
        "title": "Isti napad, jedanaest dana kasnije", "clock": "02.01.2027.",
        "inject": "Na dan radionice (22.12.2026) poslove Nacionalnog CERT-a obavlja RATEL.",
        "open": "Da se isti incident dogodio 2. januara 2027, koja bi se institucionalna nadležnost promenila i na osnovu koje odredbe?",
        "open_max": 5,
        "lesson": "Od 1. januara 2027. radi Kancelarija za informacionu bezbednost (ZIB, prelazne odredbe).",
    },
    {
        "id": "end", "kind": "end", "label": "Kraj",
        "title": "Tehnologija može da zaustavi sajber napad. Ali pravo određuje ko, kako i dokle sme da ide.",
        "clock": "", "inject": "",
    },
]

STEP_IDS = [s["id"] for s in STEPS]
SCORED_STEPS = [s for s in STEPS if s["kind"] in ("phase", "statement", "bonus")]
MC_POINTS = 5
OPEN_SCALE = {10: [0, 2, 5, 8, 10], 15: [0, 5, 10, 15], 5: [0, 5]}
MAX_TOTAL = sum((len(s.get("mc", [])) * MC_POINTS) + s.get("open_max", 0) for s in SCORED_STEPS)  # 100
