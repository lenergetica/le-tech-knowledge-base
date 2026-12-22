#!/usr/bin/env python3
"""Checks hall_alta_usuari.sql and hall_inventari_usuaris.sql with fictitious data.

Uses a disposable PostgreSQL container without network or published ports; it
never pulls an image and removes the container on success or failure.
Run from any directory:
    python3 docs/scripts/postgres/tests/test_hall_user_scripts.py
To use another cached version:
    POSTGRES_TEST_IMAGE=postgres:18-alpine python3 docs/scripts/postgres/tests/test_hall_user_scripts.py

The FDW server is only defined: no remote query is made through it.
"""
from pathlib import Path
import os
import subprocess
import time

root = Path(__file__).resolve().parents[4]
scripts = root / 'docs/scripts/postgres'
alta = (scripts / 'hall_alta_usuari.sql').read_text()
inventari = (scripts / 'hall_inventari_usuaris.sql').read_text()
SECRET = 'secret-fictici-9f3a'
container = 'kb-hall-users-test-' + str(os.getpid())
image = os.environ.get('POSTGRES_TEST_IMAGE', 'postgres:15-alpine')


def run(args, **kwargs):
    return subprocess.run(args, text=True, capture_output=True, **kwargs)


def must(result, label):
    if result.returncode:
        raise RuntimeError(label + '\n' + result.stdout + '\n' + result.stderr)
    print('PASS:', label)
    return result


def psql(sql, user='postgres', db='energetica', variables=()):
    args = ['docker', 'exec', '-i', '--user', 'postgres', container,
            'psql', '-X', '-v', 'ON_ERROR_STOP=1', '-U', user, '-d', db]
    for name, value in variables:
        args += ['-v', f'{name}={value}']
    return run(args, input=sql)


def scalar(sql, user='postgres'):
    r = run(['docker', 'exec', '-i', '--user', 'postgres', container,
             'psql', '-X', '-At', '-v', 'ON_ERROR_STOP=1', '-U', user,
             '-d', 'energetica'], input=sql)
    if r.returncode:
        raise RuntimeError(sql + '\n' + r.stderr)
    return r.stdout.strip()


def alta_usuari(usuari, perfil):
    return psql(alta, variables=[('usuari', usuari), ('perfil', perfil)])


def expect(condition, label, detail=''):
    if not condition:
        raise AssertionError(label + '\n' + detail)
    print('PASS:', label)


FIXTURE = f"""
CREATE DATABASE energetica;
\\c energetica
CREATE ROLE energetica LOGIN;
CREATE SCHEMA develrw AUTHORIZATION energetica;
CREATE ROLE develrw_admin NOLOGIN INHERIT;
CREATE ROLE develrw_dades NOLOGIN INHERIT;
CREATE ROLE develrw_lectura NOLOGIN INHERIT;
GRANT energetica TO develrw_admin;
GRANT develrw_dades TO develrw_admin;
GRANT CONNECT ON DATABASE energetica TO develrw_admin, develrw_dades, develrw_lectura;
GRANT USAGE ON SCHEMA develrw TO develrw_dades, develrw_lectura;
ALTER DEFAULT PRIVILEGES FOR ROLE energetica IN SCHEMA develrw
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO develrw_dades;
ALTER DEFAULT PRIVILEGES FOR ROLE energetica IN SCHEMA develrw
    GRANT SELECT ON TABLES TO develrw_lectura;
CREATE EXTENSION postgres_fdw;
CREATE SERVER energetica_pro FOREIGN DATA WRAPPER postgres_fdw
    OPTIONS (host '192.0.2.1', port '5432', dbname 'energetica');
CREATE USER MAPPING FOR energetica SERVER energetica_pro
    OPTIONS (user 'energetica', password '{SECRET}');
GRANT USAGE ON FOREIGN SERVER energetica_pro
    TO develrw_admin, develrw_dades, develrw_lectura;
-- Compte inconsistent per a l'inventari: perfil de dades sense mapping.
CREATE ROLE dades_sense_mapping LOGIN;
GRANT develrw_dades TO dades_sense_mapping;
"""

must(run(['docker', 'run', '-d', '--rm', '--name', container, '--network', 'none',
          '--tmpfs', '/var/lib/postgresql', '-e', 'PGDATA=/var/lib/postgresql/test-data',
          '-e', 'POSTGRES_HOST_AUTH_METHOD=trust', '--pull=never', image]),
     'start isolated PostgreSQL ' + image)
