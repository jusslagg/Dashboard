# Despliegue en BMLNXDASHFACT01

Esta guía instala la aplicación Flask directamente en producción en `https://dashboardfacturacion.catmain.local`. Nginx publica HTTPS en el puerto 443 desde el primer arranque y se comunica con Flask por la red de Compose. SQLite se guarda en el volumen `dashboard-facturacion_dashboard_data`.

## Antes de comenzar

- Confirmar que el DNS interno apunta a este servidor, que las redes corporativas autorizadas pueden acceder por TCP 443 y que los equipos confían en `catmain-CA` y su cadena. Aplicar las reglas de red antes de publicar el puerto. Si el servidor tiene varias interfaces, configurar `DASHBOARD_HTTPS_BIND_IP` con la IP de la interfaz interna.
- Verificar el acceso a `python:3.12-slim-bookworm`, `nginx:1.30.9-alpine3.24` y a los paquetes Python de `requirements.txt`. Construir y escanear las imágenes con las herramientas corporativas. Registrar las huellas de las imágenes aprobadas para identificar la versión promovida.
- Verificar el ZIP con `sha256sum -c Dashboard-Presidencia-Produccion.zip.sha256` y extraerlo en el directorio de instalación. Si se genera desde el proyecto, usar `python scripts/empaquetar_docker.py --empresa`. Transferir por el canal interno autorizado. El ZIP incluye recursos históricos versionados que utiliza la aplicación. La base actual y la configuración privada se gestionan en el servidor. Los comandos siguientes los ejecuta Tecnología.
- Decidir si se utilizará una base nueva o se migrarán datos existentes. **El primer arranque crea una base vacía; no importa datos automáticamente.** Para una migración, coordinar una ventana y una copia consistente antes de poner el sistema en uso. No copiar un archivo SQLite activo sin generar una copia consistente. La migración debe planificarse según el origen y verificarse antes de habilitar usuarios.

## 1. Comprobar certificado y clave

La configuración utiliza estos archivos ya existentes en el servidor:

```text
/root/certificados/dashboardfacturacion.catmain.local.cer
/root/certificados/dashboardfacturacion.catmain.local.key
```

Nginx necesita el certificado en formato PEM, con la cadena intermedia si corresponde, y una clave PEM sin contraseña interactiva. Verificar el formato, la vigencia, los nombres y la coincidencia de las claves públicas:

```sh
openssl x509 -in /root/certificados/dashboardfacturacion.catmain.local.cer -noout -dates -ext subjectAltName
openssl x509 -in /root/certificados/dashboardfacturacion.catmain.local.cer -pubkey -noout | openssl pkey -pubin -outform DER | openssl dgst -sha256
openssl pkey -in /root/certificados/dashboardfacturacion.catmain.local.key -pubout -outform DER | openssl dgst -sha256
```

Los dos hashes deben coincidir. Si el certificado no se puede leer como PEM o falta la cadena, solicitar a Tecnología un archivo PEM con el certificado del servidor seguido por los certificados intermedios, y ajustar la ruta en `compose.empresa.yaml`. Mantener la clave privada protegida en el servidor, fuera del repositorio y de la imagen. No compartirla por chat.

## 2. Configurar y arrancar

```sh
if [ ! -f .env.empresa ]; then
  (umask 077; cp .env.empresa.example .env.empresa)
fi
chmod 600 .env.empresa
```

Editar `.env.empresa` y asignar a `SECRET_KEY` una clave aleatoria persistente. Se puede generar con `openssl rand -hex 48`. Cambiarla invalida las sesiones existentes. Si ya existe `.env.empresa`, conservar la clave y actualizar `DASHBOARD_HTTPS_BIND_IP` si quedó en `127.0.0.1` por una configuración anterior. Ajustar los años si corresponde.

```sh
docker compose --env-file .env.empresa -f compose.empresa.yaml config -q
docker compose --env-file .env.empresa -f compose.empresa.yaml build --pull
```

