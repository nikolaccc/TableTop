# Operation Black Grid — FastAPI Edition

Tabletop platforma za simulaciju sajber kriza.

## Lokalni start

```bash
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
# Otvori: http://localhost:8000
```

## Azure App Service deploy

1. Kreiraj **Linux Web App** (Python 3.11)
2. Postavi **Application Settings**:
   ```
   PARTICIPANT_CODE_HASH = sha256("vaš-kod-vežbe")
   MOD_PWD_HASH          = sha256("vaša-mod-lozinka")
   BLACKGRID_DB          = /home/data/blackgrid.db
   SCM_DO_BUILD_DURING_DEPLOYMENT = true
   ```
3. **Startup Command**: `bash startup.sh`
4. Deploy ZIP-om ili GitHub Actions

## Generisanje hashova

```python
import hashlib
print(hashlib.sha256("moj-kod".encode()).hexdigest())
```

## Struktura

```
blackgrid/
  main.py           ← FastAPI backend + sva logika
  requirements.txt
  startup.sh        ← Azure startup
  templates/
    base.html       ← Design system + layout
    index.html      ← Login stranica
    play.html       ← Učesnik panel
    mod.html        ← Moderator control panel
  static/           ← (opcionalno — slike, dodatni CSS)
```

## Timovi i faze

- **6 timova**: Izvršni bord, Pravni tim, IT/CERT, PR tim, Policija/Tužilaštvo, Diplomatija
- **3 faze**: Blackout/ransomware, CEO fraud/deepfake, Eksfiltracija podataka
- Svaki tim dobija 1 zajedničko + 3 tima-specifična pitanja po fazi

## Flow vežbe

1. Moderator se prijavi → `/mod` (autentikacija preko HttpOnly cookie-ja; token se više ne pojavljuje u URL-u)
2. Učesnici se prijave sa kodom vežbe → `/play` (cookie). Legacy linkovi `?token=BG-XXXXXXXX` i dalje rade — token se odmah uklanja iz adresne trake.

> **Napomene o bezbednosti i radu (v2):**
> - Aplikacija **mora** raditi sa tačno **1 workerom** (`startup.sh`) — sav state je u memoriji procesa; više workera dovodi do gubitka odgovora.
> - Observer link koristi **odvojeni observer ključ** (ne moderatorski token) — bezbedno za deljenje publici/projektoru.
> - Rate limit za login čita `X-Forwarded-For` (realan IP klijenta iza Azure front-enda).
> - PDF izveštaj koristi bundlovan DejaVu font (`static/fonts/`) — podržava srpsku latinicu i ćirilicu.
> - Izmene scenarija kroz moderatorski editor se čuvaju u SQLite i preživljavaju restart.

## Funkcionalnosti (v3)

- **Tajmer faze** — moderator na Dashboard-u postavlja soft limit u minutima (0 = isključen); važi odmah za sve timove, ne blokira predaju.
- **Inject „Odgovori"** — dugme na svakoj moderatorskoj poruci popunjava ID i fokusira polje za odgovor.
- **Debrief ekran** — po završetku poslednje faze učesnici vide skor po fazama, ukupnu tačnost i konačan plasman svih timova.
- **Biblioteka scenarija** — tab Scenario: čuvanje aktivnog scenarija pod nazivom, aktiviranje (sa ili bez reseta) i brisanje; čuva se u SQLite (`scenarios` tabela).

## v4

- **Persistentna baza** — bez `BLACKGRID_DB` env varijable, aplikacija sama kreira `/home/data/blackgrid.db` (jedina lokacija koja preživljava Azure restart/redeploy); glasno upozorenje ako završi u `/tmp`.
- **Analitika po pitanju** — tab Debriefing: % tačnih individualnih odgovora po svakom pitanju, najčešća pogrešna opcija, učinak konsenzusa; pitanja ispod 50% istaknuta crveno. Ista analiza je sekcija 4 PDF izveštaja.
- **Live push (SSE)** — `/api/events_stream`: injecti, breaking vesti, otključavanja, predaje i promene tajmera stižu klijentima za ~1s umesto čekanja na polling; filtrirano po timu, moderatorski događaji samo mod panelu. Polling ostaje kao fallback, EventSource se sam rekonektuje.
3. Moderator pokreće injecte i prati timove u realnom vremenu
4. Po završetku konsenzusa → moderator klikne "Otključaj" za sledeću fazu

---

## Operation Code Red — modul `/codered`

Pravna krizna simulacija za studente prava (bolnica pod ransomware napadom, 4 faze + saopštenje + bonus).
Potpuno odvojen od Black Grid logike: svoje rute, stanje, baza (`codered.db` pored `blackgrid.db`) i kolačići.
**Nema novih Azure podešavanja** — koristi postojeću moderatorsku lozinku (`MOD_PWD_HASH` / `MOD_PASSWORD`).

| Adresa | Ko | Šta |
|---|---|---|
| `/codered` | kapiten tima (telefon) | prijava kodom vežbe, sopstveni naziv tima i ime kapitena, predaja odgovora |
| `/codered/mod` | moderator | nova vežba, tok koraka, zaključavanje, ključ, ocene, CSV izvoz |
| `/codered/board` | projektor | QR kod, kod vežbe, status timova, rang-lista |

Fajlovi: `codered.py` (logika), `codered_data.py` (sadržaj — pitanja i ključ menjaju se ovde),
`templates/codered/*.html`, `static/codered/` (stil i QR kod).

Tok: moderator klikne **Nova vežba** (najviše 2–10 timova; timovi sami biraju naziv) → kod `CR-xxxx` se vidi na `/codered/board` →
kapiteni se prijave → moderator ide kroz korake (**Otvori / Zaključaj / Prikaži ključ / Sledeći korak**)
i ocenjuje otvorene odgovore (0/2/5/8/10, saopštenje 0–15, bonus 0/5). Maksimum 100 poena.
Ako kapiten promeni telefon, moderator klikne **Oslobodi** i kapiten se ponovo prijavi istim nazivom tima (odgovori ostaju).
**Ukloni** briše tim sa svim odgovorima (npr. pogrešno upisan naziv).
