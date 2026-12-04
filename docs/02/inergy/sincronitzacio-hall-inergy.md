---
title: "Sincronització de CUPS i consums de HALL cap a Inergy"
author: "joseantonioarias"
reviewed_by: "joseantonioarias"
owner: "Equip de Tecnologia de L'Energètica"
status: "draft"
version: "1.0"
creation_date: "2026-12-04"
review_date: "2026-12-04"
review_after_months: 6
tags:
    - "inergy"
    - "hall"
    - "gisce"
    - "prefect"
    - "teulada"
    - "integració"
---

# Sincronització de CUPS i consums de HALL cap a Inergy

## Objectiu i abast

Dos flows de Prefect envien a la plataforma d'Inergy (API *SIE Catalog* i *Timeseries*) les dades
dels clients que tenim a GISCE, llegint-les de la base de dades HALL:

1. **CUPS** (`cups_compare_and_create`): compara els CUPS amb pòlissa activa a GISCE amb els
   contractes del projecte d'Inergy i n'informa de les diferències.
2. **Consums** (`consumption_upload_by_window`): puja a Inergy el millor valor quart-horari (MVQH)
   del període pendent de cada contracte que hi ha a Inergy.

Aquest article és la referència tècnica: arquitectura, lògica, comportament de l'API d'Inergy i
operació. Recull l'estat a 04/12/2026 (branca `CU-869cvehkx_Inergy_MVP` de `le-monorepo`,
ClickUp 869cvehkx).

!!! warning "Estat"

    - Funciona contra l'entorn de **proves** d'Inergy (`-dev`). Falten les URL, el projecte i les
      credencials de producció.
    - **No dona d'alta contractes** a Inergy: només informa dels CUPS que falten, fins que es
      decideixin la resta de camps d'alta (vegeu [Alta de contractes](#alta-de-contractes)).
    - Preparat per desplegar a Edison (Dokploy), encara **no desplegat** i **sense calendari**.

## Codi

Al repositori `le-monorepo`, vertical `teulada`:

| Ruta | Contingut |
| --- | --- |
| `verticals/teulada/lib_inergy/` | Client de l'API d'Inergy (`le_inergy.ApiClient`) i DTO |
| `verticals/teulada/lib_inergy/notebooks/nb_inergy_api.py` | Catàlegs i experiments amb l'API (només `-dev`) |
| `verticals/teulada/app_inergy_flows/` | Flows, consultes a HALL i punt d'entrada `flows-all` |
| `verticals/teulada/app_inergy_flows/notebooks/nb_inergy_flows_dry_run.py` | Prova en sec dels flows, sense escriure res |
| `infra/compose.local.yml` (servei `le-inergy-flows`) | Desplegament local |
| `infra/app_teulada_inergy_flows/compose.tera-dokploy.yml` | Desplegament a Dokploy |
| `.github/workflows/app-teulada-inergy-flows-image-create.yml` | Construcció manual de la imatge |

## Arquitectura

```mermaid
flowchart LR
    gisce[("GISCE PRO")] -- postgres_fdw --> hall[("HALL<br/>energetica")]
    subgraph prefect["Prefect · inergy-flows"]
        cups["cups_compare_and_create"] -- "en acabar Completed" --> mvqh["consumption_upload_by_window"]
    end
    hall -- "CUPS actius (public)" --> cups
    hall -- "MVQH (develrw.mvqh_mv)" --> mvqh
    cups -- "GET contractes" --> catalog["Inergy<br/>SIE Catalog API"]
    mvqh -- "POST consums" --> timeseries["Inergy<br/>Timeseries API"]
```

- El procés `flows-all` serveix els dos deployments (`prod`) amb un `Runner` de Prefect i el
  webserver de salut al port 8080.
- El flow de consums s'executa automàticament (automation de Prefect) cada vegada que el de CUPS
  acaba bé, tant si l'ha llançat el calendari com si s'ha executat a mà.
- Tots dos tenen límit de concurrència 1: si ja n'hi ha un en marxa, la nova execució es cancel·la.
- El calendari és opcional (`INERGY_FLOWS_CRON`, hora de Madrid). Sense valor, l'execució és
  manual. El valor previst és `0 3 * * 0` (diumenge a les 03:00; s'eviten les 02:xx, que no
  existeixen o es repeteixen els dies de canvi d'hora).

## Accés a HALL

- Base de dades `energetica` amb l'usuari de servei `svc_energetica_etl` (vegeu
  [Usuaris i perfils de BD a HALL](../../01/postgres/usuaris-perfils-hall.md)).
