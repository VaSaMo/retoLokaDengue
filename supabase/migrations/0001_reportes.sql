-- Reportes ciudadanos anonimos de AnticipaD.
--
-- Contrato de campos: docs/contrato_app.md. Lo que NO esta aqui es tan
-- importante como lo que si: no hay nombre, documento, telefono, correo,
-- direccion, barrio, coordenadas, IP, user agent, fecha de nacimiento, edad
-- exacta ni texto libre de ningun tipo. Si alguien agrega una columna de texto
-- libre a esta tabla, rompe la promesa de privacidad de la app.
--
-- Aplicar:  supabase db push    (o pegar en el SQL Editor del proyecto)

create table if not exists public.reportes (
    id_reporte          uuid        primary key,
    cod_dane_municipio  text,
    rango_edad          text        not null,
    dia_enfermedad      smallint,
    senales             text        not null default '',
    fecha_reporte       date        not null,
    tipo_reporte        text        not null,
    recomendacion       text        not null,
    fase                text,
    version_reglas      text        not null,
    creado_en           timestamptz not null default now(),

    -- Las mismas validaciones que hace la app, tambien en la base: una app
    -- nueva o un script no pueden meter datos fuera de contrato.
    constraint cod_dane_5_digitos
        check (cod_dane_municipio is null or cod_dane_municipio ~ '^[0-9]{5}$'),
    constraint rango_edad_valido
        check (rango_edad in ('<1', '1-4', '5-14', '15-44', '45-64', '65+')),
    constraint dia_enfermedad_1_a_14
        check (dia_enfermedad is null or dia_enfermedad between 1 and 14),
    constraint recomendacion_valida
        check (recomendacion in ('urgencias', 'vigilancia', 'casa', 'sin_fiebre')),
    constraint tipo_reporte_valido
        check (tipo_reporte in ('inicial', 'seguimiento')),
    -- Ids separados por coma, sin espacios: texto libre no pasa.
    constraint senales_sin_texto_libre
        check (senales ~ '^$|^[a-z0-9_]+(,[a-z0-9_]+)*$')
);

comment on table public.reportes is
    'Reportes ciudadanos anonimos. Prohibido agregar columnas con datos personales o texto libre.';

create index if not exists reportes_municipio_fecha
    on public.reportes (cod_dane_municipio, fecha_reporte desc);

-- ---------------------------------------------------------------------------
-- RLS: la app solo puede INSERTAR
-- ---------------------------------------------------------------------------
-- La clave anonima viaja en el servidor, pero se trata como si fuera publica.
-- Con estas politicas, quien la tenga puede mandar un reporte y nada mas:
-- no puede listar, modificar ni borrar.

alter table public.reportes enable row level security;

drop policy if exists "anon puede insertar reportes" on public.reportes;
create policy "anon puede insertar reportes"
    on public.reportes
    for insert
    to anon, authenticated
    with check (true);

-- No se crean politicas de select, update ni delete: con RLS activo, su
-- ausencia significa prohibido.

revoke all on public.reportes from anon, authenticated;
grant insert on public.reportes to anon, authenticated;

-- ---------------------------------------------------------------------------
-- Contadores: devuelven un entero, nunca filas
-- ---------------------------------------------------------------------------
-- La app necesita mostrar "N reportes en tu municipio esta semana". Eso es un
-- agregado, no una lista. Con SECURITY DEFINER la funcion lee la tabla aunque
-- el llamante no pueda, y lo unico que sale es un numero.

create or replace function public.contar_reportes_municipio(
    p_cod_dane text,
    p_desde    date
)
returns integer
language sql
security definer
set search_path = public
stable
as $$
    select count(*)::int
    from public.reportes
    where cod_dane_municipio = p_cod_dane
      and fecha_reporte >= p_desde;
$$;

create or replace function public.contar_reportes_total()
returns integer
language sql
security definer
set search_path = public
stable
as $$
    select count(*)::int from public.reportes;
$$;

revoke all on function public.contar_reportes_municipio(text, date) from public;
revoke all on function public.contar_reportes_total() from public;
grant execute on function public.contar_reportes_municipio(text, date) to anon, authenticated;
grant execute on function public.contar_reportes_total() to anon, authenticated;
