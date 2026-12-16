# Rádio Helax na Dashboardu a infoLCD

[Radia.cz](https://radia.cz/radia/fajn-helax) stanici uvádí jako **Rádio Helax**. Předvolba `helax` používá obě adresy z [oficiálního seznamu HQ](https://radia.cz/api/v1/radio/fajn-helax/streams.hq.json). Hlavní stream nabízí také název skladby. Pro druhou adresu slouží přímý stream Radia.cz.

![Simulace stránky Rádio na infoLCD se třemi předvolbami](infolcd/helax-preview.png)

*Náhled z vykreslovacího kódu infoLCD s ukázkovými daty. Na fyzickém displeji je potřeba nasazení ověřit.*

## Přidání na HUB2

[Samostatný skript add-helax.py](add-helax.py) stačí uložit na HUB2. Skript potřebuje Python 3 a přístup ke dvěma místním konfiguracím. Na HUB2 v adresáři se skriptem nejdřív zkontrolujte navrhované pořadí stanic.

```bash
sudo python3 -I add-helax.py
```

Pokud je seznam správně a přehrávač infoLCD je zastavený, použijte

```bash
sudo python3 -I add-helax.py --apply
```

Po úspěšném zápisu znovu načtěte webový Dashboard. Na infoLCD otevřete **Rádio → Přepnout stanici → Rádio Helax**. Klepnutí na stanici spustí hudbu.

## Co skript zkontroluje

| Klient | Soubor na HUB2 | Čtecí kontrola |
| --- | --- | --- |
| Dashboard | `/etc/hanzhub/radio/stations.json` | `/api/radio/stations` na portu 4001 |
| infoLCD | `/var/lib/hanzhub/infolcd-radio/state.json` | `/api/radio/status` na portu 4020 |

Skript porovná seznamy s místními API. Helax připojí na konec a zachová pořadí, hlasitost i ostatní nastavení. Pokud jsou všechny čtyři viditelné pozice na panelu plné, skončí před zápisem. Stejně postupuje u odlišné předvolby Helax, nesouladu s API nebo neznámého formátu. Opakované použití nevytvoří kopii stanice.

Pro načtení upraveného stavu krátce zastaví a znovu spustí pouze `hanzhub-infolcd-radio.service`. Při aktivním přehrávání na panelu úpravu jeho seznamu odmítne. Displej, Dashboard i FM/SDR zůstávají spuštěné. Skript neodesílá povel k přehrávání.

Před nahrazením souboru uloží jeho kopii do nového adresáře `/var/backups/radio-helax-…` a vypíše cestu. Když API nepotvrdí nové seznamy, pokusí se změny vrátit. Pokud se mezitím soubory změnily, zkontrolujte je proti záloze. Při ručním návratu zachovejte vlastníka i oprávnění cílových souborů a stav přehrávače upravujte jen při zastavené službě rádia.

## Ověření mimo HUB

- `python3 -B test_add_helax.py` testuje práci s dočasnými kopiemi, bez skutečných zásahů do služeb.
- [InfoLcd f030bea](https://github.com/H0nz4k/InfoLcd/commit/f030bea7d29be3c796b2bf647faae8a60de8f9b6) zobrazil třetí volbu při 1024 × 600 i 800 × 480. Simulovaný dotyk vyvolal `play` pro ID `helax`.
- Oba zdroje poskytly dekódovatelný zvuk AAC. V Chromium se načetly všechny tři názvy a testovací přehrávač přehrál vzorek z hlavního streamu.
