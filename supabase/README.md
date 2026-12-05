# Supabase

Una sola migracion: `migrations/0001_reportes.sql`.

## Que hace

- Tabla `reportes` con los campos del contrato (`docs/contrato_app.md`) y las
  mismas validaciones que hace la app, tambien como `CHECK` en la base.
- RLS activo con **una sola politica: INSERT**. La clave anonima no puede
  listar, modificar ni borrar reportes.
- Dos funciones `SECURITY DEFINER` que devuelven **un entero**, para los
  contadores de la pantalla territorial. Nunca devuelven filas.

## Aplicarla

Opcion A, desde el SQL Editor del proyecto: pegar el archivo y ejecutar.

Opcion B, con la CLI:

```powershell
supabase link --project-ref <ref-del-proyecto>
supabase db push
```

## Comprobar que RLS quedo bien

Con la clave anonima, esto debe devolver 401 o un arreglo vacio, nunca filas:

```powershell
curl "$env:SUPABASE_URL/rest/v1/reportes?select=*" -H "apikey: $env:SUPABASE_ANON_KEY"
```

Y esto debe devolver un numero:

```powershell
curl -X POST "$env:SUPABASE_URL/rest/v1/rpc/contar_reportes_total" -H "apikey: $env:SUPABASE_ANON_KEY" -H "Content-Type: application/json" -d "{}"
```

Si el primero devuelve filas, la politica de select quedo abierta: revisar
antes de desplegar.