Si se conserva la operación actual, restaurar o migrar la base **antes** de ejecutar `up`. Para una copia SQLite con su `.sha256` en la misma carpeta, ejecutar el restaurador desde el directorio de instalación:

```sh
sh deploy/restaurar-base-dashboard.sh "$PWD" /ruta/a/la/copia.db
```

Continuar al recibir `RESTAURACIÓN OK`. El restaurador verifica la copia y se detiene si el volumen ya tiene una base. Para otros casos de migración, consultar la sección 3 de [Entrega y ejecución con Docker](DOCKER.md) y usar `--env-file .env.empresa -f compose.empresa.yaml` después de `docker compose`. Confirmar que la base restaurada contiene una cuenta administrativa activa bajo control de Tecnología.

Si se instala una base nueva, crear el primer administrador desde la consola antes de publicar. El comando solicita la contraseña sin mostrarla ni incluirla en el historial de comandos y se detiene si ya hay usuarios. La creación del primer administrador desde la web está desactivada en este Compose.

```sh
docker compose --env-file .env.empresa -f compose.empresa.yaml run --rm --no-deps web flask --app run:app crear-admin-inicial
```

Con la base y las cuentas listas, publicar en la URL definitiva.

```sh
docker compose --env-file .env.empresa -f compose.empresa.yaml up -d --wait
docker compose --env-file .env.empresa -f compose.empresa.yaml ps
docker compose --env-file .env.empresa -f compose.empresa.yaml logs --tail=100 web proxy
```

Esperar a que `web` figure `healthy` y comprobar la configuración del proxy:

```sh
docker compose --env-file .env.empresa -f compose.empresa.yaml exec proxy nginx -t
```

Desde un equipo con DNS y CA corporativos se puede verificar HTTPS en la URL definitiva. Si se comprueba desde el servidor y el DNS aún no resuelve, sustituir `IP_INTERNA` por la dirección configurada.

```sh
curl --noproxy '*' --resolve dashboardfacturacion.catmain.local:443:IP_INTERNA --cacert /ruta/a/ca-corporativa.pem -I https://dashboardfacturacion.catmain.local/login
```

## 3. Comprobar la instalación en producción

1. Desde una PC corporativa, confirmar que la URL abra sin advertencias y que requiera iniciar sesión.
2. Configurar cuentas individuales de consulta para Presidencia, con los módulos acordados y los permisos de carga, edición, eliminación y gestión de usuarios desactivados. Confirmar que esas cuentas puedan acceder a la portada y a los módulos previstos.
3. Abrir la portada en la resolución de la reunión y verificar filtros, gráficos y período. Conciliar los indicadores principales con el cierre validado por Facturación. Probar la descarga si Presidencia usa las exportaciones.

## Operación y actualización

- La configuración no publica el puerto 8009 del contenedor ni el puerto 8010 del host. No ejecutar simultáneamente otro despliegue con el mismo nombre de proyecto o puerto 443 sin revisar conflictos.
- Respaldar periódicamente la base SQLite mediante su API de backup, guardar las copias fuera del servidor y probar su restauración. Respaldar también la configuración y preservar la clave de sesión de manera segura. El volumen Docker por sí solo no es un respaldo.
- Antes de actualizar, generar y verificar un respaldo consistente de la base, conservar la versión anterior de la imagen y probar la nueva versión. Luego actualizar los archivos del proyecto y repetir `build` y `up -d`; comprobar salud y funcionamiento. Las migraciones de esquema ocurren al iniciar: volver a una imagen anterior puede requerir restaurar la base compatible, con la consiguiente pérdida de cambios posteriores al respaldo.
- Para renovar el certificado, reemplazar los archivos en el servidor de forma controlada, validar coincidencia y cadena, y ejecutar `docker compose --env-file .env.empresa -f compose.empresa.yaml up -d --force-recreate proxy` seguido de `exec proxy nginx -t` y una prueba HTTPS. Recrear el proxy asegura que vea los archivos reemplazados.
- No ejecutar `docker compose down -v`: esa opción elimina el volumen de datos.
