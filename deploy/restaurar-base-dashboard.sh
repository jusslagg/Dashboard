#!/bin/sh
set -eu

if [ "$#" -ne 2 ]; then
    echo 'Uso: sh restaurar-base-dashboard.sh DIRECTORIO_DEL_PROYECTO ARCHIVO.db' >&2
    exit 2
fi

proyecto=$1
base=$2
if [ ! -f "$proyecto/compose.empresa.yaml" ] || [ ! -s "$proyecto/.env.empresa" ]; then
    echo 'Falta extraer el ZIP de producción o preparar .env.empresa según su guía.' >&2
    exit 1
fi
if [ ! -s "$base" ] || [ ! -s "$base.sha256" ]; then
    echo 'La copia SQLite y su archivo .db.sha256 deben estar juntos.' >&2
    exit 1
fi

compose() {
    docker compose --project-directory "$proyecto" --env-file "$proyecto/.env.empresa" \
        -f "$proyecto/compose.empresa.yaml" "$@"
}

compose config -q
en_ejecucion=$(compose ps -q web)
if [ -n "$en_ejecucion" ]; then
    echo 'El dashboard ya está en ejecución. Coordinar la restauración con Tecnología.' >&2
    exit 1
fi

read -r sha256 nombre_archivo < "$base.sha256"
codigo=$(cat <<'PY'
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
import os
import sqlite3
import sys

target = Path('/opt/dashboard/instance/facturacion.db')
if target.exists() or target.is_symlink():
    raise SystemExit('Ya hay una base en el volumen de destino. Restauración cancelada.')

staging = None
try:
    digest = sha256()
    with NamedTemporaryFile(dir=target.parent, prefix='.restauracion-', delete=False) as output:
        staging = Path(output.name)
        for chunk in iter(lambda: sys.stdin.buffer.read(1024 * 1024), b''):
            digest.update(chunk)
            output.write(chunk)
        output.flush()
        os.fsync(output.fileno())
    if digest.hexdigest() != sys.argv[1].lower():
        raise SystemExit('La huella SHA-256 no coincide. Restauración cancelada.')
    with closing(sqlite3.connect(staging.as_uri() + '?mode=ro', uri=True)) as db:
        if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
            raise SystemExit('La copia no pasó la verificación de integridad de SQLite.')
        if db.execute('PRAGMA foreign_key_check').fetchone() is not None:
            raise SystemExit('La copia contiene referencias inválidas. Restauración cancelada.')
        for table in ('facturacion_anio', 'matriz_proyecciones', 'usuarios'):
            count = db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
            print(f'{table}: {count} filas')
    try:
        os.link(staging, target)
    except FileExistsError:
        raise SystemExit('Apareció una base en el destino. Restauración cancelada.') from None
    print('RESTAURACIÓN OK: huella, integridad y copia en el volumen verificadas.')
finally:
    if staging is not None:
        staging.unlink(missing_ok=True)
PY
)

compose run --rm --no-deps -T web python -c "$codigo" "$sha256" < "$base"