try:
    for _ in range(60):
        logs = run(['docker', 'logs', container])
        if 'PostgreSQL init process complete' in logs.stdout + logs.stderr \
                and psql('SELECT 1', db='postgres').returncode == 0:
            break
        time.sleep(1)
    else:
        raise RuntimeError('PostgreSQL test container did not become ready')

    must(psql(FIXTURE, db='postgres'), 'create fictitious HALL fixture')

    # Alta per a cada perfil.
    for usuari, perfil in [('prova_admin', 'develrw_admin'),
                           ('prova_dades', 'develrw_dades'),
                           ('prova_lectura', 'develrw_lectura')]:
        r = must(alta_usuari(usuari, perfil), f'alta {usuari} amb {perfil}')
        expect(SECRET not in r.stdout + r.stderr, f'alta {usuari} no mostra el secret')

    rows = scalar("""
        SELECT string_agg(format('%s|%s|%s|%s|%s', r.rolname,
               pg_has_role(r.oid, 'develrw_admin', 'MEMBER'),
               pg_has_role(r.oid, 'develrw_lectura', 'MEMBER'),
               EXISTS (SELECT 1 FROM pg_db_role_setting s, unnest(s.setconfig) c
                       WHERE s.setrole = r.oid AND c = 'role=energetica'),
               EXISTS (SELECT 1 FROM pg_user_mappings um
                       WHERE um.usename = r.rolname AND um.srvname = 'energetica_pro')),
               ',' ORDER BY r.rolname)
        FROM pg_roles r WHERE r.rolname LIKE 'prova_%'""")
    expect(rows == ('prova_admin|t|f|t|f,'
                    'prova_dades|f|f|f|t,'
                    'prova_lectura|f|t|f|t'),
           'membresia, rol actiu i mapping segons el perfil', rows)

    # Connexió nova de l'administrador: actua com a energetica i en crea objectes.
    out = scalar("""
        CREATE TABLE develrw.prova_admin_taula (id int);
        SELECT session_user || '|' || current_user || '|' ||
               pg_get_userbyid(relowner) || '|' ||
               has_table_privilege('develrw_dades', oid, 'INSERT')
        FROM pg_class WHERE oid = 'develrw.prova_admin_taula'::regclass;""",
                 user='prova_admin')
    out = out.splitlines()[-1]
    expect(out == 'prova_admin|energetica|energetica|true',
           'admin crea objectes com a energetica amb permisos per defecte', out)

    out = scalar('SELECT session_user || \'|\' || current_user;', user='prova_dades')
    expect(out == 'prova_dades|prova_dades', 'dades actua amb el seu login', out)
    r = psql('CREATE TABLE develrw.no_permesa (id int);', user='prova_dades')
    expect(r.returncode != 0, 'dades no pot crear objectes a develrw')
    out = scalar("SELECT has_table_privilege('develrw.prova_admin_taula', 'INSERT');",
                 user='prova_lectura')
    expect(out == 'f', 'lectura no pot escriure', out)

    # Errors: no deixen canvis.
    before = scalar('SELECT count(*) FROM pg_roles; SELECT count(*) FROM pg_user_mappings;')
    for usuari, perfil, label in [
            ('prova_dades', 'develrw_dades', 'compte existent'),
            ('prova_nou', 'superusuari', 'perfil no admès'),
            ('Prova Mal', 'develrw_dades', 'nom no vàlid')]:
        r = alta_usuari(usuari, perfil)
        expect(r.returncode != 0, f'rebutja {label}', r.stdout + r.stderr)
    r = psql(alta, variables=[('usuari', 'prova_sense_perfil')])
    expect(r.returncode != 0 and 'Falta la variable perfil' in r.stderr,
           'rebutja l\'execució sense perfil', r.stderr)
    after = scalar('SELECT count(*) FROM pg_roles; SELECT count(*) FROM pg_user_mappings;')
    expect(before == after, 'els errors no deixen rols ni mappings nous', before + ' / ' + after)

    # Inventari.
    r = must(psql(inventari), 'inventari de comptes i sessions')
    text = r.stdout
    expect(SECRET not in text + r.stderr, 'inventari no mostra el secret')
    lines = {line.split('|')[0].strip(): line for line in text.splitlines() if '|' in line}
    expect('develrw_admin' in lines.get('prova_admin', '')
           and '| energetica' in lines['prova_admin'],
           'inventari: admin amb rol actiu energetica', text)
    expect('sense mapping propi' in lines.get('dades_sense_mapping', ''),
           'inventari: detecta dades sense mapping', text)
    expect('propietari compartit' in lines.get('energetica', ''),
           'inventari: identifica energetica', text)
    expect('(cap)' in lines.get('postgres', ''),
           'inventari: el superusuari no es mostra com a admin', text)
    expect('Sessions connectades ara' in text, 'inventari: apartat de sessions', text)
finally:
    run(['docker', 'rm', '-f', container])
print('PASS: remove isolated test container')
