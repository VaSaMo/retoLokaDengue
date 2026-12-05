# Despliegue: Vercel + Supabase

Estado: **todo el codigo listo. Falta lo que necesita las cuentas de Mariana.**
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

### 1. Autorizar los conectores

- **Vercel**: el conector pide autorizacion con `/mcp`. Hasta entonces no se
  puede crear el proyecto ni leer sus IDs desde aqui.
- **Supabase**: el conector **ya responde**. Se ven 4 proyectos en la cuenta
  (`lilmagusa17's Project`, `compunet2`, `datos2`, `dos-lenguas`) y **ninguno
  es de dengue**. No se creo uno nuevo ni se toco ninguno de los existentes:
  crear un proyecto es crear un recurso en su cuenta, y eso se pregunta.

### 2. Crear el proyecto de Supabase

Region sugerida: `us-east-1`. Despues aplicar la migracion:

```powershell
supabase link --project-ref <ref>
supabase db push
```

O pegar `supabase/migrations/0001_reportes.sql` en el SQL Editor.

Comprobar que RLS quedo bien con las dos llamadas de `supabase/README.md`:
leer filas con la clave anonima tiene que fallar.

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

- `SUPABASE_URL`
- `SUPABASE_ANON_KEY` (la anonima, **no** la `service_role`)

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
