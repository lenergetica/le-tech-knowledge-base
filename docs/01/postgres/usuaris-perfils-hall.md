---
title: "Usuaris i perfils PostgreSQL a HALL"
author: "Jose Antonio Arias"
reviewed_by: "Jose Antonio Arias"
owner: "Equip de Tecnologia de L'Energètica"
status: "active"
version: "1.1"
creation_date: "2026-11-17"
review_date: "2026-12-22"
review_after_months: 60
tags:
  - "postgresql"
  - "hall"
  - "permisos"
  - "postgres_fdw"
references:
  - "https://www.postgresql.org/docs/15/role-membership.html"
  - "https://www.postgresql.org/docs/15/sql-alterrole.html"
  - "https://www.postgresql.org/docs/15/sql-set-role.html"
  - "https://www.postgresql.org/docs/15/sql-alterdefaultprivileges.html"
  - "https://www.postgresql.org/docs/15/sql-createusermapping.html"
  - "https://www.postgresql.org/docs/15/sql-alterusermapping.html"
  - "https://www.postgresql.org/docs/15/view-pg-user-mappings.html"
  - "https://www.postgresql.org/docs/15/catalog-pg-db-role-setting.html"
  - "https://www.postgresql.org/docs/15/monitoring-stats.html#MONITORING-PG-STAT-ACTIVITY-VIEW"
  - "https://docs.sqlalchemy.org/en/20/core/engines.html#creating-urls-programmatically"
  - "https://dbcode.io/docs/connections/security"
---

# Usuaris i perfils de BD a HALL

L'accés a la BD `energetica` de GISCE s'ha de fer a través de **HALL** amb un
compte personal o de servei. L'esquema `develrw` conté les dades locals de treball;
`public` exposa les taules de PRO mitjançant FDW, amb permisos de lectura.

