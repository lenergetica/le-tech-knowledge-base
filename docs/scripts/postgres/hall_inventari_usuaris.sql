-- Inventari de comptes i sessions de la BD energetica de HALL. Només lectura.
-- Executar amb psql connectat a energetica, preferiblement com a postgres:
--
--   psql -X -U postgres -d energetica -f hall_inventari_usuaris.sql
--
-- Un compte sense permisos de monitoratge veu les sessions alienes però no
-- en veu l'origen ni el text de les consultes.
-- No mostra les opcions dels mappings FDW (contenen credencials).

\set ON_ERROR_STOP on
\set QUIET on
\pset null '-'
\set QUIET off

\echo '== Comptes de connexió i perfils =='
WITH perfils AS (
    SELECT unnest(ARRAY['develrw_admin', 'develrw_dades', 'develrw_lectura']) AS perfil
),
comptes AS (
    SELECT r.oid, r.rolname, r.rolcanlogin, r.rolsuper, r.rolvaliduntil,
           -- Perfil efectiu: admin inclou dades. Un superusuari és membre de tot.
           CASE
               WHEN r.rolsuper THEN NULL
               WHEN pg_has_role(r.oid, 'develrw_admin', 'MEMBER') THEN 'develrw_admin'
               WHEN pg_has_role(r.oid, 'develrw_dades', 'MEMBER') THEN 'develrw_dades'
               WHEN pg_has_role(r.oid, 'develrw_lectura', 'MEMBER') THEN 'develrw_lectura'
           END AS perfil,
           (SELECT string_agg(g.rolname, ', ' ORDER BY g.rolname)
            FROM pg_auth_members AS am
            JOIN pg_roles AS g ON g.oid = am.roleid
            WHERE am.member = r.oid) AS rols_directes,
           (SELECT substr(c, length('role=') + 1)
            FROM pg_db_role_setting AS s
            CROSS JOIN LATERAL unnest(s.setconfig) AS c
            WHERE s.setrole = r.oid
              AND s.setdatabase IN (0, (SELECT oid FROM pg_database
                                        WHERE datname = current_database()))
              AND c LIKE 'role=%'
            ORDER BY s.setdatabase DESC
            LIMIT 1) AS rol_actiu_defecte,
           EXISTS (SELECT 1 FROM pg_user_mappings AS um
                   WHERE um.srvname = 'energetica_pro'
                     AND um.usename = r.rolname) AS mapping_propi,
           (SELECT count(*) FROM pg_stat_activity AS a
            WHERE a.usesysid = r.oid
              AND a.datname = current_database()) AS sessions
    FROM pg_roles AS r
    WHERE r.rolname !~ '^pg_'
      AND r.rolname NOT IN (SELECT perfil FROM perfils)
      AND (r.rolcanlogin
           OR EXISTS (SELECT 1 FROM pg_auth_members AS am
                      JOIN pg_roles AS g ON g.oid = am.roleid
                      WHERE am.member = r.oid
                        AND g.rolname IN (SELECT perfil FROM perfils)))
)
SELECT c.rolname AS compte,
       coalesce(c.perfil, '(cap)') AS perfil,
       c.rols_directes,
       c.rolcanlogin AS pot_connectar,
       coalesce(c.rol_actiu_defecte, c.rolname) AS rol_actiu,
       CASE
           WHEN coalesce(c.rol_actiu_defecte, c.rolname) = 'energetica'
               THEN EXISTS (SELECT 1 FROM pg_user_mappings AS um
                            WHERE um.srvname = 'energetica_pro'
                              AND um.usename = 'energetica')
           ELSE c.mapping_propi
       END AS mapping_fdw,
       c.rolvaliduntil AS caduca,
       c.sessions,
       concat_ws('; ',
           CASE WHEN c.rolsuper THEN 'superusuari' END,
           CASE WHEN c.rolname = 'energetica' THEN 'propietari compartit; no es dona la contrasenya' END,
           CASE WHEN c.perfil IS NULL AND NOT c.rolsuper AND c.rolname <> 'energetica'
                THEN 'sense perfil' END,
           CASE WHEN NOT c.rolcanlogin THEN 'NOLOGIN: compte desactivat' END,
           CASE WHEN c.perfil = 'develrw_admin'
                     AND c.rol_actiu_defecte IS DISTINCT FROM 'energetica'
                THEN 'admin sense rol actiu energetica' END,
           CASE WHEN c.rol_actiu_defecte IS NOT NULL
                     AND NOT pg_has_role(c.oid, c.rol_actiu_defecte, 'MEMBER')
                THEN 'rol actiu sense membresia: el login fallarà' END,
           CASE WHEN c.perfil IN ('develrw_dades', 'develrw_lectura') AND NOT c.mapping_propi
                THEN 'sense mapping propi a energetica_pro' END,
           CASE WHEN c.rolvaliduntil < now() THEN 'contrasenya caducada' END
       ) AS observacions
FROM comptes AS c
ORDER BY CASE c.perfil WHEN 'develrw_admin' THEN 1 WHEN 'develrw_dades' THEN 2
                       WHEN 'develrw_lectura' THEN 3 ELSE 4 END,
         c.rolname;

\echo '== Sessions connectades ara a la BD =='
SELECT a.usename AS compte,
       a.client_addr AS origen,
       a.application_name AS aplicacio,
       a.state AS estat,
       count(*) AS sessions,
       date_trunc('second', min(a.backend_start)) AS primera_connexio,
       date_trunc('second', max(coalesce(a.state_change, a.backend_start))) AS darrer_canvi
FROM pg_stat_activity AS a
WHERE a.datname = current_database()
  AND a.backend_type = 'client backend'
  AND a.pid <> pg_backend_pid()
GROUP BY a.usename, a.client_addr, a.application_name, a.state
ORDER BY a.usename, a.client_addr, a.application_name, a.state;
