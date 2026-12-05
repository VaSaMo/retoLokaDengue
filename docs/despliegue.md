# Despliegue: Vercel + Supabase

Estado: **Supabase creado y verificado. Falta solo Vercel.**
Ultima edicion: 2026-12-05

## Que ya esta en el repo

| Pieza | Archivo |
|---|---|
| Punto de entrada serverless | `api/index.py` |
| Configuracion de Vercel | `vercel.json`, `.vercelignore` |
| Backend de almacenamiento (SQLite o Supabase) | `app/datos/almacen.py` |
| Migracion SQL con RLS | `supabase/migrations/0001_reportes.sql` |
| Pruebas en cada PR | `.github/workflows/pruebas.yml` |
| Preview y produccion | `.github/workflows/desplegar.yml` |
| Variables | `.env.example` |

La app sigue funcionando igual en local sin tocar nada: sin variables de
Supabase usa SQLite.

## Lo que falta, y solo lo puede hacer Mariana

### 1. Autorizar el conector de Vercel

El conector de Vercel pide autorizacion con `/mcp`. Hasta entonces no se puede
crear el proyecto ni leer sus IDs desde aqui.

El de Supabase ya estaba autorizado y se uso (ver abajo).

### 2. ~~Crear el proyecto de Supabase~~ — HECHO

| | |
|---|---|
| Proyecto | `anticipad-dengue` |
| Organizacion | `lilmagusa17` |
| Ref | `xcwehnyeulsmzvbemdvx` |
| Region | `us-east-1` (la mas cerca de Colombia entre las de Vercel) |
| Costo | **$0/mes**, free tier |
| `SUPABASE_URL` | `https://xcwehnyeulsmzvbemdvx.supabase.co` |
| `SUPABASE_ANON_KEY` | copiarla del dashboard, no se guarda en el repo |

La migracion `0001_reportes.sql` ya esta aplicada. Se verifico contra la base
real, con el codigo de la app, no con el `success` de la migracion:

| Que se probo | Resultado |
|---|---|
| `crear_almacen()` elige Supabase con las variables puestas | OK |
| `guardar_reporte()` escribe de verdad | OK |
| listar reportes con la clave anonima | **HTTP 401** |
| borrar con la clave anonima | **HTTP 401** |
| actualizar con la clave anonima | **HTTP 401** |
| los dos contadores devuelven un entero | OK |
| municipio sin reportes devuelve 0, no error | OK |
| `rango_edad` inventado | rechazado, HTTP 400 |
| `dia_enfermedad` 99 | rechazado, HTTP 400 |
| codigo DANE de 3 digitos | rechazado, HTTP 400 |
| **texto libre en `senales`** | rechazado, HTTP 400 |
| `recomendacion` inventada | rechazado, HTTP 400 |
| host caido se distingue de dato invalido (`ErrorAlmacen`) | OK |
| formulario completo sin alarma, por HTTP | guarda |
| formulario completo con alarma, por HTTP | guarda, dice urgencias |
| formulario incompleto, por HTTP | **no guarda**, fail-safe urgencias |

El `select` da 401 y no "200 con lista vacia". Es la diferencia entre *no hay
filas para ti* y *no tienes permiso de leer*: la migracion hace
`revoke all` y luego `grant insert`, asi que a la clave anonima le falta el
privilegio antes de que RLS entre a opinar. Dos cerraduras, no una.

Las 3 filas de esas pruebas se borraron: la tabla quedo en 0.

**Dos avisos del linter de Supabase son esperados**, los dos sobre
`contar_reportes_municipio` y `contar_reportes_total`: avisa que son
`SECURITY DEFINER` y que `anon` las puede ejecutar. Es a proposito y es el
unico modo de mostrar "N reportes en tu municipio" sin dar permiso de lectura:
la funcion lee la tabla, pero lo unico que sale por la API es un `integer`.
Si alguien las cambia para devolver filas, se rompe la promesa de privacidad.