Aquesta pàgina descriu la configuració aplicada. Per donar d'alta un compte o
consultar quins comptes i sessions hi ha, vegeu les
[receptes habituals](usuaris-perfils-hall-annex.md#receptes-habituals) de
l'annex operatiu, que també recull la verificació, la rotació i la recuperació.

## Connexió

Per connectar-se a la BD de HALL els usuaris han d'utilitzar el seu propi login a les eines SQL i als scripts que executen localment.

???info "Configuració DBCode"
    Per configurar DBCode, es pot duplicar una connexió de
    HALL ja validada i canviar-ne l'usuari i la contrasenya, conservant la ruta
    de connexió o túnel corresponent.

| Paràmetre | Des de fora | Des de dintre |
|---|---|---|
| Servidor | gw.lenergetica.gisce.cloud | `192.168.24.2`, localhost |
| Port | `5444` | `5432` |
| Base de dades | `energetica` | `energetica` |
| Usuari personal | Cadascú el seu | Cadascú el seu |
| Contrasenya | Individual, a KeePass i facilitada per canal separat | Ídem |

!!!warning "Orígens permesos per accés"
    Al `pg_hba.conf` s'han definit unes regles d'autenticació que autoritzen els membres dels perfils `develrw_admin` i `develrw_dades` (veure següent apartat), des dels orígens següents: `172.18.0.1` (passarel·la `docker_gwbridge` de HALL) i `10.46.0.6`.
    Per a Power BI, el perfil `develrw_lectura` està autoritzat des de `192.168.24.7/32`. L'accés des d'altres orígens requereix revisar-ne `pg_hba.conf`.

## Perfils de grup

A la BD de HALL hem creat tres perfils `NOLOGIN`: `develrw_admin`, `develrw_dades` i `develrw_lectura` amb els següents permisos:

???info "Rols `LOGIN` ![Rol individual](../../images/dbcode/rol-individual.svg) i `NOLOGIN` ![Rol de grup](../../images/dbcode/rol-grup.svg)"
    ![Rol de grup](../../images/dbcode/rol-grup.svg) indica un perfil `NOLOGIN`, que agrupa permisos i no inicia connexions. ![Rol individual](../../images/dbcode/rol-individual.svg) indica un compte `LOGIN`, personal o de servei; a PostgreSQL tots aquests elements són rols.

| Permís | ![Rol de grup](../../images/dbcode/rol-grup.svg) `develrw_admin` | ![Rol de grup](../../images/dbcode/rol-grup.svg) `develrw_dades` | ![Rol de grup](../../images/dbcode/rol-grup.svg) `develrw_lectura` |
|---|---|---|---|
| SELECT a develrw | Sí | Sí | Sí |
| INSERT, UPDATE, DELETE a develrw | Sí | Sí | No |
| TRUNCATE a develrw | Sí | No | No |
| Crear, modificar i eliminar objectes de develrw | Sí | No | No |
| Consultar public de PRO via FDW | Sí | Sí | Sí |
| Escriure a public de PRO | No | No | No |

Sobre aquests perfils:

- `develrw_admin` hereta els rols `energetica` i `develrw_dades`. Pot gestionar els objectes propietat d'`energetica`, inclòs eliminar-los i concedir-hi permisos. No és superusuari de PostgreSQL ni rep `CREATEROLE` o `CREATEDB` (atributs que `energetica` no té).
- `develrw_dades` té els permisos sobre dades i `USAGE, SELECT` sobre les seqüències.
- Els objectes nous creats per `energetica` a `develrw` concedeixen automàticament SELECT, INSERT, UPDATE i DELETE a `develrw_dades`, i l'ús i lectura de seqüències.
- `develrw_lectura` té `CONNECT` a la BD, `USAGE` als esquemes `develrw` i `public`, SELECT a les taules i vistes existents i `USAGE` al servidor FDW `energetica_pro`. No hereta `develrw_dades` ni `energetica`.
- Els objectes nous creats per `energetica` a `develrw` també concedeixen SELECT a `develrw_lectura`.
- El reconciliador importa les foreign tables de `public` amb el rol actiu `energetica`, que n’ha de ser el propietari. Cal configurar els permisos per defecte de **`energetica` a `public`** perquè els tres perfils conservin SELECT en les noves importacions. Els permisos per defecte històrics de `postgres` no cobreixen aquest creador; vegeu la [revisió de propietat i permisos](usuaris-perfils-hall-annex.md#propietat-i-reconciliacio-de-les-foreign-tables).
- Les funcions i els procediments conserven els seus permisos existents; no s'hi han afegit restriccions. També es mantenen les regles pròpies de les vistes, els triggers i les eventuals polítiques de files.

## Comptes personals

Hi ha **11 comptes personals**: 6 de tipus `develrw_admin` i 5 de tipus `develrw_dades`.

!!!warning "Atenció"
    Les credencials són individuals i no s'han de compartir entre persones.

| Compte de connexió | Perfil assignat |
|---|---|
| ![Rol individual](../../images/dbcode/rol-individual.svg) `miquelllover` | ![Rol de grup](../../images/dbcode/rol-grup.svg) `develrw_admin` |
| ![Rol individual](../../images/dbcode/rol-individual.svg) `guillemmarpons` | ![Rol de grup](../../images/dbcode/rol-grup.svg) `develrw_admin` |
| ![Rol individual](../../images/dbcode/rol-individual.svg) `joansegura` | ![Rol de grup](../../images/dbcode/rol-grup.svg) `develrw_admin` |
| ![Rol individual](../../images/dbcode/rol-individual.svg) `joseantonioarias` | ![Rol de grup](../../images/dbcode/rol-grup.svg) `develrw_admin` |
| ![Rol individual](../../images/dbcode/rol-individual.svg) `juliaperona` | ![Rol de grup](../../images/dbcode/rol-grup.svg) `develrw_admin` |
| ![Rol individual](../../images/dbcode/rol-individual.svg) `lauramari` | ![Rol de grup](../../images/dbcode/rol-grup.svg) `develrw_admin` |
| ![Rol individual](../../images/dbcode/rol-individual.svg) `randanajjari` | ![Rol de grup](../../images/dbcode/rol-grup.svg) `develrw_dades` |
| ![Rol individual](../../images/dbcode/rol-individual.svg) `martigarcia` | ![Rol de grup](../../images/dbcode/rol-grup.svg) `develrw_dades` |
| ![Rol individual](../../images/dbcode/rol-individual.svg) `marcnunez` | ![Rol de grup](../../images/dbcode/rol-grup.svg) `develrw_dades` |
| ![Rol individual](../../images/dbcode/rol-individual.svg) `blancaperez` | ![Rol de grup](../../images/dbcode/rol-grup.svg) `develrw_dades` |
| ![Rol individual](../../images/dbcode/rol-individual.svg) `paulaferrate` | ![Rol de grup](../../images/dbcode/rol-grup.svg) `develrw_dades` |


## Comptes de servei

Els comptes de servei s'utilitzen per executar processos automàtics (scripts ETL) o connectar aplicacions com Power BI, i són independents de les persones responsables.

!!!info "Comptes amb perfil `develrw_admin`"
    Els scripts
    actuals creen o recreen taules, gestionen hipertaules o refresquen vistes
    materialitzades. La justificació per repositori és a l'annex.

| Compte de connexió | Ús | Perfil |
|---|---|---|
| ![Rol individual](../../images/dbcode/rol-individual.svg) `svc_energetica_etl` | Scripts programats d'energetica_etl | ![Rol de grup](../../images/dbcode/rol-grup.svg) `develrw_admin` |
| ![Rol individual](../../images/dbcode/rol-individual.svg) `svc_comercialitzacio` | Scripts programats de comercialitzacio | ![Rol de grup](../../images/dbcode/rol-grup.svg) `develrw_admin` |
| ![Rol individual](../../images/dbcode/rol-individual.svg) `svc_powerbi` | Bridge ODBC de Power BI a OMIE | ![Rol de grup](../../images/dbcode/rol-grup.svg) `develrw_lectura` |


### Power BI

Hi ha dos escenaris de connexió a HALL:

| Escenari | Compte de connexió | Permisos |
|---|---|---|
| Bridge ODBC instal·lat a la màquina OMIE per connectar Power BI | `svc_powerbi` | Perfil `develrw_lectura` |
| Power BI Desktop executat per una persona | El seu compte personal | Els del perfil que té assignat |

Al bridge ODBC d'OMIE s'han substituït les credencials d'`energetica` per les de
`svc_powerbi`, amb la contrasenya gestionada a KeePass. Es connecta a HALL
(`192.168.24.2:5432`), BD `energetica`. El **19/11/2026** l'usuari ha confirmat
que Power BI funciona amb aquest compte.

A Power BI Desktop, cadascú ha d'utilitzar el seu usuari personal, tal com fa
amb les eines SQL o els scripts locals. El compte `svc_powerbi` és per al
bridge compartit d'OMIE. Utilitzar Power BI Desktop no canvia els permisos del
compte personal: conserva el perfil `develrw_admin` o `develrw_dades` que té
assignat; no passa automàticament a només lectura.

El compte conserva `session_user = current_user = svc_powerbi`: no activa
`energetica`. Hereta els permisos de lectura de `develrw_lectura` i disposa d'un
mapping propi a `energetica_pro`, amb la mateixa identitat remota `energetica`
que els altres mappings.

La regla afegida a `pg_hba.conf`, necessària per permetre la connexió des de
l'origen observat, és:

```text
host        energetica   +develrw_lectura               192.168.24.7/32  scram-sha-256
```

Aquesta regla autoritza els membres del perfil des de l'origen observat
`192.168.24.7`; els permisos sobre objectes els determina el rol. Si el bridge
o altres connexions de Power BI es connecten des d'un altre origen, cal revisar
la regla corresponent. Les connexions personals de Power BI Desktop utilitzen
les regles dels seus perfils. La confirmació de funcionament no inclou una
validació específica de les actualitzacions programades de Power BI.


## Per què els administradors actuen com a `energetica`

### El problema: el propietari és qui crea l'objecte

A PostgreSQL, quan es crea una taula, una vista o una seqüència, el seu
propietari és el **rol actiu** (`current_user`) en aquell moment. La propietat
determina tres coses que afecten el treball diari a `develrw`:

1. **Qui el pot gestionar.** Només el propietari (o un membre del rol
   propietari) pot fer `ALTER`, `DROP`, `REFRESH MATERIALIZED VIEW`,
   `create_hypertable` o concedir-hi permisos. Ser administrador no és
   suficient si l'objecte pertany a un altre login.
2. **Quins permisos reben els altres perfils.** Els permisos per defecte
   (`ALTER DEFAULT PRIVILEGES FOR ROLE energetica`) només s'apliquen als
   objectes que crea `energetica`. Si els crea un altre rol, `develrw_dades` i
   `develrw_lectura` no hi tenen accés.
3. **Quin mapping FDW s'utilitza.** Per consultar `public` de PRO, PostgreSQL
   busca el mapping del rol actiu. Els administradors no en tenen de propi:
   utilitzen el d'`energetica`.

Exemple del que passaria si `juliaperona` treballés amb el seu propi rol i
creés `develrw.informe`: la taula seria seva, `joansegura` no la podria
modificar ni eliminar, els usuaris de dades no la podrien llegir ni escriure
i la mateixa `juliaperona` no podria consultar les foreign tables de `public`.

### La solució: propietari compartit i rol actiu automàtic

El rol ![Rol individual](../../images/dbcode/rol-individual.svg) `energetica`
es manté com a **propietari compartit** de `develrw` i dels seus objectes.
Conserva `LOGIN`, però no se'n dona la contrasenya: ningú s'hi connecta
directament. Els administradors l'utilitzen en dos passos:

- **Herència**: `develrw_admin` és membre d'`energetica`, de manera que els
  administradors poden gestionar tots els objectes que en són propietat.
- **Rol actiu automàtic**: en connectar-se a la BD `energetica`, PostgreSQL
  executa per ells `SET ROLE energetica`. Així, el que creïn també és propietat
  d'`energetica`, i rep els permisos per defecte dels perfils.

```mermaid
flowchart LR
    L["juliaperona<br/>(login personal)"] -- membre de --> A["develrw_admin"]
    A -- membre de --> E["energetica<br/>(propietari compartit)"]
    L -. "SET ROLE automàtic<br/>en connectar" .-> E
    E -- crea --> O["develrw.informe<br/>propietari: energetica"]
    O -- "permisos per defecte" --> D["develrw_dades<br/>develrw_lectura"]
    E -- usa --> M["mapping energetica_pro"]
```

El rol actiu automàtic es configura **per a cada login administrador**,
incloent-hi els comptes de servei amb aquest perfil, i només per a la BD
`energetica`. No s'hereta del grup: un administrador nou el necessita
explícitament. L'[script d'alta](usuaris-perfils-hall-annex.md#alta-dun-compte-personal-o-de-servei)
ho fa automàticament. La comanda equivalent és:

```SQL
ALTER ROLE juliaperona IN DATABASE energetica
SET ROLE = 'energetica';
```

Els scripts no han d'executar cap `SET ROLE`: ja arriben amb el rol actiu correcte.
El reconciliador requereix que `energetica` també sigui propietari de les
foreign tables de `public`; no cal que ho sigui del servidor FDW ni de l'esquema `public`.

### Efecte segons el compte

| Connexió iniciada com a | session_user | current_user | Propietari dels objectes nous |
|---|---|---|---|
| juliaperona | juliaperona | energetica | energetica |
| svc_energetica_etl | svc_energetica_etl | energetica | energetica |
| randanajjari | randanajjari | randanajjari | No té permís de creació a develrw |
| svc_powerbi | svc_powerbi | svc_powerbi | No té permís de creació a develrw |

Els comptes dels perfils `develrw_dades` i `develrw_lectura` no tenen aquesta
activació: treballen amb el seu login, amb els permisos heretats del perfil i
amb un mapping FDW propi.

Per comprovar-ho en una connexió:

```sql
SELECT session_user, current_user;
-- Administrador esperat: juliaperona | energetica
```

L'[inventari de comptes](usuaris-perfils-hall-annex.md#inventari-de-comptes-i-sessions)
mostra el rol actiu de tots els logins i avisa de les configuracions incoherents.

### Identificació de qui fa cada acció

Tot i actuar com a `energetica`, la identitat autenticada es conserva a
`session_user` i a la columna `usename` de `pg_stat_activity`: es pot saber
qui ha llançat una consulta en execució. `current_user` és el rol amb què es
comproven els permisos. Un historial complet requereix logs o auditoria
configurats; aquesta configuració de rols no activa una auditoria automàtica.

### Casos particulars

- **`SET ROLE NONE`**: si un administrador l'executa expressament, actua amb el
  seu login; els objectes que creï li pertanyeran i no podrà consultar les
  foreign tables. `RESET ROLE` recupera `energetica`.
- **Objectes antics**: la propietat dels objectes que ja pertanyien a un altre
  compte no es modifica automàticament.
- **Canvi de perfil**: per passar un administrador al perfil de dades cal
  retirar també el rol actiu per defecte; altrament el login falla. Vegeu
  l'[annex](usuaris-perfils-hall-annex.md#canvi-dun-perfil-administrador-al-perfil-de-dades).

## Selecció automàtica de credencials als scripts programats a crontab

### config.yml

Es manté `/home/energetica/config.yml` com a **únic fitxer de configuració**.

!!!info "KeePass"
    Les contrasenyes són al fitxer privat i a KeePass.

| Clau | Usuari | Destinació i ús |
|---|---|---|
| ~~postgresql_hall~~ | ~~energetica~~ | ~~HALL; compatibilitat amb execucions sense selecció~~ |
| postgresql_hall_etl | svc_energetica_etl | HALL; processos d'ETL |
| postgresql_hall_comercialitzacio | svc_comercialitzacio | HALL; processos de Comercialització |
| postgresql_prod_public_ro | energetica | PRO; lectura de catàlegs per a l'script `check_public_foreign_tables_hall.py` |

### run_cron_job.sh

El wrapper operatiu és **`/home/energetica/run_cron_job.sh`**. En la revisió
del 23/11/2026 és una còpia del fitxer del repositori
`/home/energetica/projectes/energetica_etl/run_cron_job.sh`; cal mantenir-los
sincronitzats en desplegar canvis.

Identifica la ruta del repositori dins de la comanda que rep i exporta
`POSTGRESQL_HALL_CONNECTION`:

| Ruta de la comanda | Valor seleccionat |
|---|---|
| /home/energetica/projectes/energetica_etl/ | postgresql_hall_etl |
| /home/energetica/projectes/comercialitzacio/ | postgresql_hall_comercialitzacio |

### config_lenergetica.py

`/home/energetica/projectes/energetica_utils/config_lenergetica.py` carrega el
YAML de `CONFIG_FILE`. Si rep `POSTGRESQL_HALL_CONNECTION`, presenta el bloc
seleccionat com a `config['postgresql_hall']` en memòria. Per això els
scripts continuen demanant la mateixa clau i reben el compte del seu repositori.
Una selecció inexistent o que no sigui un bloc de configuració produeix error.

!!!info
    Sense variable de selecció, es conserva la connexió original. Això també
    s'aplica a execucions manuals que no passin pel wrapper: no es converteixen
    automàticament en execucions amb compte de servei. La selecció per ruta és una
    convenció operativa, no una restricció de seguretat.

!!!note "sql_functions.py"
    El helper `/home/energetica/projectes/energetica_utils/sql_functions.py` crea
    les URLs amb `sqlalchemy.engine.URL.create()`. Això permet usar les contrasenyes
    de KeePass amb caràcters especials sense codificar-les manualment.
    L'opció `search_path` incorpora el valor real de `schema`, habitualment
    `develrw` o `public`. Els canvis són al helper compartit i no requereixen
    editar cada script.

## Accés a l'esquema public de PRO

Un cop completada la migració de l'esquema `develrw` des de PRO cap a HALL, a PRO només queda accessible l'esquema `public`. Però **els scripts ETL no poden accedir directament a la base de dades de PRO, sinó que ho han de fer a través de les *foreign tables* definides a la BD de HALL**. L'excepció és `check_public_foreign_tables_hall.py` (vegeu [check_public_foreign_tables_hall.py](#check_public_foreign_tables_hallpy)).

!!!note "servidor FDW **`energetica_pro`**"
    La connexió a les taules i vistes de PRO es fa a través del servidor FDW **`energetica_pro`**, que apunta a `192.168.24.3:5432`, BD `energetica`.

El compte remot és `energetica` i té permisos només de lectura de les taules i vistes de `public`. Hi ha **7 mappings** que utilitzen aquesta identitat remota:

- El mapping local d'`energetica`, utilitzat pels administradors i serveis
  amb perfil `develrw_admin` quan aquest és el seu rol actiu.
- Els mappings personals de `randanajjari`, `martigarcia`, `marcnunez`,
  `blancaperez` i `paulaferrate`, utilitzats pel perfil de `develrw_dades`.
- El mapping de `svc_powerbi`, utilitzat amb el perfil `develrw_lectura`.

## check_public_foreign_tables_hall.py

L'excepció d'accés directe a PRO és
`energetica_etl/develrw/check_public_foreign_tables_hall.py`, que utilitza explícitament la connexió `postgresql_prod_public_ro` per revisar els
catàlegs de PRO i comparar-los amb les `foreign tables` de HALL.

La connexió de servei s’autentica com a `svc_energetica_etl` i ha d’actuar com a
`energetica`. El procés comprova la BD, la propietat de totes les foreign tables
gestionades, els permisos de creació i el mapping abans de reconciliar.
Afegeix i elimina foreign tables, corregeix mapatges i columnes, i reimporta una
taula si cal per reproduir l’ordre de columnes de PRO. Ho fa en una transacció
amb verificació final i sense `CASCADE`; una dependència que impedeixi el canvi
provoca rollback.

El resultat és `OK` (codi `0`) tant si no hi ha diferències com si s’han
corregit, verificat i confirmat. Només en aquest segon cas el log conté
`INFO: FDW sincronitzat;`. Si no es pot completar, el resultat és `FAIL`
(codi no zero). `INFO` és el nivell del missatge, no un prefix de fitxer.

El comportament acordat del monitor d’Edison omet el bloc FDW quan no hi ha canvis,
mostra **FDW sincronitzat** quan hi ha correccions confirmades i
**FDW no s’ha pogut sincronitzar** quan falla aquesta tasca. Vegeu les
[instruccions del monitor](usuaris-perfils-hall-annex.md#actualitzacio-manual-del-monitor-de-correu-a-edison).
Els requisits i les consultes de verificació són a l’[annex operatiu](usuaris-perfils-hall-annex.md#propietat-i-reconciliacio-de-les-foreign-tables).

!!! warning "Propietat local i lectura remota"
    `energetica` i els administradors que l’hereten poden modificar les definicions
    locals de les foreign tables i concedir-hi permisos. Els REVOKE sobre el
    propietari no eliminen aquesta capacitat. La lectura de PRO requereix mantenir
    els permisos remots de només lectura; la propietat local no és una barrera
    contra l’escriptura remota si el compte del mapping hi té permisos.

!!! warning "Límit acceptat: la rotació no força l'accés exclusiu via FDW"
    Els usuaris autoritzats poden consultar les credencials dels mappings que
    utilitzen; també poden llegir la secció de PRO si tenen accés al YAML
    compartit. La rotació retira la credencial antiga, però PostgreSQL no
    distingeix quin fitxer Python inicia una connexió. Qui obtingui la credencial
    nova pot reutilitzar-la des d'un origen permès per les regles d'accés.
    Limitar l'origen a HALL tampoc no distingeix FDW d'altres processos del host.

## Annexos i material de referència

- [Annex operatiu: comandes, verificacions, anàlisi i recuperació](usuaris-perfils-hall-annex.md).
- [Restauració de develrw de PRO a HALL](restaurar-develrw-a-Hall.md).
- [Configuració FDW](configurar-postgres_fdw.md).
