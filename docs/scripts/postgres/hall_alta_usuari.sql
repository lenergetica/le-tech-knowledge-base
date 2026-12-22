-- Alta d'un compte personal o de servei a HALL amb un dels tres perfils.
-- Executar com a postgres (superusuari) a la BD energetica de HALL:
--
--   psql -X -U postgres -d energetica \
--        -v usuari=nom_compte -v perfil=develrw_dades -f hall_alta_usuari.sql
--
-- o, si PostgreSQL és en un contenidor, passant el fitxer per entrada estàndard:
--
--   docker exec -i <contenidor> psql -X -U postgres -d energetica \
--        -v usuari=nom_compte -v perfil=develrw_dades < hall_alta_usuari.sql
--
-- Perfils admesos: develrw_admin | develrw_dades | develrw_lectura.
-- - develrw_admin: rol actiu per defecte energetica; usa el mapping d'energetica.
-- - develrw_dades i develrw_lectura: mapping propi a energetica_pro, copiat del
--   d'energetica sense mostrar-ne les opcions.
--
-- El compte es crea sense contrasenya; s'estableix després amb \password.
-- No modifica pg_hba.conf ni PRO. S'atura sense canvis si el compte ja existeix.

\set ON_ERROR_STOP on

\if :{?usuari}
\else
DO $$ BEGIN RAISE EXCEPTION 'Falta la variable usuari: -v usuari=nom_compte'; END $$;
\endif
\if :{?perfil}
\else
DO $$ BEGIN RAISE EXCEPTION 'Falta la variable perfil: -v perfil=develrw_admin|develrw_dades|develrw_lectura'; END $$;
\endif

BEGIN;

-- Les variables de psql no s'interpolen dins dels blocs $$; es passen com a
-- paràmetres locals de la transacció.
SET LOCAL hall.usuari = :'usuari';
SET LOCAL hall.perfil = :'perfil';

DO $$
DECLARE
    v_usuari text := current_setting('hall.usuari');
    v_perfil text := current_setting('hall.perfil');
    v_server oid;
    v_options text;
BEGIN
    IF current_database() <> 'energetica' THEN
        RAISE EXCEPTION 'Cal executar-lo a la BD energetica de HALL (actual: %)', current_database();
    END IF;
    IF NOT (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) THEN
        RAISE EXCEPTION 'Executeu aquest script amb un superusuari';
    END IF;
    IF v_perfil NOT IN ('develrw_admin', 'develrw_dades', 'develrw_lectura') THEN
        RAISE EXCEPTION 'Perfil no admès: %. Valors: develrw_admin, develrw_dades, develrw_lectura', v_perfil;
    END IF;
    IF v_usuari !~ '^[a-z_][a-z0-9_]{0,62}$' THEN
        RAISE EXCEPTION 'Nom de compte no vàlid: %. Useu minúscules, dígits i _', v_usuari;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = v_usuari) THEN
        RAISE EXCEPTION 'El rol % ja existeix; per canviar-ne el perfil vegeu l''annex', v_usuari;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = v_perfil AND NOT rolcanlogin) THEN
        RAISE EXCEPTION 'No existeix el perfil NOLOGIN %', v_perfil;
    END IF;
    SELECT oid INTO v_server FROM pg_foreign_server WHERE srvname = 'energetica_pro';
    IF v_server IS NULL OR NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'energetica') THEN
        RAISE EXCEPTION 'Cal el rol energetica i el servidor FDW energetica_pro';
    END IF;

    EXECUTE format(
        'CREATE ROLE %I LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS',
        v_usuari
    );
    EXECUTE format('GRANT %I TO %I', v_perfil, v_usuari);

    IF v_perfil = 'develrw_admin' THEN
        -- Cada connexió nova a energetica actuarà com a energetica
        -- (session_user conserva el login). No s'hereta del grup.
        EXECUTE format(
            'ALTER ROLE %I IN DATABASE energetica SET role = %L',
            v_usuari, 'energetica'
        );
    ELSE
        SELECT string_agg(format('%I %L', o.option_name, o.option_value), ', '
                          ORDER BY o.option_name)
        INTO v_options
        FROM pg_user_mapping AS m
        CROSS JOIN LATERAL pg_options_to_table(m.umoptions) AS o
        WHERE m.umserver = v_server
          AND m.umuser = 'energetica'::regrole;

        IF v_options IS NULL THEN
            RAISE EXCEPTION 'No existeix el mapping de referència d''energetica a energetica_pro';
        END IF;
        BEGIN
            EXECUTE format(
                'CREATE USER MAPPING FOR %I SERVER energetica_pro OPTIONS (%s)',
                v_usuari, v_options
            );
        EXCEPTION WHEN OTHERS THEN
            -- No propagar el SQL dinàmic amb credencials al context d'error.
            RAISE EXCEPTION 'No s''ha pogut crear el mapping de %; transacció cancel·lada', v_usuari;
        END;
    END IF;
END;
$$;

-- Resultat abans de confirmar (sense opcions del mapping).
SELECT r.rolname AS compte,
       current_setting('hall.perfil') AS perfil,
       (SELECT string_agg(c, ', ')
        FROM pg_db_role_setting AS s
        JOIN pg_database AS d ON d.oid = s.setdatabase
        CROSS JOIN LATERAL unnest(s.setconfig) AS c
        WHERE s.setrole = r.oid AND d.datname = 'energetica'
          AND c LIKE 'role=%') AS config_rol_actiu,
       EXISTS (SELECT 1 FROM pg_user_mappings AS um
               WHERE um.srvname = 'energetica_pro'
                 AND um.usename = r.rolname) AS mapping_propi
FROM pg_roles AS r
WHERE r.rolname = current_setting('hall.usuari');

COMMIT;

\echo
\echo 'Alta confirmada. Passos manuals pendents:'
\echo '  1. Contrasenya (generada a KeePass), des de psql interactiu:  \\password' :usuari
\echo '  2. pg_hba.conf: comprovar que hi ha una regla per al perfil' :perfil 'des de l''origen del compte.'
\echo '  3. Si el compte té mapping propi, incloure''l a les futures rotacions de PRO.'
\echo '  4. Actualitzar les taules de comptes de la guia usuaris-perfils-hall.md.'
