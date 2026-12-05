# Despliegue: Vercel + Supabase

Estado: **desplegado y funcionando.** URL abajo.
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

### 3. ~~Crear el proyecto de Vercel~~ — HECHO

**La app esta en vivo:** <https://anticipad.vercel.app>

Esa es la URL corta de produccion, la que se le pasa al jurado. Cada despliegue
genera ademas una URL larga con hash (`anticipad-<hash>-...vercel.app`) que
apunta a esa version concreta y sirve para revisar antes de promover.

| | |
|---|---|
| Proyecto | `anticipad` |
| `VERCEL_PROJECT_ID` | `prj_JAi2HdjzwbcSa5DvpyWBaPtZoOur` |
| `VERCEL_ORG_ID` | `team_7bRg8LbepnOjI7lcQSeFC1UF` |
| Framework | **Other** (`null`): manda `vercel.json` |
| Region de funciones | `iad1`, la misma que Supabase |
| Subida al desplegar | 1.4 MB (el `.vercelignore` funciona) |

Comprobado en vivo: `/`, `/territorio`, `/guia`, `/formulario`, `/seguimiento`,
`/info` y `/api/municipios` devuelven 200. El buscador trae los datos reales de
P5 (`q=jambalo` da Jambalo 19364, que solo existe en el JSON de 1.082
municipios), busca por codigo DANE, ignora tildes y ordena por cercania (Cali
antes que California). Un reporte enviado por HTTP a `/reportar` quedo escrito
en Supabase con `recomendacion=urgencias`, `fase=critica` y sin un solo campo
personal. La fila de prueba se borro.

**Vercel Authentication quedo apagada**, con autorizacion de Mariana. Era
obligatorio para el 5/5 de C5: venia activa por defecto y mandaba las 7 rutas a
un login de Vercel con un 302, asi que el jurado no habria podido entrar. Lo que
eso expone: cualquiera con el link puede enviar reportes anonimos. Lo que **no**
expone: leer, editar o borrar reportes sigue dando 401 incluso con la clave
anonima. Si aparece ruido de bots, se le pone BotID o un limite por IP.

### Tres cosas que se encontraron al desplegar

**La GitHub App de Vercel no esta instalada en la organizacion `VaSaMo`** (si en
`lilmagusa17` y `ICESI-CI3`). Por eso el proyecto **no esta ligado a Git**: no
hay deploy automatico al hacer push. Lo tiene que instalar un owner de VaSaMo.
Efecto util de rebote: no hay dos caminos de despliegue pisandose, y el unico
que existe (Actions) corre despues de las pruebas.

**Mariana no tiene admin en `VaSaMo/retoLokaDengue`**, solo push. Cargar
secretos de repositorio pide admin, asi que los tres secretos de abajo los tiene
que poner un owner de VaSaMo. Mientras no esten, el workflow de despliegue se
salta y nadie queda bloqueado: se despliega a mano con el CLI.

**`vercel build` no corre en Windows**: busca `python3` y aqui el binario es
`python`. No afecta al despliegue (se construye en Vercel) ni a CI (el runner es
ubuntu). Para desplegar a mano desde esta maquina:

```powershell
$env:VERCEL_ORG_ID = "team_7bRg8LbepnOjI7lcQSeFC1UF"
$env:VERCEL_PROJECT_ID = "prj_JAi2HdjzwbcSa5DvpyWBaPtZoOur"
vercel deploy --yes
```

Sin `--prebuilt`: asi construye Vercel y no la maquina local.

Eso publica un **preview**. Para que el cambio llegue a <https://anticipad.vercel.app>
hay que promoverlo:

```powershell
vercel deploy --prod --yes
```

### 4. Cargar los secretos en GitHub (lo tiene que hacer un owner de VaSaMo)

`Settings -> Secrets and variables -> Actions`:

| Secreto | De donde sale |
|---|---|
| `VERCEL_TOKEN` | Vercel -> Account Settings -> Tokens |
| `VERCEL_ORG_ID` | `team_7bRg8LbepnOjI7lcQSeFC1UF` |
| `VERCEL_PROJECT_ID` | `prj_JAi2HdjzwbcSa5DvpyWBaPtZoOur` |

Mientras falte cualquiera de los tres, el workflow de despliegue **se salta en
vez de fallar**: los PR no se ponen rojos por algo que nadie ha configurado.

### 5. ~~Cargar las variables en Vercel~~ — HECHO

Ya estan en el proyecto, en Production y Preview, y verificadas:

- `SUPABASE_URL` = `https://xcwehnyeulsmzvbemdvx.supabase.co`
- `SUPABASE_ANON_KEY` = la clave `anon` del dashboard del proyecto
  `anticipad-dengue` (**no** la `service_role`: esa salta RLS y podria listar
  todos los reportes)

En local **no** hay que poner estas variables: sin ellas la app usa SQLite, y
asi probar el formulario no escribe en la base que vera el jurado.

## Rama de produccion: `dev`

Resuelto, y no por gusto. `main` tiene **dos commits** (los dos se llaman
"first commit") y contiene solo `README.md` y `.gitignore`. El tronco real es
`dev`, con 55 commits por delante: ahi viven la app, el modelo y el lakehouse.

El workflow asumia produccion desde `main`. Con `main` vacio y sin nadie
pusheando ahi, produccion no se habria desplegado **nunca**: el job solo mira
`push` a esa rama. Ahora produccion sale de `dev` y cada PR genera preview.

Si el equipo decide luego promover `main` a rama de produccion, son las dos
lineas marcadas `RAMA-DE-PRODUCCION` en `.github/workflows/desplegar.yml`.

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