### 3. Crear el proyecto de Vercel y conectarlo al repositorio

Framework: **Other**. Vercel detecta `vercel.json` solo.

### 4. Cargar los secretos en GitHub

`Settings -> Secrets and variables -> Actions`:

| Secreto | De donde sale |
|---|---|
| `VERCEL_TOKEN` | Vercel -> Account Settings -> Tokens |
| `VERCEL_ORG_ID` | del archivo `.vercel/project.json` tras `vercel link` |
| `VERCEL_PROJECT_ID` | del mismo archivo |

Mientras falte cualquiera de los tres, el workflow de despliegue **se salta en
vez de fallar**: los PR no se ponen rojos por algo que nadie ha configurado.

### 5. Cargar las variables en Vercel

`Project -> Settings -> Environment Variables`, en Production y Preview:

- `SUPABASE_URL` = `https://xcwehnyeulsmzvbemdvx.supabase.co`
- `SUPABASE_ANON_KEY` = la clave `anon` del dashboard del proyecto
  `anticipad-dengue` (**no** la `service_role`: esa salta RLS y podria listar
  todos los reportes)

En local **no** hay que poner estas variables: sin ellas la app usa SQLite, y
asi probar el formulario no escribe en la base que vera el jurado.

## Decision pendiente del equipo

El workflow asume **produccion desde `main`** y preview en cada PR. Si deciden
que produccion salga de `dev`, son dos lineas en `.github/workflows/desplegar.yml`,
marcadas con `RAMA-DE-PRODUCCION`.

## Por que esta armado asi

**Las dependencias se partieron en tres.** `requirements.txt` ahora trae solo
lo de la app web; pandas, duckdb y scikit-learn se fueron a
`requirements-datos.txt`. Vercel instala el primero, y esos tres pesan cientos
de MB: con todo junto el bundle no cabe en la funcion. En local y en CI se
instala `requirements-dev.txt`, que incluye los dos. La app no importa ninguna
libreria de datos (hay un job de CI que lo comprueba).

**SQLite no sirve en produccion.** El disco de una funcion serverless es
efimero: cada invocacion puede caer en una instancia nueva y los reportes se
perderian. De ahi Supabase. Pero pedirle credenciales a todo el equipo para
correr `pytest` seria peor, asi que el backend se elige por variables de
entorno: sin ellas, SQLite.

**La clave anonima se trata como publica.** La migracion deja RLS con **una
sola politica: INSERT**. Con esa clave no se puede listar, modificar ni borrar.
Los dos contadores de la pantalla territorial van por funciones
`SECURITY DEFINER` que devuelven un entero y nunca filas. Aunque la clave se
filtre, nadie puede sacar la base de reportes.

**Si Supabase se cae, la app responde igual.** La orientacion clinica se
calcula en el servidor sin tocar la base. Un fallo al guardar muestra un aviso
("no pudimos registrar tu reporte, la orientacion sigue siendo valida") y el
contador territorial vale 0 en vez de tumbar la pagina. Perder un reporte no
puede costarle la respuesta a quien esta enfermo.

**CI arranca la app como lo hace Vercel.** Ya paso una vez que las 68 pruebas
pasaran y el servidor no arrancara, porque `pytest.ini` tenia un `sys.path` mas
permisivo que `uvicorn`. El job `app-arranca-como-en-vercel` importa
`api/index.py` con solo las dependencias de la app y pide las paginas
principales.

**El deploy se verifica.** Despues de desplegar, el workflow pide `/` y falla
si no devuelve 200. Un deploy verde con la app caida es peor que uno rojo.

## Alternativa si Vercel da pelea

Render (web service, plan free) corre esto sin partir dependencias ni cambiar
de base: `uvicorn main:app --app-dir app --port $PORT`. El costo es un arranque
en frio de ~50 s en el plan free, que con un jurado es un riesgo real. Se
mitiga abriendo la URL unos minutos antes de presentar.