- Host `gw.lenergetica.gisce.cloud`, port 5444, **sense SSL** (el servidor no el suporta). La
  connexió es protegeix amb el gateway de GISCE, que només accepta les IP autoritzades: cal obrir
  el canal cada dia. A Edison ho fa una tasca del cron, i el servei de la BD de HALL hi és inclòs
  (vegeu [Gateway GISCE a Edison](../../04/edison/gateway-gisce.md)). En local, cal obrir-lo a mà
  per a la IP pròpia.
- Si el canal no és obert, els flows fallen en connectar (timeout del pool).

## Dades d'origen

### CUPS

```sql
SELECT DISTINCT c.name
FROM public.giscedata_cups_ps AS c
JOIN public.giscedata_polissa AS p ON p.cups = c.id
WHERE p.active
```

- Les taules `public.giscedata_*` de HALL són foreign tables de la BD de producció de GISCE
  (vegeu [Configurar postgres_fdw](../../01/postgres/configurar-postgres_fdw.md)): dades en viu,
  però cada consulta va a producció.
- GISCE té CUPS de 22 caràcters; es normalitzen a 20 (majúscules, sense espais, primers 20) per
  comparar-los amb Inergy.

### Consums (MVQH)

Taula local `develrw.mvqh_mv`, consultada per CUPS i rang de dies:

- `timestamp`: **UTC sense zona**, etiquetat pel **final** del quart. Els dies de canvi d'hora no hi
  ha hores repetides (100 quarts el darrer diumenge d'octubre, 92 el de març).
- `date`: dia natural de Madrid. És el camp que s'usa per a la finestra.
- `ai_kwh`: energia activa importada. És l'únic valor que s'envia; les files sense valor es descarten.
- `origen`: només es llegeixen `datadis_h`, `epfpfqh_H2`, `epfpfqh_H3`, `epfpfqh_HD`, `F1`, `F5D`,
  `P1`, `P2`, `P5D`, `perfilat_distri` i `previsio`.

## Lògica de la pujada de consums

### Finestra

Es puja fins a **un mes abans** de la data d'execució (dia anterior inclòs), perquè les dades es
consolidin:

| Cas | Inici | Final | Exemple (execució 03/12/2026) |
| --- | --- | --- | --- |
| Primera càrrega | 7 mesos abans | 1 mes abans menys 1 dia | 03/05/2026 – 02/11/2026 |
| Càrregues següents | Un mes abans de l'última execució correcta | 1 mes abans menys 1 dia | Última el 26/11 → 26/10 – 02/11 |

- La durada de la primera càrrega és `consumption_window_months` (6 per defecte).
- **No hi ha taula d'estat.** L'"última execució correcta" és l'última execució `Completed` del
  deployment, consultada a Prefect, ignorant-ne les que tenien `start_date`/`end_date`.
- Amb els paràmetres `start_date` i `end_date` es pot forçar un rang (recàrrega manual).
- Es processen tots els contractes que hi ha a Inergy, també els de prova sense dades a HALL.

### Transformació i enviament

- Tipus de lectura segons `origen`: `previsio` → estimada, `perfilat_distri` → perfilada, la resta
  → real.
- **Es resten 15 minuts** a cada `timestamp`: HALL etiqueta pel final del quart i Inergy per l'inici.
- Es fa una crida per CUPS, tipus de lectura i lot de fins a 2.976 punts
  (`consumption_batch_size`, un mes de 31 dies), amb `timezone=UTC`, freqüència PT15M, unitats kWh,
  origen *load curve* i `net=false`.
- Les franges ja enviades **no es tornen a enviar**.

### Errors i informes

- Un error d'un CUPS (HALL o API) no atura la resta: el flow acaba `Completed` i l'error queda a
  l'artefacte. Es recarrega a mà amb `start_date`/`end_date`.
- Artefactes de Prefect:

| Clau | Flow | Contingut |
| --- | --- | --- |
| `teulada-inergy-cups-comparison` | CUPS | Recomptes de CUPS a cada banda i coincidents |
| `teulada-inergy-cups-differences` | CUPS | CUPS que només són a una banda i resultat |
| `teulada-inergy-consumption-summary` | Consums | Finestra, CUPS, punts, crides i errors |
| `teulada-inergy-consumption-results` | Consums | Resultat per CUPS |

!!! danger "Dades personals"

    Els artefactes i els notebooks contenen CUPS i consums reals: no els compartiu fora de l'equip.

## Alta de contractes

Encara no implementada. Valors confirmats el 04/12/2026, consultats als catàlegs de l'API
(notebook `nb_inergy_api.py`, secció 1) i definits com a constants `CONTRACT_*` a
`app_inergy_flows/src/le_inergy_flows/contracts.py`:

| Camp | Valor | Nom a Inergy | Motiu |
| --- | --- | --- | --- |
| `idSource` | 0 | Electricity | Generem, comercialitzem i distribuïm electricitat |
| `idSubSource` | 5 | Electricity | Única subfont de la font 0 |
| `idZone` | 1 | Peninsula | Operem a Catalunya |
| `idUse` | 0 | Building | Provisional: l'únic dels quatre usos (Building, Frame, Hydrant, Vehicle) que encaixa |

Pendents de decidir: l'element (un per CUPS o un d'existent), la tarifa (`idRate`, catàleg per
font), les potències P1–P6 i la data d'inici.

