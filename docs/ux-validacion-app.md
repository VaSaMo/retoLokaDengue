# Validación UX de AnticipaD (web app)

**Qué se revisó:** flujo completo de las tres pestañas en el navegador, a 390 px
y a 1280 px, contra el brief de producto (personas, design system, principios no
negociables) y contra WCAG 2.1 AA.
**Fecha:** 2026-12-05 · **Versión de reglas:** 0.2.0
**No existe `docs/ux-discovery/`**: las personas (Doña Martha, Julián, Valeria) y
los principios se tomaron del brief de producto, que cumple esa función.

## Veredicto

**Parcialmente alineado antes de los arreglos; listo para demo después.**
La arquitectura del flujo era correcta (una pregunta por pantalla, avance
automático, atrás siempre visible, cero PII, aviso clínico permanente). Lo que
fallaba eran cosas de pantalla: la acción principal quedaba fuera de vista justo
en los dos momentos que más importan (resultado rojo y tarjetas con lista), el
contador de preguntas saltaba sin explicación, y tres colores de marca sobre
texto blanco no llegaban a contraste AA.

| Área | Antes | Ahora |
|------|-------|-------|
| Alineación con personas | ⚠️ | ✅ |
| Cobertura del trabajo a resolver (JTBD) | ✅ | ✅ |
| Huecos del recorrido | ❌ | ✅ |
| Principios de diseño del brief | ⚠️ | ✅ |
| Accesibilidad (WCAG AA) | ❌ | ✅ |
| Privacidad / cero PII | ✅ | ✅ |

## Hallazgos y qué se hizo

### 1. En rojo, el botón de urgencias estaba fuera de pantalla
`Ubicar urgencias cercanas` quedaba a 867 px en una pantalla de 844 px, y además
tapado por la barra de pestañas (que empieza en 775 px): había que pasar los
consejos y el bloque de medicamentos para encontrarlo. En la pantalla donde el
minuto cuenta, la acción estaba escondida.
**Arreglo:** el botón sube dentro de la tarjeta de resultado, justo bajo el
título. Ahora aparece a 280 px, siempre visible sin desplazar.

### 2. "Continuar" invisible en las tarjetas con lista
En *condiciones* (9 opciones) y *síntomas* (8), la tarjeta medía ~1.390 px: el
botón `Continuar` caía 280–350 px por debajo del pliegue. Quien no desplazara
quedaba atascado sin saber por qué.
**Arreglo:** barra de acción pegada al borde inferior (`.barra-accion`),
desplazada por encima de la barra de pestañas. El botón nunca se va de pantalla.

### 3. El contador de preguntas saltaba de "7 de 14" a "8 de 9"
Responder *"No he tenido fiebre"* elimina la fase 3 entera, así que el total
cambiaba a mitad de camino sin decir nada. Rompe la ley de continuidad: la barra
de progreso deja de ser una promesa.
**Arreglo:** la barra nunca retrocede y el salto se nombra como lo que es —
*"Con tu respuesta nos ahorramos 5 preguntas."* Un error de cuenta convertido en
una buena noticia.

### 4. El aviso de fase crítica se iba solo en 1,9 s
Días 4–6 son el dato clínico más importante del cuestionario y desaparecía antes
de que Doña Martha terminara de leer las dos líneas.
**Arreglo:** la tarjeta espera un toque (`Entendido, continuar →`) y se desplaza
para que aviso y botón se vean completos.

### 5. La advertencia de AINE solo salía en rojo
Quien se queda en casa con dengue leve es justo quien se automedica ibuprofeno
para la fiebre; en verde y amarillo nunca veía la advertencia.
**Arreglo:** el bloque *No tomes estos medicamentos* aparece en los tres niveles.

### 6. "Vuelve a urgencias si..." era la quinta viñeta de una lista plana
60 palabras seguidas, mismo gris que el consejo de tomar líquidos. Es la línea
que decide si alguien llega a tiempo.
**Arreglo:** sale de la lista y se destaca en un bloque ámbar propio.

### 7. Tres colores de marca no pasaban contraste AA
Texto blanco sobre turquesa `#08B9A7` daba **2,49:1** (se necesita 4,5:1); sobre
rojo `#ED493F`, **3,75:1**; la pestaña activa `#069184`, **3,90:1**.
**Arreglo:** variantes solo para texto (`--turquesa-accion #067F72`,
`--rojo-accion #D13A31`, `--turquesa-texto #05786C`). Los fondos suaves, bordes
e insignias siguen con el tono original: la semántica del color no cambia.

