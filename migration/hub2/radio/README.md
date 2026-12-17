# Obaly skladeb pro Dashboard a infoLCD

Přehrávač přidává k původním odpovědím `/api/radio/status` a `/api/radio/title`
pole `artist`, `song`, `cover`, `logo` a volitelný `artwork_link`.
Obrázky jsou malé čtvercové JPEG v Base64. Načítá je jen proces rádia.
Prohlížeč a displej nepotřebují přístup k cizím serverům s obrázky.
Volba stanice, hlasitost a FM/SDR zůstávají v původních službách.

| Stanice | Obrázek |
| --- | --- |
| Radio 1 | Katalog iTunes (CZ) podle interpreta a názvu ze streamu. Odkaz na Apple Music se zobrazí jen u shody. |
| ZUN | [Právě hraje](https://zunradio.cz/onair/track_for_web.json) a obrázek ze složky onair na zunradio.cz |
| Rádio Helax | [Právě hraje na Radia.cz](https://radia.cz/api/v1/radio/fajn-helax/songs/now.json) a obal z katalogu Radia.cz |

Rozdíly ve velikosti písmen, diakritice a zkratkách ft./feat. jsou přípustné.
Název remixu musí souhlasit. Při chybě nebo chybějícím názvu zůstane logo,
případně text. Síťová úloha běží v samostatném vlákně. Odpovědi se uchovávají
v paměti s omezením na 32 položek. Obrázek je vázán na stanici a konkrétní
skladbu. U dalších ID se zachová původní textový režim.
Na serverech stanic se používají jejich veřejné zdroje, do iTunes se odesílá
pouze vyhledávací dotaz na jméno interpreta a název skladby Radia 1.

## Aktualizace již fungujícího HUB2

Výchozí stav je adaptér z revize `270f0ff`. Nasazení vyžaduje Python 3
s Pillow, JPEG a WebP v prostředí služby rádia. Do stejného adresáře jako
`icy_metadata.py` patří `radio-alsa.py` a `radio_artwork.py`. Vedle webového
adaptéru se mění jen `dashboard-radio.js` a `dashboard-radio.css`.
Obě původní záplaty v této složce se znovu neaplikují. Ve větvi
[InfoLcd – aktualizace rádia](https://github.com/H0nz4k/InfoLcd/tree/feat/radio-artwork/tools/radio_update)
je společný balíček pro obě rozhraní včetně kontroly verzí, zálohy a Helaxu.

Testy bez fyzického zařízení v adresáři tohoto souboru

```bash
python3 -B check_metadata.py
python3 -B test_radio_artwork.py
python3 -B check_dashboard.py
```

Poslední test vyžaduje Playwright a Chromium. Testovací zvukové výstupy
a síťové odpovědi jsou simulované. Níže je původní záznam o provozu před
doplněním obalů. Nasazení obalů na konkrétní zařízení vyžaduje nové ověření.

---

# Rádio na HUB2

Rádio v Dashboardu přehrává internetové stanice v prohlížeči. InfoLCD
používá samostatný výstup přes ALSA. Oba klienti čtou ICY název ze
stejného nakonfigurovaného streamu, který přehrávají. Bez čerstvého údaje
dostanou prázdný název. Výpadek metadat nemění přehrávání.

Dashboard zpřístupňuje pouze registr FM/SDR předvoleb. Backend HanzRadio
zůstává na loopbacku. Mutace vyžadují místní spojení a původ Dashboardu.
Rozhraní nepřepojuje tuner ani skenování.

Záplaty aplikuj s `git apply --unidiff-zero` na kopie ověřených souborů
běžícího HUB2 adaptéru. Vedle adaptéru nainstaluj `dashboard-radio.js`
a `dashboard-radio.css`. Vedle skriptu `radio-alsa.py` instaluj
`icy_metadata.py`. Před restartem zaznamenej stav stanice a ztlumení.
Po restartu obnov stejnou stanici a ztlumení. Soubory nastavení a databázi
předvoleb zachovej.

Návrat obnoví původní adaptér Dashboardu a ALSA skript ze zálohy.
Stavové soubory a databáze při návratu zůstávají na místě.

## Ověření nasazení

Nasazená revize adaptéru je `a30143d783bea69628a475811ba01f88b3425671`.
Na HUB2 bylo ověřeno skutečné přehrávání internetových stanic, nové ICY
metadata na téže hrající stanici, vyčištění názvu po zastavení a
přehrávání přes ALSA. V Chromium při 1440 a 390 px prošlo uložení a
opětovné načtení testovacích FM předvoleb. Mobilní rozložení ověřilo
také úpravu uložené frekvence. Testovací předvolby byly odebrány a původní
záznamy zůstaly beze změny. Zápis z cizího původu vrátil HTTP 403.
Tuner a fyzický příjem FM/SDR nebyly při těchto kontrolách přelaďovány.