## Comportament de l'API d'Inergy

Comprovat amb experiments a l'entorn `-dev` (notebook `nb_inergy_api.py`) el 04/12/2026.
Especificació OpenAPI: `https://sie-api-catalog-dev.inergy.online/swagger/v1/swagger.json` i
`https://timeseries-dev.inergy.online/swagger/v1/swagger.json`.

- **POST de consums amb `timezone=UTC`**: les dates han de dur el sufix `Z`; si no, HTTP 400
  *"All DateTimes must be in UTC format."*
- **Ingesta asíncrona**: les dades són visibles 1–2 minuts després del POST.
- **Duplicats**: tornar a enviar un quart el **sobreescriu** (guanya l'últim).
- **Canvi d'hora**: enviant en UTC no es perd cap quart.
- **Etiquetatge**: Inergy etiqueta cada quart per l'**inici** del període.
- **Zona de la sèrie**: la fixa el contracte (Europe/Madrid als contractes reals); les lectures
  tornen `datetime` en aquesta zona i `datetime_UTC`.
- **Lectura**: màxim 1 any per crida a PT15M.
- **Alta de contracte**: l'element ha d'existir al projecte; potències opcionals però, si n'hi ha,
  exactament 6; HTTP 409 si el CUPS ja existeix.

## Operació

### En local

Des de `verticals/teulada/` del worktree, amb el gateway de GISCE obert per a la IP pròpia:

```bash
# Aixeca Prefect i el servei le-inergy-flows (secrets via fnox)
mise run local:aixeca-app-inergy-flows

# Prova en sec, sense escriure res
scripts/marimo-vscode edit app_inergy_flows/notebooks/nb_inergy_flows_dry_run.py
```

La configuració no secreta és a `verticals/teulada/.env.local` (`INERGY_API__*`, `DB_HALL__*`) i les
contrasenyes, xifrades a `verticals/teulada/fnox.toml` (`INERGY_API__PASSWORD`, `DB_HALL__PASSWORD`).

### A Edison (Dokploy)

Pendent del primer desplegament:

1. Construir la imatge `ghcr.io/lenergetica/app-teulada-inergy-flows` amb el workflow
   `app-teulada-inergy-flows-image-create` (o automàticament, en fer push a `main`, amb
   `python-apps-ci`).
2. Crear al Swarm els secrets `inergy_api_password_v1` i `hall_db_password_v1`
   (`prefect_auth_string_v1` ja existeix). Les comandes són a la capçalera de
   `compose.tera-dokploy.yml`.
3. Crear l'aplicació a Dokploy a partir de `infra/app_teulada_inergy_flows/compose.tera-dokploy.yml`.

### Executar i comprovar

1. A Prefect, executar el deployment `cups-compare-and-create/prod` (*Quick run*).
2. En acabar, s'executa sol `consumption-upload-by-window/prod`.
3. Revisar els artefactes: errors a zero i punts coherents amb el nombre de CUPS i dies.

Per activar el calendari, definir `INERGY_FLOWS_CRON` a l'entorn del servei i tornar-lo a desplegar.

## Decisions provisionals i preguntes obertes

A revisar amb negoci (Martí):

- Resta de camps d'alta dels contractes (tarifa, P1–P6, data d'inici), si cal un element per
  CUPS, i confirmar l'ús *Building*.
- Si 6 mesos d'històric inicial són suficients.
- Origen dels CUPS: `public` (pòlisses actives a GISCE) o `develrw.inventari_cups`.
- La correcció dels 15 minuts i la freqüència setmanal.
- No reenviar franges: si una estimació (`previsio`) millora després, Inergy no se n'assabenta.
- Sense taula d'estat: els CUPS que fallen no es reintenten sols.

Pendents d'Inergy:

- Zona horària de les sèries i per què `datetime_UTC` surt desplaçat.
- Significat de `net`.
- Format esperat del CUPS (20 o 22 caràcters).
- Límit de punts per crida.
- URL, projecte i credencials de producció.

Millora prevista: processar només els CUPS que hi ha a totes dues bandes.
