---
title: "Sincronització de CUPS i consums de HALL cap a Inergy"
author: "joseantonioarias"
reviewed_by: "joseantonioarias"
owner: "Equip de Tecnologia de L'Energètica"
status: "draft"
version: "1.19"
creation_date: "2026-12-04"
review_date: "2026-12-21"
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

1. **Contractes** (`sync_contracts_flow`): compara els CUPS amb pòlissa activa a GISCE amb el
   CUPS dels contractes del projecte d'Inergy i n'informa de les diferències.
2. **Consums** (`sync_consumptions_flow`): puja a Inergy el millor valor quart-horari (MVQH) que
   encara no té cada CUPS de GISCE amb un sol contracte al projecte.

Aquest article és la referència tècnica: arquitectura, lògica, comportament de l'API d'Inergy i
operació. Recull l'estat a 17/12/2026 (branca `CU-869cvehkx_Inergy_MVP_2` de `le-monorepo`,
ClickUp 869cvehkx).

!!! warning "Estat"

    - Funciona contra l'entorn de **proves** d'Inergy (`-dev`). A producció el login funciona,
      però el catàleg i les sèries no responen o deneguen l'accés: pendent d'Inergy (vegeu
      [Decisions provisionals i preguntes obertes](#decisions-provisionals-i-preguntes-obertes)).
    - **La versió 1.0 no dona d'alta subministraments ni edificis** a Inergy: només informa dels
      CUPS que falten perquè s'hi donin d'alta a mà. Tampoc no modifica els que ja hi són. L'alta
      automàtica queda per a la versió 1.1 i l'actualització, per a la 1.2 (vegeu
      [Alta de contractes](#alta-de-contractes)).
    - Preparat per desplegar a Edison (Dokploy), encara **no desplegat** i **sense calendari**.

## Codi

Al repositori `le-monorepo`, vertical `teulada`:

| Ruta | Contingut |
| --- | --- |
| `verticals/teulada/lib_inergy/` | Client de l'API d'Inergy (`le_inergy.ApiClient`) i DTO |
| `verticals/teulada/lib_inergy/notebooks/nb_inergy_api.py` | Catàlegs i experiments amb l'API (només `-dev`) |
| `verticals/teulada/app_inergy_flows/src/le_inergy_flows/contract_flows.py` | Flow de contractes i els seus artefactes |
| `verticals/teulada/app_inergy_flows/src/le_inergy_flows/contracts.py` | Tasks i lògica de la comparació de CUPS |
| `verticals/teulada/app_inergy_flows/src/le_inergy_flows/consumption_flows.py` | Flow de consums i els seus artefactes |
| `verticals/teulada/app_inergy_flows/src/le_inergy_flows/consumptions.py` | Tasks i lògica de la pujada de consums |
| `verticals/teulada/app_inergy_flows/src/le_inergy_flows/hall.py` | Consultes a HALL (SQL escrit a mà) |
| `verticals/teulada/app_inergy_flows/src/le_inergy_flows/deploy.py` | Deployments i límits de concurrència; punt d'entrada `deploy-all-flows` |
| `verticals/teulada/app_inergy_flows/notebooks/nb_inergy_flows_dry_run.py` | Prova en sec dels flows, sense escriure res |
| `verticals/teulada/app_inergy_flows/notebooks/nb_inergy_export_comparison.py` | Comparació de CUPS amb l'exportació de subministraments del SIE, com si l'API de producció funcionés |
| `verticals/teulada/app_inergy_flows/notebooks/nb_inergy_create_sample_dev.py` | Alta d'una mostra de CUPS a `-dev` com ho faria la versió 1.1, amb coordenades i confirmació |
| `reusables/lib_geocoder/` | Coordenades d'una adreça (`le_geocoder.pull_coordinates`): Cadastre per referència cadastral i, si no, geocodificador de l'ICGC |
| `infra/compose.local.yml` (servei `le-inergy-flows`) | Desplegament local |
| `infra/app_teulada_inergy_flows/compose.tera-dokploy.yml` | Desplegament a Dokploy |
| `.github/workflows/app-teulada-inergy-flows.yml` | CI de l'aplicació: lint, typecheck, tests i imatge |

El codi segueix les convencions de noms de `docs/agents-noms.md` i l'estructura de mòduls dels
flows d'Infracat. El glossari de domini hi inclou `CUPS`, `HALL` i `MVQH`.

## Arquitectura

```mermaid
flowchart LR
    gisce[("GISCE PRO")] -- postgres_fdw --> hall[("HALL<br/>energetica")]
    subgraph prefect["Prefect · inergy-flows"]
        contracts["sync_contracts_flow"] -- "en acabar Completed" --> consumptions["sync_consumptions_flow"]
    end
    hall -- "CUPS actius (public)" --> contracts
    hall -- "CUPS actius i<br/>MVQH (develrw.mvqh_mv)" --> consumptions
    consumptions -- "GET CUPS dels contractes" --> catalog
    contracts -- "GET CUPS dels contractes" --> catalog["Inergy<br/>SIE Catalog API"]
    consumptions -- "GET última dada (P1D)<br/>POST consums" --> timeseries["Inergy<br/>Timeseries API"]
```

- El procés `deploy-all-flows` crea els límits de concurrència, serveix els dos deployments
  (`prod`) amb un `Runner` de Prefect i exposa el webserver de salut al port 8080.
- El flow de consums s'executa automàticament (automation de Prefect) cada vegada que el de
  contractes acaba bé, tant si l'ha llançat el calendari com si s'ha executat a mà.
- Tots dos tenen límit de concurrència 1: si ja n'hi ha un en marxa, la nova execució es cancel·la.
- El calendari és opcional (`INERGY_FLOWS_CRON`, hora de Madrid). Sense valor, l'execució és
  manual. El valor previst, acordat amb negoci (21/12/2026), és `0 3 * * 0` (diumenge a les 03:00;
  s'eviten les 02:xx, que no existeixen o es repeteixen els dies de canvi d'hora).

### Tasks i límits de concurrència

| Task | Accés | Tag de concurrència | Reintents |
| --- | --- | --- | --- |
| `load_active_cups` | HALL (lectura) | `needs-hall-postgres` | 2 (60 s, 300 s) |
| `pull_contract_cups` | Inergy (lectura) | `needs-inergy-api` | 3 (20 s, 60 s, 300 s) |
| `pull_last_consumption_date` | Inergy (lectura) | `needs-inergy-api` | 3 (20 s, 60 s, 300 s) |
| `load_mvqh` | HALL (lectura) | `needs-hall-postgres` | 2 (60 s, 300 s) |
| `push_consumptions` | Inergy (escriptura) | `needs-inergy-api` | 3 (20 s, 60 s, 300 s) |
| `sync_cups_consumptions` | Orquestra les quatre anteriors per a un CUPS | cap | 0 |

- Límits per tag, creats en arrencar `deploy-all-flows`: **5** tasks simultànies amb
  `needs-inergy-api` i **2** amb `needs-hall-postgres`. Són límits globals del servidor Prefect.
- Una task que espera torn ho torna a provar cada 3 segons
  (`PREFECT_TASK_RUN_TAG_CONCURRENCY_SLOT_WAIT_SECONDS`).

## Accés a HALL

- Base de dades `energetica` amb l'usuari de servei `svc_energetica_etl` (vegeu
  [Usuaris i perfils de BD a HALL](../../01/postgres/usuaris-perfils-hall.md)).
- Host `gw.lenergetica.gisce.cloud`, port 5444, **sense SSL** (el servidor no el suporta). La
  connexió es protegeix amb el gateway de GISCE, que només accepta les IP autoritzades: cal obrir
  el canal cada dia. A Edison ho fa una tasca del cron, i el servei de la BD de HALL hi és inclòs
  (vegeu [Gateway GISCE a Edison](../../04/edison/gateway-gisce.md)). En local, cal obrir-lo a mà
  per a la IP pròpia.
- Les consultes es fan dins d'una transacció de només lectura (`SET TRANSACTION READ ONLY`).
- Si el canal no és obert, els flows fallen en connectar (timeout del pool).
- **SQL escrit a mà, sense Sqlc** (`hall.py`): Sqlc valida les consultes contra l'esquema de les
  migracions del vertical, i l'esquema de HALL no n'hi forma part. Amb només dues consultes, no
  compensa mantenir-ne una còpia per a Sqlc. En canvi, `app_infracat_flows` llegeix la BD pròpia
  i té l'SQL en fitxers `.sql` que processa Sqlc.
- **Previst per a la versió 1.1:** passar les consultes de HALL a Sqlc, perquè n'hi haurà moltes
  més (tarifa, potències, adreça, referència cadastral, grup de client). L'esquema per a Sqlc
  seria un fitxer `hall_schema.sql` amb les taules i columnes que fem servir, compartit amb els
  tests (ara és `HALL_TEST_SCHEMA` a `conftest.py`). L'SQL exploratori dels notebooks es quedaria
  inline.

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
- Inclou les pòlisses actives en estat *esborrany* (244 de 5.356 el 17/12/2026); a confirmar amb
  negoci si hi han de ser. Altres fonts possibles a HALL: vegeu
  [Correspondència entre GISCE i el SIE d'Inergy](#correspondencia-entre-gisce-i-el-sie-dinergy).
- A GISCE tots els CUPS tenen 22 caràcters: els 20 del subministrament i 2 de punt frontera (`0F`,
  o `1P` en 7 dels actius, 17/12/2026). Al camp *CUPS* d'Inergy, en canvi, gairebé sempre en tenen
  20 (4.562 de 4.605 a l'exportació del 15/12/2026). Es normalitzen a 20 (majúscules, sense espais,
  primers 20) per comparar-los (vegeu [Aparellament amb Inergy](#aparellament-amb-inergy)).
- Comprovat el 17/12/2026: ni a GISCE ni al camp *CUPS* de l'exportació d'Inergy hi ha dos CUPS
  diferents que coincideixin en els 20 primers caràcters; per tant, ara no hi ha cap CUPS amb
  diversos contractes.

### Aparellament amb Inergy

Segons l'especificació OpenAPI del catàleg, `GET /project/{id}/contracts` retorna *"a list of CUPS
identifiers"*, i la resta d'operacions d'un contracte (detall, tarifa, potències) s'identifiquen
pel mateix valor (`/contract/{cups}`). El detall de cada contracte no aporta, doncs, cap valor per
aparellar.

Al web del SIE, en canvi, cada subministrament té dos camps, *Subministrament* i *CUPS*, que a
producció sovint són diferents: segons l'exportació del 15/12/2026, de 4.605 subministraments,
3.092 tenen com a *Subministrament* el CUPS sense l'últim caràcter, 1.009 sense els dos últims,
359 el CUPS amb el sufix `0F` (el camp *CUPS* no en té) i només 144 el CUPS sencer. Com que no tenim accés al web de
proves, no podem crear un contracte amb valors diferents per veure quin dels dos retorna l'API.

!!! warning "Supòsits a validar quan tinguem accés a l'API de producció"

    1. Quan es crea un contracte des de l'API, el valor de `cups` es desa tant al camp *CUPS* com
       al camp *Subministrament* del web.
    2. La llista de `GET /project/{id}/contracts` (usuari de servei) són els CUPS, de vegades
       només amb 20 caràcters.
    3. Aquests CUPS, normalitzats a 20 caràcters, es poden comparar amb els de GISCE.

    Es validen amb la primera comparació a producció: si hi ha uns 4.200 CUPS a totes dues bandes,
    es compleixen; si només n'hi ha uns 500, la llista retorna el *Subministrament* i caldrà
    aparellar d'una altra manera.

Amb aquests supòsits:

1. `pull_contract_cups` llegeix la llista paginada de CUPS dels contractes (una crida per pàgina).
2. `compute_cups_comparison` normalitza els CUPS de totes dues bandes a 20 caràcters i classifica:
    - CUPS a totes dues bandes, només a GISCE o només a Inergy;
    - CUPS amb **més d'un contracte** a Inergy (per exemple, `…0F` i `…1P`).
3. Per a cada CUPS que és a totes dues bandes amb **un sol contracte**, guarda el CUPS del
   contracte tal com és a Inergy (pot tenir 22 caràcters), que és el que cal a les crides de
   sèries. Només d'aquests es pugen consums: HALL es llegeix pel CUPS normalitzat. Els CUPS amb
   diversos contractes no es pugen fins que es decideixi a quin van.

## Correspondència entre GISCE i el SIE d'Inergy

D'on surt cada camp de cada objecte del SIE. Les taules de GISCE es llegeixen a HALL
(`public.*` són les de GISCE en viu; `develrw.*`, les de la base de dades d'anàlisi). Si no s'indica
el contrari, són del punt de subministrament (`giscedata_cups_ps`) i de la pòlissa activa del CUPS
(`giscedata_polissa`). Els endpoints són de l'API de catàleg, excepte els de consums, que són de
l'API de sèries. "Pendent" vol dir que està per validar amb negoci.

### Subministrament (contracte)

Llista: `GET /project/{idProject}/contracts` (versió 1.0). Alta: `POST /project/{idProject}/contract`
(versió 1.1; avui només al notebook de proves). Inergy no separa el CUPS i la pòlissa.

| Camp a Inergy | Origen |
| --- | --- |
| `cups` | `giscedata_cups_ps.name` dels CUPS amb pòlissa activa (`giscedata_polissa.active`), normalitzat als 20 primers caràcters. A la 1.0 només es compara amb la llista de contractes |
| `idSource`, `idSubSource` | Fixos: 0 i 5 (*Electricity*) |
| `idZone` | Fix: 1 (*Peninsula*). A GISCE seria `res_municipi.subsistema_id`; tots els CUPS són peninsulars |
| `idUse` | Fix: 0 (*Building*), supòsit |
| `idElement` | L'edifici del CUPS (vegeu [Edifici](#edifici-element)) |
| `idRate` | `giscedata_polissa.tarifa` → `giscedata_polissa_tarifa.name` (tarifa d'accés), aparellada pel nom amb el catàleg `GET /rates/0` |
| `powers` | `giscedata_polissa_potencia_contractada_periode.potencia` (kW) de cada període (`periode_id` → `giscedata_polissa_tarifa_periodes`, tipus `tp`; nom P1–P6 a `product_template`), a la posició que diu `powerPeriods` de `GET /rate/{idRate}` (2.0TD: P1 a la 1 i P2 a la 3); la resta, 0 |
| `startDate`, `endDate` | Fixes: 01/01/2014 i 31/12/2050, com el procediment manual d'Inergy (data d'inici pendent) |
| `description` | Notebook de proves: un text fix. Versió 1.1: pendent |
| `numberContract` | No s'envia |

### Edifici (element)

Alta: `POST /project/{idProject}/element`; cerca pel codi: `GET /project/{idProject}/element/code/{code}`
(versió 1.1; avui només al notebook de proves). GISCE no té edificis: **es crea un edifici per CUPS**
(decisió del 22/12/2026), encara que dos CUPS siguin al mateix edifici real.

| Camp a Inergy | Origen |
| --- | --- |
| `code` | El CUPS de 20 caràcters (`giscedata_cups_ps.name`, normalitzat), el mateix que el del contracte. Al notebook de proves, amb el prefix `PROVA_` |
| `name` | `giscedata_cups_ps.direccio` (pendent) |
| `address` | `giscedata_cups_ps.direccio` |
| `city` | `giscedata_cups_ps.id_municipi` → `res_municipi.name` |
| `postalCode` | `giscedata_cups_ps.dp` (5.358 CUPS) |
| `latitude`, `longitude` | GISCE no en té (només `utm_x`/`utm_y` a 205 CUPS). Centre de la parcel·la al Cadastre per `giscedata_cups_ps.ref_catastral` o, si no, el geocodificador de l'ICGC per `nv` (carrer), `pnp` (número) i `res_municipi.ine` + `dc` (codi INE del municipi); vegeu [Geocodificació](#geocodificacio-implementada-el-18122026) |
| `idTypology` | Notebook de proves: *Others* (`GET /typologies/{idProject}`). Proposta 1.1: segons el grup de client de la pòlissa (`giscedata_polissa_category`, via `giscedata_polissa_category_rel`; 2.277 pòlisses en tenen) quan n'hi ha un d'evident, i si no, *Altres* (pendent) |
| `idUse` | Fix: 0 (*Building*), supòsit |
| `idSector` | Fix: *L'ENERGÈTICA* a producció (`GET /sectors/{idProject}`); cap a l'entorn de proves, que no és sectoritzat |
| `startDate`, `endDate` | Fixes: 01/01/2014 i 31/12/2050 |
| `description` | Notebook de proves: un text fix. Versió 1.1: pendent |
| `phone`, `email`, `contactPerson` | Buits |

### Consum quart-horari

Pujada: `POST /contract/{cups}/consumption`; última dada: `GET /contract/{cups}/consumption` (versió
1.0). Origen: `develrw.mvqh_mv` (consulta `SELECT_MVQH_BY_CUPS_QUERY` de `hall.py`).

| Camp a Inergy | Origen |
| --- | --- |
| `{cups}` (al camí) | El CUPS del contracte tal com el retorna `GET /project/{idProject}/contracts` |
| `datetime` de cada punt | `mvqh_mv.timestamp` menys 15 minuts (HALL marca el quart pel final i Inergy per l'inici), en UTC |
| `value` de cada punt | `mvqh_mv.ai_kwh` (energia activa importada) |
| `readingType` | `mvqh_mv.origen`: `previsio` → *Estimada*, `perfilat_distri` → *Perfilada*, la resta → *Real* (un tipus per crida) |
| `timezone`, `frequency`, `units` | Fixos: `UTC`, `PT15M` i `kWh` |
| `dataOrigin`, `net` | Fixos: `LoadCurve` i `false` |

### Sense origen a GISCE

- **Lot** (`GET /project/{idProject}/lots`): potser es correspon amb l'encàrrec
  (`develrw.polisses_resum_dashboard.codigo_encargo`, 727 encàrrecs); pendent. L'API no permet
  assignar-ne.
- **Factura fictícia** (`POST /project/{idProject}/cups/{cups}/bill`): no surt de GISCE; pendent
  si cal.

Altres fonts de HALL per als CUPS, per si en volem canviar:

- **`develrw.inventari_cups`** és una **vista** (per això no surt a la llista de taules d'alguns
  clients). Es basa en les modificacions contractuals: una fila per període de cada pòlissa (9.125
  files). Té 5.330 CUPS actius, tots dins dels nostres 5.356. També té la tarifa, la potència, la
  distribuïdora i el municipi.
- **`develrw.polisses_resum_dashboard`** és una **taula**, amb una fila per pòlissa (5.543): CUPS
  (`name_cups`; la columna `cups` és l'identificador intern), estat, encàrrec, titular, consum
  anual i potència. Les files *activa* (5.112) i *esborrany* (244) són exactament els nostres
  5.356 CUPS. No sabem qui l'omple ni cada quan, i per això no la fem servir com a origen; sí que
  pot servir per al titular i l'encàrrec.

## Lògica de la pujada de consums

### Finestra per CUPS

No hi ha taula d'estat: per a cada contracte, Inergy mateix diu per on cal continuar. Les crides
a Inergy fan servir el CUPS del contracte tal com és a Inergy (vegeu
[Aparellament amb Inergy](#aparellament-amb-inergy)).

1. `pull_last_consumption_date` llegeix els consums del contracte amb agregat diari (`P1D`,
   `dataOrigin=LoadCurve`) des del primer dia possible fins a la data d'execució, i en pren l'últim
   dia amb valor.
2. `compute_upload_window` calcula la finestra:
    - **Final**: un mes abans de la data d'execució, menys un dia (perquè les dades es consolidin;
      marge acordat amb negoci el 21/12/2026).
    - **Inici**: l'endemà de l'últim dia amb consum a Inergy, però mai abans de
      `consumption_window_months` (6 per defecte, confirmat per negoci el 21/12/2026) mesos abans
      del final.
    - Si l'inici és posterior al final, el CUPS està al dia i no es puja res.

| Cas (execució 14/12/2026) | Última dada a Inergy | Finestra |
| --- | --- | --- |
| CUPS sense dades | cap | 14/05/2026 – 13/11/2026 |
| CUPS amb dades recents | 03/11/2026 | 04/11/2026 – 13/11/2026 |
| CUPS al dia | 13/11/2026 | cap |
| CUPS amb dades antigues | 31/01/2025 | 14/05/2026 – 13/11/2026 |

- Inergy calcula l'agregat diari en la zona de la sèrie; com que es pugen dies sencers de Madrid,
  l'últim dia amb dades coincideix amb l'últim dia de Madrid pujat.
- Amb els paràmetres `start_date` i `end_date` del flow es força la mateixa finestra per a tots els
  CUPS, sense consultar Inergy (recàrrega manual).
- Només es processen els CUPS que són a GISCE i tenen un sol contracte a Inergy. Els contractes de
  prova que no són a GISCE no costen cap crida de sèries.

### Transformació i enviament

- Tipus de lectura segons `origen`: `previsio` → estimada, `perfilat_distri` → perfilada, la resta
  → real.
- **Es resten 15 minuts** a cada `timestamp`: HALL etiqueta pel final del quart i Inergy per l'inici.
- Els lots s'envien **en ordre cronològic**, amb `timezone=UTC`, freqüència PT15M, unitats kWh,
  origen *load curve* i `net=false`. Es tanca un lot quan canvia el tipus de lectura (l'API només
  n'accepta un per crida) o quan el dia següent ja no hi cap (fins a 2.976 punts,
  `consumption_batch_size`, un mes de 31 dies). Els lots es tallen entre dies sencers de Madrid.
- Amb dades reals de HALL (60 CUPS, 6 mesos) els tipus de lectura venen en blocs llargs: 1,1 trams
  per CUPS de mitjana, i unes 6 crides per CUPS en una càrrega inicial.
- Les franges ja enviades **no es tornen a enviar** (excepte en una recàrrega manual).

### Correccions posteriors a GISCE

Com que cada CUPS continua des de l'endemà de la seva última dada a Inergy, **el que canviï després
a GISCE en dies ja pujats no arriba a Inergy**. És un comportament acceptat (decisió del
14/12/2026, comunicada a negoci):

- Si una previsió (`previsio`, pujada com a estimada) se substitueix més tard per la lectura real,
  a Inergy hi queda l'estimació.
- Si GISCE omple més tard un forat de dies anteriors a l'última dada pujada, el forat no s'omple a
  Inergy.

El marge d'un mes abans de pujar redueix aquests casos però no els elimina. Per corregir un període
cal una recàrrega manual amb `start_date` i `end_date`, que ho torna a enviar tot i sobreescriu el
que hi hagi. Suposem (21/12/2026) que Inergy no necessita la lectura real en cap cas.

### Errors i informes

- Les tasks es reintenten segons la taula de
  [Tasks i límits de concurrència](#tasks-i-limits-de-concurrencia). Si l'API respon `false` a una
  pujada, es tracta com un error i també es reintenta. Com que Inergy sobreescriu els quarts
  repetits, reintentar una pujada és segur.
- Si un CUPS continua fallant, no atura la resta: el flow acaba `Completed`, el CUPS surt a
  l'artefacte amb l'error i la propera execució ho torna a provar des de la seva última dada.
- Els errors HTTP de l'API inclouen al missatge el cos de la resposta (retallat), que sol explicar
  el motiu. Així arriba a l'estat de la task i a la columna `error` de l'artefacte.
- Si l'API rebutja el token (HTTP 401), les lectures es tornen a autenticar i es reintenten al
  moment. Les escriptures no es reenvien, però el token es descarta i el reintent de la task
  s'autentica de nou.
- Si un CUPS falla a mitja pujada, el que ja és a Inergy no té buits i acaba en un dia complet
  (gràcies a l'ordre cronològic i al tall per dies), i la propera execució continua des de l'endemà.
  L'única excepció és un canvi de tipus de lectura a mig dia seguit d'un error just en aquell lot:
  es perdria la resta d'aquell dia fins a una recàrrega manual. Amb les dades mesurades és molt
  improbable.
- Artefactes de Prefect:

| Clau | Flow | Contingut |
| --- | --- | --- |
| `teulada-inergy-cups-comparison` | Contractes | Recomptes de CUPS a cada banda, coincidents, amb diversos contractes i CUPS amb consums a pujar |
| `teulada-inergy-cups-differences` | Contractes | CUPS que només són a una banda o amb diversos contractes (amb el CUPS de cada contracte), amb l'acció a fer a mà |
| `teulada-inergy-consumption-summary` | Consums | Data d'execució o finestra manual, CUPS, punts, crides i errors |
| `teulada-inergy-consumption-results` | Consums | Per CUPS i CUPS del contracte a Inergy: última dada a Inergy, finestra, punts, crides i error |

!!! danger "Dades personals"

    Els artefactes i els notebooks contenen CUPS i consums reals: no els compartiu fora de l'equip.

## Alta de contractes

**Decisió (16/12/2026): la primera versió que despleguem (1.0) no dona d'alta subministraments ni
edificis a Inergy.** Els CUPS que només són a GISCE surten a l'artefacte de diferències per donar-los
d'alta a mà, seguint el procediment d'Inergy (edifici amb sector *L'ENERGÈTICA*, subministrament amb
el CUPS als camps *Subministrament* i *CUPS*). A l'execució següent ja són a totes dues bandes i el
flow de consums els puja. L'alta automàtica queda pendent per a la **versió 1.1**.

**Decisió (17/12/2026): la versió 1.0 tampoc no modifica subministraments ni edificis**; les
correccions es fan a mà, i així el desplegament no depèn de les respostes d'Inergy. Hi ha
subministraments amb dades diferents de les de GISCE (per exemple, la tarifa o la potència), i no
sabem com afecten l'algoritme de repartiment d'energia d'Inergy. L'actualització automàtica queda
per a la **versió 1.2**. Segons negoci (17/12/2026), la dada clau per al repartiment són les
**coordenades dels edificis**: el flow les ha de comparar sobretot a elles (amb les del
geocodificador de l'ICGC) i, a més, la tarifa i les potències, que probablement no afecten el
repartiment però s'han de tenir bé. Es preveu com un **flow independent** que només faci això:

- escriu al catàleg d'Inergy i canvia dades que fa servir el repartiment: convé poder-lo
  executar, revisar (amb una prova en sec) i aturar per separat de la pujada de consums;
- té un ritme propi: execució puntual o mensual (les dades canvien poc);
- pot reaprofitar la lectura de GISCE i l'aparellament de CUPS del flow de contractes;
- l'API ho permet: `PUT /project/{idProject}/contract/{cups}/rate` i `.../powers` (amb data
  d'efecte, `dateChange`), `PUT /project/{idProject}/contract/{cups}` i
  `PUT /project/{idProject}/element/{idElement}/{idUse}`.

### Contracte (subministrament)

Valors confirmats el 04/12/2026, consultats als catàlegs de l'API
(notebook `nb_inergy_api.py`, secció 1) i definits com a constants `CONTRACT_*` a
`app_inergy_flows/src/le_inergy_flows/contracts.py`:

| Camp | Valor | Nom a Inergy | Motiu |
| --- | --- | --- | --- |
| `idSource` | 0 | Electricity | Generem, comercialitzem i distribuïm electricitat |
| `idSubSource` | 5 | Electricity | Única subfont de la font 0 |
| `idZone` | 1 | Peninsula | Operem a Catalunya |
| `idUse` | 0 | Building | Supòsit (21/12/2026): l'únic dels quatre usos (Building, Frame, Hydrant, Vehicle) que encaixa |

Segons negoci (17/12/2026), la tarifa i les potències probablement no intervenen en el càlcul del
repartiment d'Inergy, però si GISCE les té, s'han d'informar bé a Inergy.

**Tarifa (17/12/2026, confirmat amb negoci):** és la tarifa d'accés de la
pòlissa a GISCE (`giscedata_polissa.tarifa` → `giscedata_polissa_tarifa.name`). Les quatre de les
pòlisses actives són al catàleg d'Inergy (`GET /rates/0`) amb el mateix nom, i s'aparellen pel nom
i no per l'`idRate`, que pot variar entre entorns:

| Tarifa d'accés | Pòlisses actives | `idRate` a `-dev` |
| --- | ---: | ---: |
| 3.0TD | 2.969 | 15 |
| 2.0TD | 2.057 | 13 |
| 6.1TD | 325 | 18 |
| 6.4TD | 5 | 25 |

El catàleg també té variants amb sufix *A* i *VE* (per exemple, 2.0TDA i 3.0TDVE) i les tarifes
anteriors a 2021 (2.0A, 3.0A…), que de moment no es fan servir.

**Potències (17/12/2026, confirmat amb negoci):** com la tarifa, surten de la
pòlissa de GISCE: les potències contractades per període
(`giscedata_polissa_potencia_contractada_periode`, en kW; el període, a
`giscedata_polissa_tarifa_periodes` amb tipus `tp`). Totes les pòlisses actives en tenen:

| Tarifa d'accés | Pòlisses actives | Períodes de potència |
| --- | ---: | --- |
| 3.0TD | 2.973 | P1–P6 |
| 2.0TD | 2.057 | P1 i P2 |
| 6.1TD | 326 | P1–P6 |
| 6.4TD | 5 | P1–P6 |

En 1.976 pòlisses la potència varia entre períodes; `giscedata_polissa.potencia` és sempre la més
alta i, per tant, no n'hi ha prou. L'API en demana exactament sis, i el catàleg d'Inergy
(`GET /rate/{idRate}`, camp `powerPeriods`) diu que la 2.0TD té els períodes de potència 1 i 3 (les
altres TD, de l'1 al 6). Per a les 2.0TD enviaríem P1 de GISCE a la posició 1, P2 a la 3 i 0 a la
resta, a confirmar amb Inergy.

Dates provisionals, com fa Inergy a
mà: alta l'01/01/2014 i baixa el 31/12/2050. També cal saber si calen la factura fictícia i
l'assignació a un lot del procediment manual (pregunta M8); l'API no permet assignar lots.

### Edifici (element) per a la versió 1.1

Cada contracte penja d'un element del projecte (`idElement`), que ha d'existir abans. **Es crea
un edifici per CUPS**, amb el CUPS de 20 caràcters com a codi (decisió del 22/12/2026). Si dos o
més CUPS són al mateix edifici real, a Inergy tindran edificis diferents, amb les mateixes
coordenades.

Es va descartar reaprofitar l'edifici existent de la mateixa parcel·la cadastral (proposta del
notebook `nb_inergy_export_comparison.py`): la referència cadastral falta a 1.065 dels 5.367 CUPS
actius, i amb l'exportació del 15/12/2026, dels 1.138 CUPS que faltaven, només 34 tenien un sol
edifici a la parcel·la (12 en tenien diversos, 499 cap i 593 no tenien referència). També es va
descartar `giscedata_cups_ps.id` com a codi: és intern de GISCE, no es pot interpretar des del SIE
i pot coincidir amb els codis numèrics existents. Amb el CUPS com a codi, l'alta es pot repetir
sense duplicar edificis (es troba per `GET …/element/code/{code}`).

Els camps per crear-lo (`POST /project/{id}/element`) i d'on surt cada un són a
[Correspondència: Edifici (element)](#edifici-element).

**Coordenades a HALL (17/12/2026).** GISCE no té latitud i longitud dels CUPS: només
`giscedata_cups_ps.utm_x`/`utm_y` (UTM, en metres, amb el fus a `utm_fus`), omplertes a 205 CUPS
actius (203 al fus 31, 2 al fus 28, que segurament és un error, i 2 amb valor 0). Per convertir-les
caldria confirmar el sistema de referència (probablement ETRS89, EPSG:25831) i una llibreria com
`pyproj`. A HALL no hi ha taules cartogràfiques de GISCE (`giscegis_*`) ni PostGIS. Les dades
d'Infracat (`develrw.icat_patrimonies`, 52 edificis) sí que tenen coordenades, però només hi ha els
actius amb generació i cap relació amb els CUPS; en canvi, cal donar d'alta tots els consumidors.
Per tant, per a la gran majoria d'edificis nous caldrà geocodificar l'adreça o fer servir el
Cadastre a partir de la referència cadastral.

Els edificis de prova que Inergy va crear a `-dev` tenen la latitud i la longitud intercanviades
(per exemple, latitud 2,17 i longitud 41,40); convé validar que els valors que enviem caiguin dins
de Catalunya.

#### Geocodificació (implementada el 18/12/2026)

El reusable `le-geocoder` (`reusables/lib_geocoder/`) fa servir dos serveis públics, sense clau:

1. **Cadastre** (`Consulta_CPMRC`, versió JSON, `SRS=EPSG:4326`): si el CUPS té referència
   cadastral (4.302 dels 5.367 actius), el centre de la parcel·la a partir dels 14 primers
   caràcters. Respon HTTP 200 també amb errors: el codi 9 (no existeix) i el 72 (sense
   cartografia) es tracten com a "sense coordenades".
2. **Geocodificador de l'ICGC** (`https://eines.icgc.cat/geocodificador/cerca`, capa
   `address`): si no hi ha referència o el Cadastre no la troba, cerca el carrer (`nv`) i el
   número (`pnp`), filtrat pel codi INE del municipi (`mun` = `res_municipi.ine` + `dc`). Respon
   GeoJSON en WGS84 i **no dona cap puntuació**: el resultat es compara amb el carrer, el número i
   el municipi de GISCE.

Lliçons de les proves amb adreces reals:

- Amb el tipus de via en castellà de GISCE (`res_tipovia`: *CALLE*, *AVENIDA*…) l'ICGC no troba
  res: no s'envia. El nom del municipi al text també empitjora els resultats si ja es filtra pel
  codi.
- Si el número no existeix, l'ICGC no retorna el carrer: es torna a cercar sense número (retorna
  el carrer amb l'etiqueta "[primer portal]").
- Els noms de GISCE poden ser més curts que els de l'ICGC ("Jacint Verdaguer" i "Mossèn Jacint
  Verdaguer"): es consideren el mateix carrer si les paraules significatives d'un són totes a
  l'altre.

Estats del resultat:

| Estat | Quan | Ús |
| --- | --- | --- |
| `exact` | Parcel·la del Cadastre, o una sola adreça de l'ICGC amb el mateix carrer i número | Sense confirmació |
| `approximate` | Mateix carrer, però sense número a GISCE (S/N) o un altre número | Cal triar un candidat |
| `ambiguous` | Cap candidat amb el mateix carrer, o més d'un amb el mateix carrer i número | Cal triar un candidat |
| `not_found` | Cap resultat | A mà |

Amb 150 CUPS actius reals: 121 exactes del Cadastre, 10 exactes de l'ICGC (87 % en total), 12
aproximats (gairebé tots sense número), 1 ambigu i 5 no trobats, que solen ser noms que no són
adreces postals (per exemple, "ZONA ESTACIÓ DEPURADORA").

#### Edificis existents (exportació d'elements del 16/12/2026)

| Camp | Què hi ha (4.072 edificis) |
| --- | --- |
| Codi | Cap convenció única: `EQU_…` 1.720, `EQ_…` 746, numèric de 3 a 5 xifres 1.151, altres 389 |
| Tipologia | *Altres* 3.637, *Educació* 214, *Administratiu* 138, *Edifici* 42, *Cultural* 25, *EDAR* 9, *Sanitari* 7 |
| Sector | Buit 3.559, *L'ENERGÈTICA* 511 (els donats d'alta amb el procediment manual), *GENCAT* 2 |
| Dates | Alta 01/01/2014 o 01/01/2015 a la majoria, però 1.401 amb un valor erroni; baixa 31/12/2050 (2.587) o 31/12/2070 (1.482) |
| Coordenades | 3.978; una amb latitud 180 i 2 fora de Catalunya |
| Codi postal | Columna plena només a 874, però 2.681 adreces el porten dins el text |
| Nom | 261 noms repetits |

- 205 edificis no tenen cap subministrament: poden ser l'edifici d'algun CUPS que falta.
- **Aparellar per adreça no és fiable.** Les adreces d'Inergy són text lliure i les de GISCE tenen
  la via i el número separats. Amb el mateix codi postal i les paraules del nom de la via, provat
  amb els 4.219 CUPS que ja són a totes dues bandes, es troba només l'edifici correcte en un 27%
  dels casos, diversos (entre els quals el correcte) en un 14%, un d'erroni en un 11% i cap en un
  48%. Serveix per suggerir a mà (notebook `nb_inergy_export_comparison.py`), no per assignar
  automàticament.

#### Proposta per a la versió 1.1 (a validar amb negoci)

- **Edifici d'un CUPS**: un de nou per a cada CUPS (decidit el 22/12/2026; vegeu més amunt).
- **Tipologia**: segons el grup de client de la pòlissa a GISCE (`giscedata_polissa_category`) quan
  n'hi ha un d'evident (per exemple, *Departament d'Educació* → *Educació*, 647 pòlisses actives), i
  *Altres* per a la resta. Només 2.277 de les 5.356 pòlisses actives tenen grup, i molts són de
  producte (*Preu estable*, *PPA*).
- **Sector** *L'ENERGÈTICA* i **dates** 01/01/2014 – 31/12/2050, com el procediment manual.
- **Codi**: el CUPS de 20 caràcters (decidit el 22/12/2026). No col·lisiona amb els existents
  (`EQU_…`, `EQ_…` o numèrics).
- **Coordenades**: GISCE no en té (confirmat per negoci el 17/12/2026), i són un camp fonamental
  per al repartiment d'energia. S'obtenen del **Cadastre** (centre de la parcel·la) o, si no és
  possible, del **geocodificador de l'ICGC** (Generalitat) a partir de l'adreça de GISCE (vegeu
  [Geocodificació](#geocodificacio-implementada-el-18122026)). L'artefacte de l'alta ha de mostrar, per a cada edifici, el **text de
  cerca** i el **resultat obtingut**: el resultat no sempre coincidirà exactament amb l'adreça, i a
  vegades n'hi haurà més d'un. En aquests casos l'edifici **només es dona d'alta després d'una
  confirmació** humana. Com fer-ho està per dissenyar; una opció és suspendre el flow i demanar la
  confirmació amb un formulari de Prefect (`suspend_flow_run` amb `wait_for_input`), sense
  infraestructura nova. Al notebook de proves ja funciona així: una taula amb el text cercat i el
  resultat, un desplegable per triar el candidat dels casos no exactes i, sense coordenades
  confirmades, el CUPS no es dona d'alta.

## Comportament de l'API d'Inergy

Comprovat amb experiments a l'entorn `-dev` (notebook `nb_inergy_api.py`) el 04/12/2026, i amb
les proves dels flows del 14/12/2026. Especificació OpenAPI:
`https://sie-api-catalog-dev.inergy.online/swagger/v1/swagger.json` i
`https://timeseries-dev.inergy.online/swagger/v1/swagger.json`.

- **POST de consums amb `timezone=UTC`**: les dates han de dur el sufix `Z`; si no, HTTP 400
  *"All DateTimes must be in UTC format."*
- **Ingesta asíncrona, i no sempre fiable**: el 04/12 i el 16/12 les dades eren visibles pocs
  minuts després del POST. En canvi, tres pujades del 14/12 acceptades (HTTP 200 amb `true`) no
  s'han processat mai: dos dies després encara no hi eren. El 17/12 ha tornat a passar amb totes
  les pujades del dia, que es van processar l'endemà, amb més de 17 hores de retard (vegeu [Prova de l'alta de la versió 1.1](#prova-de-lalta-de-la-versio-11-a-dev-17122026)).
  El 16/12 el flow les va tornar a pujar
  automàticament, perquè la finestra de cada CUPS es calcula a partir de l'última dada que hi ha
  a Inergy, i aquesta vegada sí que hi van quedar. Una resposta `true` no garanteix, doncs, que les
  dades es desin; el disseny ho compensa sense cap estat propi. Pendent que Inergy n'expliqui el
  motiu.
- **Duplicats**: tornar a enviar un quart el **sobreescriu** (guanya l'últim).
- **Canvi d'hora**: enviant en UTC no es perd cap quart.
- **Etiquetatge**: Inergy etiqueta cada quart per l'**inici** del període.
- **Zona de la sèrie**: la fixa el contracte (Europe/Madrid als contractes reals); les lectures
  tornen `datetime` en aquesta zona i `datetime_UTC`.
- **`IsNet`**: les sèries de `-dev` tenen la propietat `IsNet: True`, tot i que les pugem amb
  `net=false`.
- **Llistat de contractes**: `GET /project/{id}/contracts` retorna els CUPS dels contractes; el
  detall (`/contract/{cups}`) no cal per aparellar.
- **Lectura**: màxim 1 any per crida a PT15M; l'agregat `P1D` serveix per trobar l'última dada.
- **Alta de contracte**: l'element ha d'existir al projecte; potències opcionals però, si n'hi ha,
  exactament 6; HTTP 409 si el CUPS ja existeix, **també si és en un altre projecte** al qual no
  tenim accés (`GET /contract/{cups}`, que cerca a tots els projectes, respon 403).
- **Alta d'edifici** (`POST /project/{id}/element`): obligatoris `idUse`, `startDate` i
  `idTypology`; accepta l'alta sense coordenades. Retorna `idElement`, `idUse` i `code`.
  `GET …/element/{idElement}` respon 404 per als edificis creats; cal llegir-los per codi
  (`GET …/element/code/{code}`). El `code` no és obligatori, però si no s'envia Inergy no en
  genera cap (provat el 22/12/2026: queda buit), i aleshores l'edifici només es pot trobar a la
  llista `GET …/elements`, que només retorna `idElement`, `code` i `idUse`. Per això el codi és
  el CUPS. La `description` enviada no surt al detall de l'edifici.
- **Latitud i longitud intercanviades** (18/12/2026): enviem `latitude` ≈ 41 i `longitude` ≈ 2, i
  tant `GET …/element/code/{code}` com el detall del contracte les retornen intercanviades, amb
  tots els decimals. No sabem si es desen així o només es llegeixen així; pendent d'Inergy. No
  tenim accés a la web de `-dev` per veure-ho; a producció, l'exportació d'elements de la web té
  la latitud ≈ 41, i comparar-la amb l'API quan hi tinguem accés ho aclarirà. No s'inverteixen al
  codi fins que ho aclareixin.
- **Catàlegs de `-dev`**: el projecte 1009 no és sectoritzat (`GET /sectors` respon HTTP 400), no
  té lots i les tipologies tenen noms en anglès (*Others*, *Building*). A producció hi ha sector
  *L'ENERGÈTICA*, lots i tipologies en català: aparellar-les pel nom pot dependre de l'idioma.
- **Camps nous a les respostes**: els models de les respostes ignoren els camps desconeguts,
  perquè un canvi de l'API no faci fallar els flows. Els models que enviem sí que els rebutgen.

## Operació

### En local

Amb el gateway de GISCE obert per a la IP pròpia, des de `verticals/teulada/` (aixeca també el
servidor Prefect local, i els secrets els posa fnox):

```bash
mise run local:aixeca-app-inergy-flows
```

Prova en sec, sense escriure res:

```bash
scripts/marimo-vscode edit app_inergy_flows/notebooks/nb_inergy_flows_dry_run.py
```

Mentre l'API de producció no funcioni, la comparació de CUPS es pot simular amb l'exportació de
subministraments del SIE (*Subministraments* → exportar, sense filtres), desada **fora del
repositori**. El notebook mostra els artefactes que publicaria `sync_contracts_flow` i, per
valorar què fer amb les diferències, classifica els CUPS només a Inergy (pòlissa donada de baixa o
no són a GISCE) i proposa l'edifici dels CUPS només a GISCE per parcel·la cadastral. Amb
l'exportació d'elements (opcional, també fora del repositori), hi afegeix un suggeriment
orientatiu per adreça i llista els edificis sense cap subministrament:

```bash
INERGY_EXPORT_PATH=/ruta/Subministrament.xlsx \
INERGY_ELEMENTS_PATH=/ruta/Elements_Edifici.xlsx \
    scripts/marimo-vscode edit app_inergy_flows/notebooks/nb_inergy_export_comparison.py
```

El notebook pren la columna *CUPS* de l'exportació, d'acord amb els
[supòsits](#aparellament-amb-inergy). Amb l'exportació del 15/12/2026 (i GISCE del 16/12): 4.605
contractes i 5.356 CUPS actius a GISCE; 4.219 a totes dues bandes (tots amb un sol contracte), 1.137
només a GISCE (545 amb referència cadastral) i 386 només a Inergy (79 sense pòlissa activa a GISCE
i 307 que no hi són).

La configuració no secreta és a `verticals/teulada/.env.local` (`INERGY_API__*`, `DB_HALL__*`) i les
contrasenyes, xifrades a `verticals/teulada/fnox.toml` (`INERGY_API__PASSWORD`, `DB_HALL__PASSWORD`).
`.env.local` apunta sempre a l'entorn `-dev` d'Inergy.

!!! note "Configuració de producció en local"

    Per a exploracions puntuals de **només lectura** contra la producció d'Inergy, la configuració
    va a `verticals/teulada/.env.inergy-prod.local`, amb els mateixos noms `INERGY_API__*`. El
    fitxer queda fora de Git (patró `.env.*-prod.local` del `.gitignore`) i no conté la
    contrasenya. Els flows i els notebooks no el llegeixen.

### A Edison (Dokploy)

Pendent del primer desplegament:

1. La imatge `ghcr.io/lenergetica/app-teulada-inergy-flows:dokploy` la construeix i publica el
   workflow `app-teulada-inergy-flows` en cada push a `main` o tag (també es pot llançar a mà).
2. Crear al Swarm els secrets `inergy_api_password_v1` i `hall_db_password_v1`
   (`prefect_auth_string_v1` ja existeix). Les comandes són a la capçalera de
   `compose.tera-dokploy.yml`.
3. Crear l'aplicació a Dokploy a partir de `infra/app_teulada_inergy_flows/compose.tera-dokploy.yml`.

### Executar i comprovar

1. A Prefect, executar el deployment `sync-contracts-flow/prod` (*Quick run*).
2. En acabar, s'executa sol `sync-consumptions-flow/prod`.
3. Revisar els artefactes: errors a zero, i la finestra i els punts de cada CUPS coherents amb la
   seva última dada a Inergy.
4. A *Concurrency*, comprovar que existeixen els límits `needs-inergy-api` (5) i
   `needs-hall-postgres` (2).

En local també es pot fer des de la línia d'ordres. El servidor Prefect local demana
l'autenticació de prova del `compose.local.yml` (`prefect:prefect`):

```bash
PREFECT_API_URL=http://host.docker.internal:4200/api PREFECT_API_AUTH_STRING=prefect:prefect \
    uv run prefect deployment run sync-contracts-flow/prod --watch
```

Prova local del 16/12/2026 contra l'entorn `-dev` d'Inergy: els dos flows acaben `Completed`. La
comparació troba 13 contractes a Inergy, 9 a totes dues bandes i 4 de prova només a Inergy. El de
consums puja 9 CUPS del 04/11 al 15/11 (10.368 punts reals, una crida per CUPS, cap error), i uns
minuts després Inergy ja retorna les dades fins al 15/11.

### Prova de l'alta de la versió 1.1 a dev (17/12/2026)

Amb el notebook `nb_inergy_create_sample_dev.py` es van donar d'alta a `-dev`, tal com ho faria la
versió 1.1, una mostra de 10 CUPS reals amb consum (4 de 2.0TD, 4 de 3.0TD i 2 de 6.1TD; la meitat
amb referència cadastral). Després es van executar els dos flows en local.

- **Alta: 9 de 10.** Edificis amb codi `PROVA_…`, tipologia *Others* i sense coordenades;
  contractes amb el CUPS de 20 caràcters, la tarifa d'accés i les potències de GISCE.
- **Validat**: l'alta d'edificis sense coordenades; la llista de contractes retorna el CUPS tal com
  s'ha creat (20 caràcters); la tarifa i les potències es desen tal com s'envien (a les 2.0TD, a les
  posicions 1 i 3); els contractes no tenen lot.
- **Un CUPS no es va poder donar d'alta**: HTTP 409 *"Contract already exists"*, però no és al
  projecte, i `GET /contract/{cups}` respon 403. Sembla que un CUPS només pot tenir contracte a un
  projecte de tot Inergy. El seu edifici (`idElement` 67348) es va crear i queda sense contracte:
  l'API no permet esborrar.
- **Flows**: tots dos `Completed`. 18 CUPS a totes dues bandes (9 d'abans i 9 de nous); càrrega
  inicial del 17/05 al 16/11 de 8 CUPS nous (6 crides cadascun; un altre no tenia consum en la
  finestra) i el 16/11 dels 9 d'abans: 142.208 punts, 57 crides, cap error.
- **Ingesta**: ni 35 minuts després ni l'endemà a les 08:20 UTC no era visible cap de les pujades
  del dia. Es van processar entre les 08:20 i les 09:22 UTC del 18/12 (vegeu la segona ronda).

**Segona ronda (18/12/2026)**, amb 10 CUPS nous (`SAMPLE_ROUND = 2` al notebook):

- **Alta: 6 de 10.** Els altres 4 van respondre HTTP 409 *"Contract already exists"*. Els 5 CUPS
  que han donat 409 en les dues rondes són tots a l'exportació de producció del projecte 4 (com 8
  dels 15 que s'han creat): sembla que `-dev` té una part dels subministraments de producció en un
  altre projecte, i que un CUPS no pot ser a dos projectes. Com que el notebook crea l'edifici abans
  que el contracte, a `-dev` hi queden 5 edificis `PROVA_…` sense contracte; a la versió 1.1 cal
  evitar-ho.
- **Flows**: 24 CUPS a totes dues bandes; 249.080 punts en 93 crides, cap error.
- **Ingesta**: 5 minuts després totes les dades eren visibles: els 14 contractes creats per API amb
  consum tenen els 6 mesos, i els 9 d'abans, fins al 17/11. Els de la primera ronda tenen dades des
  del 17/05, un dia que només es va pujar el 17/12: aquelles pujades es van processar tard, no es
  van perdre.
- **Conclusió**: el cicle complet funciona amb contractes creats per API, sense lot ni factura
  fictícia. La ingesta d'Inergy de vegades s'endarrereix hores.

**Tercera ronda (18/12/2026)**, amb coordenades (`SAMPLE_ROUND = 3`):

- **Coordenades**: 9 de 10 exactes (5 del Cadastre i 4 de l'ICGC); el desè no es va trobar i no
  es va donar d'alta.
- **Alta: 7 contractes** (183739–183745). Dos més van donar 409 i els seus edificis (67366 i
  67367) queden sense contracte: en total n'hi ha 7 a `-dev`.
- **Validat**: la tarifa i les potències, com a les rondes anteriors, i que les coordenades es
  desen amb tota la precisió.
- **Inergy retorna la latitud i la longitud intercanviades** (vegeu
  [Comportament de l'API d'Inergy](#comportament-de-lapi-dinergy)).
- No es van executar els flows: la pujada de consums ja estava validada.

- **No validat**: el supòsit 1 (sense accés al web de `-dev`), el sector, les tipologies i els lots
  de producció, i l'efecte en el repartiment.

Els deployments anteriors al canvi de noms (`cups-compare-and-create/prod` i
`consumption-upload-by-window/prod`) s'han d'esborrar a mà de Prefect.

Per activar el calendari, definir `INERGY_FLOWS_CRON` a l'entorn del servei i tornar-lo a desplegar.

## Decisions provisionals i preguntes obertes

A revisar amb negoci (Martí):

- Per a la versió 1.1: quan cal fer servir les variants *A* i *VE* de la tarifa, la data d'inici
  del contracte, els camps dels edificis (nom, codi, tipologia) i el criteri per triar l'edifici.
  La tarifa i les potències de GISCE ja estan confirmades (17/12/2026), i que GISCE no té
  coordenades; l'ús *Building* és un supòsit (21/12/2026).
- Origen dels CUPS: `public` (pòlisses actives a GISCE), la vista `develrw.inventari_cups` o la
  taula `develrw.polisses_resum_dashboard`; si hi han d'anar les pòlisses en esborrany, i què fer
  amb els contractes de pòlisses donades de baixa.
- La correcció dels 15 minuts.
- A quin contracte s'han de pujar els consums d'un CUPS amb diversos contractes a Inergy.

Resoltes amb negoci el 21/12/2026: 6 mesos d'històric inicial, execució setmanal (diumenge a les
03:00) amb un mes de marge, i els contractes de prova que no són a GISCE (proves internes, es
mantenen). Que no calgui reenviar les correccions posteriors és un supòsit.

Pendents d'Inergy:

- Retard de la ingesta, pujades acceptades que no s'han processat mai (14/12/2026) i com saber si
  una pujada s'ha processat o s'ha descartat.
- Significat de la resposta `true`/`false` del POST de consums.
- Endpoint per obtenir l'última data amb consum de tots els contractes en una sola crida (ara és
  una lectura per contracte).
- Zona horària de les sèries i per què `datetime_UTC` surt desplaçat.
- Significat de `net` (i per què les sèries surten amb `IsNet: True`).
- Format esperat del CUPS (20 o 22 caràcters) en donar d'alta contractes.
- Quin camp del web (*Subministrament* o *CUPS*) correspon al `cups` de l'API (vegeu els
  [supòsits](#aparellament-amb-inergy)).
- Límit de punts per crida i de crides simultànies.
- Per a la versió 1.1: com s'informen les potències de les 2.0TD (períodes de potència 1 i 3).
- Per a la versió 1.1: si un CUPS només pot tenir contracte a un projecte (HTTP 409 en donar
  d'alta un CUPS que no és al projecte) i què cal fer-ne.
- Per a la versió 1.1: amb quina precisió necessita el repartiment les coordenades dels edificis
  (segons negoci, són un camp fonamental; l'API les accepta buides), i si l'afecta que un edifici
  real amb diversos CUPS sigui a Inergy diversos elements (un per CUPS).
- Per a la versió 1.1: per què l'API retorna la latitud i la longitud intercanviades, i en quin
  ordre les fa servir el repartiment.
- Per a la versió 1.2: confirmar que la tarifa i les potències no afecten el repartiment (segons
  negoci, probablement no), i quina data d'efecte cal posar en actualitzar-les.
- Producció (14/12/2026): el login a `https://sie-auth.inergy.online` funciona, però el catàleg
  no respon (`gencat-api-catalog` dona HTTP 500 a tot; `sie-api-catalog` rebutja l'audiència del
  token) i l'API de sèries dona 403 a tots els CUPS actius provats. Cal saber l'URL correcte del
  catàleg i si el projecte 4 té contractes, i amb quin codi.