### 8. El foco se perdía en cada avance automático
Al tocar `Sí` el botón desaparece y el foco cae al `<body>`: quien navega con
teclado o lector de pantalla pierde el hilo en cada pregunta. Tampoco había
estilo de foco propio.
**Arreglo:** el foco pasa al título de la tarjeta nueva, y hay un anillo
turquesa `:focus-visible` en toda la app.

### 9. Territorio medía 10.927 px de alto en el móvil
120 municipios en una sola lista: 13 pantallas de desplazamiento.
**Arreglo:** 12 visibles y el resto tras un desplegable. La página bajó a
**3.099 px**.

### 10. La alerta de Territorio hablaba de un municipio ajeno
Sin selección, el panel abre en el municipio de mayor riesgo del país: alguien
de Cali leía *"¡Atención! Agustín Codazzi..."* como si fuera su alerta.
**Arreglo:** cuando no hay municipio elegido, el banner lo dice —
*"Municipio con mayor riesgo hoy"*.

### 11. Valeria no tenía qué mostrar en urgencias
El brief lo pedía ("tarjeta final clara para mostrar en urgencias") y no existía.
**Arreglo:** en rojo, un desplegable *Tarjeta para mostrar en urgencias* con
signos detectados, día de fiebre, rango de edad, condiciones y municipio. Sin
nombre ni documento.

### 12. Detalles de texto y de caché
- Viñetas que se leían `• - Dolor de barriga` (las reglas devuelven `- ` como
  viñeta de texto plano): se limpia al pintar.
- La primera línea del mensaje repetía el título (`Ve a urgencias ahora` dos
  veces): se omite.
- Tildes faltantes en el aviso clínico, la pestaña *Guía rápida* y el pie.
- `anticipad.css` y `anticipad.js` se sirven con `?v=<versión>`: sin eso, un
  teléfono que ya abrió la app se queda con el JavaScript viejo.
- Placeholder del buscador de municipio recortado a *"Municipio o código DANE"*
  y la lista rápida ahora dice qué es (*"Los más consultados"*).

## Lo que ya estaba bien y no se tocó

- Una sola pregunta protagonista por pantalla, 21 px, lenguaje cotidiano.
- Avance automático al tocar `Sí`/`No` con realce turquesa (Julián) y `← Atrás`
  siempre visible (Doña Martha).
- Botones de 56–62 px de alto: por encima del mínimo táctil.
- Selector `Para mí` / `Para un familiar` que cambia la persona gramatical de
  todas las preguntas.
- Consentimiento integrado bajo el botón, sin casillas bloqueantes; cero PII en
  el formulario y en el JSON que se envía.
- Aviso clínico en el layout base: una pantalla nueva no puede olvidarlo.
- Camino sin JavaScript (`/formulario`) con las mismas reglas.
- Procedencia de cada cifra dicha por pieza (modelo, clima simulado, reportes
  ciudadanos), no en bloque.

## Lo que queda pendiente (no bloquea la demo)

1. **El flujo son 14 preguntas, no 10**, y el brief promete "menos de 45
   segundos". Con avance automático son ~50–70 s reales. O se ajusta la promesa
   o se agrupan las cuatro tarjetas de la fase 3.
2. **Sin telemetría.** No hay forma de medir cuántos abandonan, en qué tarjeta,
   ni cuánto tarda la evaluación. Sin eso, la siguiente iteración se diseña a
   ciegas.
3. **`¿Estás embarazada?` se pregunta a todo el rango 5–64 años.** `No aplica`
   lo resuelve, pero es una pregunta de más para la mitad de la gente.
4. **"Mañana te preguntaremos de nuevo cómo sigues"** aparece en el mensaje de
   resultado antes de que la persona active el seguimiento: promete algo que
   todavía no es cierto. El texto vive en las reglas (Equipo B).
5. **El texto de consentimiento de la cookie de seguimiento es provisional**
   (marcado como pendiente en `textos_formulario.py`).
6. **Guía rápida mide 3.193 px** en el móvil. Es una página de consulta, pero un
   índice pegajoso ayudaría.

## Riesgos si se envía sin lo pendiente

- Sin telemetría no se sabrá si el flujo de 14 tarjetas pierde gente a mitad de
  camino, que es exactamente la hipótesis que el rediseño quiso resolver.
- La promesa de "45 segundos" en materiales de la demo no coincide con el flujo
  real: es una expectativa que la app no cumple.
