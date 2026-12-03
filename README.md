# SVOA sophämtning – Home Assistant-integration

[![Validate](https://github.com/vemsom/ha-svoa/actions/workflows/validate.yml/badge.svg)](https://github.com/vemsom/ha-svoa/actions/workflows/validate.yml)

Hämtar nästa sophämtningsdatum från **Stockholm Vatten och Avfall (SVOA)** utifrån
din adress och visar dem som sensorer i Home Assistant – ett datum per kärl plus en
sammanfattande "nästa hämtning".

Ingen inloggning, inga konton och inga nycklar. Integrationen använder samma
publika JSON-API som formuläret
[När kommer sopbilen?](https://www.stockholmvattenochavfall.se/villa-och-radhus/avfallstjanster/nar-kommer-sopbilen/)
på stockholmvattenochavfall.se.

> Inofficiell integration. Inte kopplad till, godkänd av eller supportad av SVOA.

## Vad den gör

- Slår upp din adress via SVOA:s autocomplete och validerar den innan den sparas.
- Skapar en sensor per kärl (t.ex. restavfall/matavfall, papper/plast, glas/metall).
- Pollar SVOA var 12:e timme – datat ändras som mest en gång per dygn.
- Behåller entiteterna vid timeout eller felsida: de blir `unavailable` och fylls på
  igen vid nästa lyckade poll, de tas aldrig bort.
- Byter du adress via **Konfigurera** flyttas samma entiteter med (inga dubbletter).

## Installation via Marketplace

Marketplace är Home Assistants inbyggda butik (heter HACS i äldre versioner – samma
förråd och samma `hacs.json` används av båda).

1. **Inställningar → Marketplace** (i Home Assistant 2026.11 och senare).
2. Lägg till repot som anpassat förråd med GitHub-adressen
   `https://github.com/vemsom/ha-svoa` och välj kategori **Integration**.
   Ange repots URL – inte någon Marketplace-länk.
3. Sök upp **SVOA sophämtning**, ladda ner och starta om Home Assistant.
4. **Inställningar → Enheter och tjänster → Lägg till integration → SVOA sophämtning**.

På äldre versioner (HACS): HACS → **Integreringar** → menyn ⋮ → **Anpassade förråd**,
klistra in `https://github.com/vemsom/ha-svoa`, kategori **Integration**, ladda ner.

### Manuell installation

Ladda ner senaste releasen och kopiera `custom_components/svoa` till din
`config/custom_components/`-katalog, starta om och lägg till integrationen som ovan.

## Konfiguration

1. Skriv gata och husnummer, t.ex. `Sveavägen 21`. Ort och postnummer fylls i automatiskt.
2. Välj rätt adress i listan som kommer från SVOA.
3. Klart. Adressen valideras mot SVOA:s API innan posten skapas – hittas inga
   kommande hämtningar skapas ingen post.

Vill du byta adress: **Inställningar → Enheter och tjänster → SVOA sophämtning →
Konfigurera**.

## Entiteter

Enhetens namn är adressen. Entiteterna har korta, fasta id:n utan adress:

| Entitet | State | Attribut |
| --- | --- | --- |
| `sensor.svoa_next_pickup` | Nästa hämtningsdatum oavsett kärl (`YYYY-MM-DD`) | `days_until`, `weekday`, `groups`, `group` |
| `sensor.svoa_<kärl>` | Nästa hämtningsdatum för kärlet (`YYYY-MM-DD`) | `group`, `weekday`, `fetch_frequency`, `days_until` |

Exempel på kärl-id:n: `sensor.svoa_karl_1_restavfall_och_matavfall`,
`sensor.svoa_karl_2_papper_och_plast`, `sensor.svoa_karl_3_glas_och_metall`.
Kärlnamnen kommer från SVOA och kan se olika ut för olika adresser; nya kärl dyker
upp automatiskt vid nästa poll.

`days_until` räknas i Home Assistants tidszon: `0` = hämtning idag, `1` = imorgon.

## Exempel: notis kvällen innan

```yaml
alias: Sophämtning – notis kvällen innan
trigger:
  - platform: time
    at: "20:00:00"
condition:
  - condition: template
    value_template: "{{ state_attr('sensor.svoa_next_pickup', 'days_until') | int(99) == 1 }}"
action:
  - action: notify.mobile_app_din_telefon
    data:
      title: Sopbilen kommer imorgon
      message: >-
        {{ state_attr('sensor.svoa_next_pickup', 'groups') | join(', ') }}
        hämtas imorgon ({{ state_attr('sensor.svoa_next_pickup', 'weekday') }}).
mode: single
```

Filen finns även i [`examples/automation/notis-kvallen-innan.yaml`](examples/automation/notis-kvallen-innan.yaml).

## Kort i dashboarden

```yaml
type: entities
title: Sophämtning
entities:
  - entity: sensor.svoa_next_pickup
    name: Nästa hämtning
  - type: attribute
    entity: sensor.svoa_next_pickup
    attribute: days_until
    name: Dagar kvar
  - entity: sensor.svoa_karl_1_restavfall_och_matavfall
  - entity: sensor.svoa_karl_2_papper_och_plast
  - entity: sensor.svoa_karl_3_glas_och_metall
```

## Så funkar det

- `GET .../nar-kommer-sopbilen/AutoCompleteMe?query=<adress>` → adressförslag
  (`value` = full adress, `data` = postnummer).
- `GET .../nar-kommer-sopbilen/Search?address=<urlkodad adress>` → en post per kärl
  med `group`, `fetchFrequency`, `executionDate` och `weekday`.

API:t svarar alltid HTTP 200, även vid fel. Integrationen tolkar därför svaret:
`[]` = adressen har inga hämtningar, `{"error": ...}` = adressen har fel format,
och en HTML-sida = tillfälligt fel (entiteterna blir `unavailable`, inget kastas).

## Felsökning

| Symptom | Orsak / åtgärd |
| --- | --- |
| Entiteterna blir `unavailable` | SVOA svarar inte eller har en felsida. De kommer tillbaka automatiskt vid nästa poll (12 h), eller starta om integrationen. |
| "Inga adresser matchade sökningen" | Skriv gata **och** nummer, t.ex. `Sveavägen 21`. Bara gatunamn ger inga träffar. |
| "Inga kommande hämtningar hittades" | Adressen ligger utanför SVOA:s område, eller så är adressen felstavad. |
| Fel adress sparad | **Konfigurera** på integrationen och välj en ny adress. |

## Utveckling

```bash
python -m pytest            # parsertester, ren Python (inga HA-beroenden)
python scripts/smoke_live.py "Sveavägen 21, Stockholm, 111 34"   # rökprov mot SVOA
```

HA-testerna i `tests/ha/` använder
[pytest-homeassistant-custom-component](https://github.com/MatthewFlamm/pytest-homeassistant-custom-component)
och hoppas över automatiskt om Home Assistant inte är installerat.

Repot innehåller inga riktiga adresser eller personuppgifter; ett test
(`tests/test_no_personal_data.py`) bevakar det.

## Licens

[MIT](LICENSE)
