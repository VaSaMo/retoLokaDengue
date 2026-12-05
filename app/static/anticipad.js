/* ===========================================================================
   AnticipaD - flujo de tarjetas (una pregunta por pantalla)

   Lo que este archivo SI hace:
     - dibujar una pregunta a la vez, avanzar solo al tocar Si/No, volver atras,
       saltar las tarjetas que no aplican, y mandar las respuestas al servidor.

   Lo que este archivo NUNCA hace:
     - decidir si el resultado es rojo, amarillo o verde. Eso lo responde
       /api/evaluar con las reglas clinicas del Equipo B. Una segunda
       implementacion en JavaScript seria una segunda verdad clinica.
   =========================================================================== */

(function () {
  "use strict";

  var guionEl = document.getElementById("guion");
  if (!guionEl) return;

  var GUION = JSON.parse(guionEl.textContent);
  var TARJETAS = GUION.tarjetas;
  var TEXTOS = GUION.textos;

  /* Seguimiento diario: que preguntas ya no hacen falta.

     Lo calcula el SERVIDOR con la cookie `seguimiento`, que es httponly: este
     archivo no la lee ni la interpreta, solo recibe el resultado. Igual que con
     la clasificacion clinica, aqui no hay una segunda verdad. */
  var SG = GUION.seguimiento_estado || { activo: false, deducidos: [], lineas: [],
                                         pregunta_fiebre_ayer: true };
  var TEXTOS_SG = TEXTOS.cookie || {};

  function deduce(campo) {
    return (SG.deducidos || []).indexOf(campo) !== -1;
  }

  var elBienvenida = document.getElementById("bienvenida");
  var elFlujo = document.getElementById("flujo");

  // --- Iconos lineales -----------------------------------------------------
  var ICONOS = {
    abdomen: '<path d="M12 21a6 6 0 0 0 6-6c0-4-3-6.2-3-9 0 0-2.2 1.4-2.2 4 0-1.6-1-2.7-2.3-3.7 0 2.2-1.1 3.2-2.1 4.8A6.6 6.6 0 0 0 6 15a6 6 0 0 0 6 6Z"/>',
    vomito: '<path d="M7 4h10l-1 6a4 4 0 0 1-8 0Z"/><path d="M12 14v3M9.5 17.5l-1 2M14.5 17.5l1 2"/>',
    gota: '<path d="M12 3s6 6.6 6 10.4A6 6 0 0 1 6 13.4C6 9.6 12 3 12 3Z"/>',
    sueno: '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5Z"/><path d="M15 4h4l-4 4h4"/>',
    pulmon: '<path d="M12 4v9"/><path d="M12 10c-1-2-3-3-4.5-2.5C6 8 5 10 5 13.5S6.5 20 9 20c2 0 3-1.4 3-3.5Z"/><path d="M12 10c1-2 3-3 4.5-2.5C18 8 19 10 19 13.5S17.5 20 15 20c-2 0-3-1.4-3-3.5Z"/>',
    orina: '<path d="M8 3h8l-1.2 7.5a3 3 0 0 1-5.6 0Z"/><path d="M12 14v2.5M12 19v.01"/>',
    calendario: '<rect x="3" y="5" width="18" height="16" rx="4"/><path d="M8 3v4M16 3v4M3 11h18"/>',
    termometro: '<path d="M14 14V5a2 2 0 1 0-4 0v9a4 4 0 1 0 4 0Z"/><path d="M12 9v6"/>',
    persona: '<circle cx="12" cy="8" r="3.6"/><path d="M5 20c0-3.6 3.1-6.4 7-6.4s7 2.8 7 6.4"/>',
    pin: '<path d="M12 21s7-5.6 7-11a7 7 0 1 0-14 0c0 5.4 7 11 7 11Z"/><circle cx="12" cy="10" r="2.6"/>',
    embarazo: '<circle cx="12" cy="5" r="2.4"/><path d="M12 9c-2 0-3 1.4-3 3v9"/><path d="M12 11c3 0 4.5 2 4.5 4.2S15 19.5 12 19.5"/>',
    corazon: '<path d="M20.8 8.6a4.6 4.6 0 0 0-7.8-2.4L12 7.2l-1-1A4.6 4.6 0 0 0 3.2 8.6c0 4.4 6.3 8.3 8.4 9.6a.8.8 0 0 0 .8 0c2.1-1.3 8.4-5.2 8.4-9.6Z"/>',
    casa: '<path d="M4 11.5 12 4l8 7.5V20a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1Z"/><path d="M9.5 21v-6h5v6"/>',
    lista: '<path d="M8 6h12M8 12h12M8 18h12"/><path d="M4 6h.01M4 12h.01M4 18h.01"/>',
    /* Resultado. Antes eran los emoji 🚨 ⚠️ 🏠: se dibujan distinto en cada
       telefono y no se pueden teñir con el color del nivel. */
    urgencias: '<path d="M12 3.2 20.4 7v5.3c0 4.6-3.4 7.7-8.4 9.5-5-1.8-8.4-4.9-8.4-9.5V7Z"/><path d="M12 9.2v5.6M9.2 12h5.6"/>',
    vigilancia: '<path d="M12 4.2 2.9 20.2h18.2Z"/><path d="M12 10.4v3.8M12 17.2v.01"/>'
  };

  var ICONO_NIVEL = { rojo: "urgencias", amarillo: "vigilancia", verde: "casa" };

  function iconoResultado(nivel) {
    var d = ICONOS[ICONO_NIVEL[nivel] || "casa"];
    return '<div class="emoji" aria-hidden="true">' +
      '<svg viewBox="0 0 24 24">' + d + "</svg></div>";
  }

  function icono(clave) {
    var d = ICONOS[clave] || ICONOS.lista;
    return '<div class="pregunta-icono"><svg viewBox="0 0 24 24" aria-hidden="true">' + d + "</svg></div>";
  }

  // --- Estado --------------------------------------------------------------
  var estado = {
    para: "mi",
    tipo: "inicial",
    indice: 0,
    respuestas: {},   // id de tarjeta -> valor
    condiciones: [],
    sintomas: [],
    choque: [],
    municipio: null
  };

  function esPropia() { return estado.para === "mi"; }

  function texto(tarjeta, clave) {
    if (esPropia() && tarjeta[clave + "_mi"]) return tarjeta[clave + "_mi"];
    return tarjeta[clave] || "";
  }

  function etiquetaOpcion(opcion) {
    if (esPropia() && opcion.etiqueta_mi) return opcion.etiqueta_mi;
    return opcion.etiqueta;
  }

  // --- Que tarjetas aplican ------------------------------------------------
  function tarjetasActivas() {
    var sinFiebre = estado.respuestas.dia_fiebre === "0";
    var edad = estado.respuestas.edad;

    var seguimiento = estado.tipo === "seguimiento";

    var lista = TARJETAS.filter(function (t) {
      // Sin fiebre nunca: no tiene sentido preguntar si hay fiebre hoy ni la
      // fase 3, que existe para graduar el riesgo de una fiebre en curso.
      if (sinFiebre && (t.id === "fiebre_hoy" || t.fase === 3)) return false;
      if (t.id === "embarazo" && t.omitir_si_edad && t.omitir_si_edad.indexOf(edad) !== -1) return false;
      // El dia de enfermedad no se pregunta si sale del reporte anterior.
      if (seguimiento && t.id === "dia_fiebre" && deduce("dia_enfermedad")) return false;
      return true;
    });

    if (!seguimiento) return lista;

    // Con un hueco de dos dias o mas (o sin seguimiento activo) no se puede
    // calcular nada de ayer sin inventarlo: se pregunta.
    if (SG.pregunta_fiebre_ayer) {
      lista = lista.concat([TARJETA_FIEBRE_AYER]);
      // Preguntar "cuantos dias sin fiebre" a quien tiene fiebre hoy no tiene
      // sentido: las reglas lo cuentan como 0 de todos modos.
      if (estado.respuestas.fiebre_hoy === "no") lista = lista.concat([TARJETA_DIAS_SIN_FIEBRE]);
    }
    return lista.concat([TARJETA_EVOLUCION]);
  }

  var TARJETA_FIEBRE_AYER = {
    id: "fiebre_ayer",
    campo: "fiebre_ayer",
    tipo: "sino",
    fase: 2,
    icono: "termometro",
    pregunta: TEXTOS_SG.pregunta_fiebre_ayer || "¿Tuvo fiebre ayer?",
    pregunta_mi: TEXTOS_SG.pregunta_fiebre_ayer || "¿Tuviste fiebre ayer?"
  };

  var TARJETA_DIAS_SIN_FIEBRE = {
    id: "dias_sin_fiebre",
    campo: "dias_sin_fiebre",
    tipo: "opciones",
    fase: 2,
    icono: "calendario",
    pregunta: TEXTOS_SG.pregunta_dias_sin_fiebre || "¿Cuántos días seguidos lleva sin fiebre?",
    pregunta_mi: TEXTOS_SG.pregunta_dias_sin_fiebre || "¿Cuántos días seguidos llevas sin fiebre?",
    ayuda: SG.hubo_hueco ? TEXTOS_SG.pregunta_dias_sin_fiebre_ayuda : "",
    // Esta tarjeta solo aparece cuando hoy NO hay fiebre, asi que el minimo es
    // 1: hoy ya cuenta. Es la misma cuenta que hace el servidor al deducir.
    opciones: [
      { valor: "1", etiqueta: "Solo hoy" },
      { valor: "2", etiqueta: "2 días" },
      { valor: "3", etiqueta: "3 días" },
      { valor: "4", etiqueta: "4 días o más", ancha: true }
    ]
  };

  var TARJETA_EVOLUCION = {
    id: "evolucion",
    campo: "evolucion",
    tipo: "opciones",
    fase: 3,
    icono: "corazon",
    pregunta: "¿Cómo se siente hoy, comparado con ayer?",
    pregunta_mi: "¿Cómo te sientes hoy, comparado con ayer?",
    opciones: GUION.evoluciones.map(function (e) {
      return { valor: e.valor, etiqueta: e.etiqueta };
    })
  };

  // --- Utilidades de dibujo ------------------------------------------------
  function escapar(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  /* La lista de tarjetas se acorta sola: decir "no he tenido fiebre" quita la
     fase 3 entera. Antes el contador saltaba de "7 de 14" a "8 de 9" sin
     explicacion y la barra pegaba un brinco. Ahora la barra nunca retrocede y
     el salto se cuenta como lo que es: preguntas que la persona se ahorro. */
  var pctMaximo = 0;
  var totalPrevio = 0;
  var ahorradas = 0;

  function cabeceraProgreso(indice, total) {
    var pct = Math.max(5, Math.round((indice / total) * 100));
    if (pct < pctMaximo) pct = pctMaximo; else pctMaximo = pct;

    var nota = "";
    if (totalPrevio && total < totalPrevio) ahorradas = totalPrevio - total;
    totalPrevio = total;
    if (ahorradas > 0) {
      nota = '<p class="pildora-ahorro">Con tu respuesta nos ahorramos ' +
        ahorradas + (ahorradas === 1 ? " pregunta." : " preguntas.") + "</p>";
      ahorradas = 0;
    }

    return nota +
      '<div style="margin-bottom:14px">' +
        '<div class="progreso-fila">' +
          '<button type="button" class="btn-fantasma" id="atras">← Atrás</button>' +
          '<span class="paso">Pregunta ' + (indice + 1) + " de " + total + "</span>" +
        "</div>" +
        '<div class="progreso-barra"><div class="progreso-relleno" style="width:' + pct + '%"></div></div>' +
      "</div>";
  }

  function montar(html) {
    elBienvenida.classList.add("oculto");
    elFlujo.classList.remove("oculto");
    elFlujo.innerHTML = html;
    window.scrollTo({ top: 0, behavior: "smooth" });

    /* Con avance automatico el boton que se acaba de tocar desaparece y el
       foco se cae al <body>: quien navega con teclado o lector de pantalla
       pierde el hilo. Se lo pasamos al titulo de la tarjeta nueva. */
    var titulo = elFlujo.querySelector(".pregunta-texto, .resultado h2, h2");
    if (titulo) {
      titulo.setAttribute("tabindex", "-1");
      titulo.focus({ preventScroll: true });
    }
  }

  // --- Dibujo de cada tipo de tarjeta --------------------------------------
  function cuerpoSino(tarjeta) {
    var elegido = estado.respuestas[tarjeta.id];
    return '<div class="sino">' +
      ['si', 'no'].map(function (v) {
        var activa = elegido === v ? " elegida" : "";
        return '<button type="button" class="btn-sino' + activa + '" data-valor="' + v + '">' +
          (v === "si" ? "Sí" : "No") + "</button>";
      }).join("") +
      "</div>";
  }

  function cuerpoOpciones(tarjeta) {
    var elegido = estado.respuestas[tarjeta.id];
    var botones = tarjeta.opciones.map(function (o) {
      var clases = "opcion" + (o.ancha ? " ancha" : "") + (elegido === o.valor ? " elegida" : "");
      return '<button type="button" class="' + clases + '" data-valor="' + escapar(o.valor) + '"' +
        (o.aviso ? ' data-aviso="' + escapar(o.aviso) + '"' : "") + ">" +
        escapar(etiquetaOpcion(o)) + "</button>";
    }).join("");
    var cols = tarjeta.opciones.length > 6 ? " rejilla-3" : "";
    return '<div class="rejilla' + cols + '">' + botones + "</div>" +
      '<div id="aviso-opcion"></div>';
  }

  function cuerpoChequeos(tarjeta) {
    var marcados = tarjeta.id === "condiciones" ? estado.condiciones : estado.sintomas;
    var filas = tarjeta.opciones.map(function (o) {
      var activa = marcados.indexOf(o.valor) !== -1 ? " elegida" : "";
      return '<button type="button" class="chequeo' + activa + '" data-valor="' + escapar(o.valor) + '"' +
        (o.exclusiva ? ' data-exclusiva="1"' : "") + '>' +
        '<span class="caja" aria-hidden="true">✓</span>' + escapar(o.etiqueta) + "</button>";
    }).join("");
    return '<div class="chequeos">' + filas + "</div>" +
      '<div class="barra-accion">' +
        '<button type="button" class="btn btn-primario" id="continuar">' +
        'Continuar <span aria-hidden="true">→</span></button>' +
        (tarjeta.opcional ? '<button type="button" class="btn-fantasma" id="omitir">Omitir esta pregunta</button>' : "") +
      "</div>";
  }

  function cuerpoSinoDetalle(tarjeta) {
    var elegido = estado.respuestas[tarjeta.id];
    var html = cuerpoSino(tarjeta);
    if (elegido !== "si") return html;

    var filas = tarjeta.opciones.map(function (o) {
      var activa = estado.choque.indexOf(o.campo) !== -1 ? " elegida" : "";
      return '<button type="button" class="chequeo' + activa + '" data-campo="' + o.campo + '">' +
        '<span class="caja" aria-hidden="true">✓</span>' + escapar(etiquetaOpcion(o)) + "</button>";
    }).join("");

    return html +
      '<div style="margin-top:18px">' +
        '<p class="pregunta-ayuda" style="margin-bottom:10px"><strong>' +
          escapar(tarjeta.detalle_pregunta) + "</strong></p>" +
        '<div class="chequeos" id="detalle-choque">' + filas + "</div>" +
      "</div>" +
      '<div class="barra-accion">' +
        '<button type="button" class="btn btn-primario" id="continuar">' +
        'Continuar <span aria-hidden="true">→</span></button>' +
      "</div>";
  }

  function cuerpoMunicipio() {
    var m = estado.municipio;
    return '' +
      '<div class="buscador">' +
        '<label class="solo-lectores" for="q-municipio">Buscar municipio</label>' +
        '<input id="q-municipio" type="search" autocomplete="off" inputmode="search" ' +
          'placeholder="Municipio o código DANE">' +
        '<p class="mini sec" style="margin:12px 0 0">Los más consultados</p>' +
        '<ul class="resultados" id="resultados-municipio"></ul>' +
      "</div>" +
      '<div id="municipio-elegido">' + (m ? bloqueMunicipio(m) : "") + "</div>";
  }

  function bloqueMunicipio(m) {
    return '<div class="tarjeta plana" style="margin:16px 0 0;padding:16px">' +
      '<div style="font-weight:800;font-size:18px">' + escapar(m.nombre) + "</div>" +
      '<div class="chico sec" style="margin-bottom:10px">Código DANE ' + escapar(m.cod) + "</div>" +
      insignia(m.nivel) +
      "</div>" +
      '<div class="barra-accion">' +
      '<button type="button" class="btn btn-primario" id="continuar">' +
      'Continuar <span aria-hidden="true">→</span></button></div>';
  }

  var ETIQUETA_NIVEL = {
    alto: "Riesgo territorial alto",
    medio: "Riesgo territorial moderado",
    bajo: "Riesgo territorial bajo",
    sin_datos: "Sin datos suficientes"
  };

  function insignia(nivel) {
    return '<span class="insignia nivel-' + nivel + '">' +
      '<span class="punto" aria-hidden="true"></span>' +
      (ETIQUETA_NIVEL[nivel] || nivel) + "</span>";
  }

  // --- Pintar la tarjeta actual -------------------------------------------
  function pintar(historial) {
    var lista = tarjetasActivas();
    if (estado.indice >= lista.length) return enviar();

    if (historial === "push") history.pushState(marcaHistorial(), "");
    else if (historial === "reemplazar") history.replaceState(marcaHistorial(), "");

    var t = lista[estado.indice];
    var cuerpo =
      t.tipo === "sino" ? cuerpoSino(t) :
      t.tipo === "sino_detalle" ? cuerpoSinoDetalle(t) :
      t.tipo === "opciones" ? cuerpoOpciones(t) :
      t.tipo === "chequeos" ? cuerpoChequeos(t) :
      cuerpoMunicipio();

    montar(
      cabeceraProgreso(estado.indice, lista.length) +
      '<article class="pregunta">' +
        icono(t.icono) +
        '<h1 class="pregunta-texto">' + escapar(texto(t, "pregunta")) + "</h1>" +
        (t.ayuda ? '<p class="pregunta-ayuda">' + escapar(t.ayuda) + "</p>" : "") +
        cuerpo +
        bloqueDeducido(t) +
      "</article>"
    );

    conectar(t);
  }

  /* Lo deducido se muestra, no se esconde: es la unica forma de que alguien
     note que vamos contando mal su enfermedad. Va en la tarjeta de fiebre de
     hoy, que es la que reemplaza a la pregunta del dia. */
  function bloqueDeducido(t) {
    if (estado.tipo !== "seguimiento" || t.id !== "fiebre_hoy") return "";
    if (!SG.activo || !(SG.lineas || []).length) return "";
    return '<div style="margin-top:18px">' +
      SG.lineas.map(function (l) {
        return '<p class="pildora-info">' + escapar(l) + "</p>";
      }).join("") +
      '<button type="button" class="btn-fantasma" id="otra-persona" ' +
      'style="display:block;margin:6px auto 0">' +
      escapar(TEXTOS_SG.otra_persona || "Este reporte es de otra persona") +
      "</button></div>";
  }

  /* El telefono se comparte. Si el reporte es del conviviente, sus dias no son
     los del primer enfermo: se borra la cookie en el servidor y el flujo
     vuelve a preguntar todo. */
  function olvidarSeguimiento(despues) {
    fetch("/seguimiento/otra-persona", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}"
    })
      .then(function (r) { return r.json(); })
      .catch(function () { return { activo: false }; })
      .then(function () {
        SG = { activo: false, deducidos: [], lineas: [], pregunta_fiebre_ayer: true };
        if (despues) despues();
      });
  }

  /* ---- Historial del navegador -------------------------------------------
     El flujo vive entero en "/" y antes no tocaba `history`: en Android, el
     atras del sistema es un reflejo, y en la pregunta 11 de 14 sacaba de la
     app con las once respuestas perdidas. Cada tarjeta es ahora una entrada
     de historial, y el boton "← Atras" es el mismo gesto que el del sistema.
     La URL no cambia: el cuestionario no es compartible ni recuperable al
     recargar, y una respuesta clinica a medias no deberia serlo. */
  function marcaHistorial(extra) {
    var marca = { anticipad: true, tipo: estado.tipo, indice: estado.indice };
    if (extra) for (var k in extra) marca[k] = extra[k];
    return marca;
  }

  function mostrarBienvenida() {
    elFlujo.classList.add("oculto");
    elBienvenida.classList.remove("oculto");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function avanzar() {
    estado.indice += 1;
    pintar("push");
  }

  function retroceder() {
    // Un solo camino de vuelta: el del navegador. Asi el boton de la tarjeta
    // y el del sistema no pueden quedar en desacuerdo.
    history.back();
  }

  window.addEventListener("popstate", function (e) {
    var marca = e.state;
    if (!marca || !marca.anticipad) { mostrarBienvenida(); return; }
    estado.tipo = marca.tipo;
    estado.indice = marca.indice;
    if (marca.vista === "resultado") {
      if (ultimoResultado) pintarResultado(ultimoResultado, "ninguno");
      else mostrarBienvenida();
      return;
    }
    pintar();
  });

  // --- Eventos de cada tarjeta --------------------------------------------
  function conectar(t) {
    var atras = document.getElementById("atras");
    if (atras) atras.addEventListener("click", retroceder);

    if (t.tipo === "sino" || t.tipo === "sino_detalle") {
      elFlujo.querySelectorAll(".btn-sino").forEach(function (b) {
        b.addEventListener("click", function () {
          var v = b.getAttribute("data-valor");
          estado.respuestas[t.id] = v;
          if (t.tipo === "sino_detalle") {
            if (v === "no") { estado.choque = []; avanzar(); }
            else { pintar("reemplazar"); }   // despliega "¿cuál de estos?"
            return;
          }
          // Julian no quiere pulsar "Siguiente" cada vez: la tarjeta se
          // ilumina y avanza sola.
          b.classList.add("elegida");
          setTimeout(avanzar, 160);
        });
      });
    }

    if (t.tipo === "sino_detalle") {
      elFlujo.querySelectorAll("#detalle-choque .chequeo").forEach(function (b) {
        b.addEventListener("click", function () {
          var campo = b.getAttribute("data-campo");
          var i = estado.choque.indexOf(campo);
          if (i === -1) estado.choque.push(campo); else estado.choque.splice(i, 1);
          b.classList.toggle("elegida");
        });
      });
    }

    if (t.tipo === "opciones") {
      elFlujo.querySelectorAll(".opcion").forEach(function (b) {
        b.addEventListener("click", function () {
          estado.respuestas[t.id] = b.getAttribute("data-valor");
          elFlujo.querySelectorAll(".opcion").forEach(function (o) { o.classList.remove("elegida"); });
          b.classList.add("elegida");

          var clave = b.getAttribute("data-aviso");
          var caja = document.getElementById("aviso-opcion");
          if (clave && t.avisos && t.avisos[clave] && caja) {
            /* Dias 4 a 6: informacion clinica, no decoracion. Antes avanzaba
               sola a los 1,9 s: quien lee despacio nunca terminaba la frase.
               Ahora espera un toque. */
            caja.innerHTML = '<p class="pildora-info" role="status">' +
              escapar(t.avisos[clave]) + "</p>" +
              '<button type="button" class="btn btn-primario" style="margin-top:12px" ' +
              'id="continuar-aviso">Entendido, continuar ' +
              '<span aria-hidden="true">→</span></button>';
            var seguir = document.getElementById("continuar-aviso");
            seguir.addEventListener("click", avanzar);
            /* El aviso y su boton van juntos a la vista: una barra pegada
               abajo taparia justo el texto que hay que leer. */
            caja.scrollIntoView({ block: "end", behavior: "smooth" });
            seguir.focus({ preventScroll: true });
          } else {
            setTimeout(avanzar, 160);
          }
        });
      });
    }

    if (t.tipo === "chequeos") {
      var destino = t.id === "condiciones" ? "condiciones" : "sintomas";
      elFlujo.querySelectorAll(".chequeo").forEach(function (b) {
        b.addEventListener("click", function () {
          var v = b.getAttribute("data-valor");
          var exclusiva = b.getAttribute("data-exclusiva") === "1";
          if (exclusiva) {
            estado[destino] = [v];
            elFlujo.querySelectorAll(".chequeo").forEach(function (o) { o.classList.remove("elegida"); });
            b.classList.add("elegida");
            return;
          }
          // Marcar una condicion real desmarca "Ninguna".
          estado[destino] = estado[destino].filter(function (x) {
            return x !== "ninguna" && x !== "ninguno";
          });
          elFlujo.querySelectorAll('.chequeo[data-exclusiva="1"]').forEach(function (o) {
            o.classList.remove("elegida");
          });
          var i = estado[destino].indexOf(v);
          if (i === -1) estado[destino].push(v); else estado[destino].splice(i, 1);
          b.classList.toggle("elegida");
        });
      });
      var omitir = document.getElementById("omitir");
      if (omitir) omitir.addEventListener("click", function () { estado[destino] = []; avanzar(); });
    }

    if (t.tipo === "municipio") conectarBuscador();

    var continuar = document.getElementById("continuar");
    if (continuar) continuar.addEventListener("click", avanzar);

    var otra = document.getElementById("otra-persona");
    if (otra) otra.addEventListener("click", function () {
      otra.disabled = true;
      olvidarSeguimiento(function () {
        estado.indice = 0;
        estado.respuestas = {};
        estado.choque = [];
        pctMaximo = 0; totalPrevio = 0; ahorradas = 0;
        pintar("reemplazar");
      });
    });
  }

  // --- Buscador de municipio ----------------------------------------------
  function conectarBuscador() {
    var input = document.getElementById("q-municipio");
    var lista = document.getElementById("resultados-municipio");
    var temporizador = null;

    function dibujar(municipios) {
      lista.innerHTML = municipios.map(function (m) {
        return "<li><button type=\"button\" data-cod=\"" + m.cod + "\" data-nombre=\"" +
          escapar(m.nombre) + '" data-nivel="' + m.nivel + '">' +
          "<span>" + escapar(m.nombre) + "</span>" +
          '<span class="cod">' + m.cod + "</span></button></li>";
      }).join("");

      lista.querySelectorAll("button").forEach(function (b) {
        b.addEventListener("click", function () {
          estado.municipio = {
            cod: b.getAttribute("data-cod"),
            nombre: b.getAttribute("data-nombre"),
            nivel: b.getAttribute("data-nivel")
          };
          lista.innerHTML = "";
          input.value = estado.municipio.nombre;
          document.getElementById("municipio-elegido").innerHTML = bloqueMunicipio(estado.municipio);
          document.getElementById("continuar").addEventListener("click", avanzar);
        });
      });
    }

    function buscar(q) {
      fetch("/api/municipios?q=" + encodeURIComponent(q))
        .then(function (r) { return r.json(); })
        .then(function (d) { dibujar(d.municipios); })
        .catch(function () { lista.innerHTML = '<li class="chico sec" style="padding:10px">No se pudo buscar. Intenta de nuevo.</li>'; });
    }

    input.addEventListener("input", function () {
      clearTimeout(temporizador);
      temporizador = setTimeout(function () { buscar(input.value); }, 180);
    });

    dibujar(GUION.municipios_rapidos.map(function (m) {
      return { cod: m.cod, nombre: m.nombre, nivel: m.nivel };
    }));
  }

  // --- Envio al servidor ---------------------------------------------------
  function cargaUtil() {
    var r = estado.respuestas;
    var datos = { tipo_reporte: estado.tipo };

    TARJETAS.forEach(function (t) {
      if (t.tipo === "sino" && t.campo) datos[t.campo] = r[t.id];
    });

    // Pregunta agrupada de choque: solo se marcan los signos que la persona
    // confirmo, para que el mensaje no nombre uno que no tiene.
    ["sg_dificultad_respirar", "sg_piel_fria_palida", "sa_mareo_al_ponerse_de_pie"]
      .forEach(function (campo) {
        datos[campo] = (r.choque === "si" && estado.choque.indexOf(campo) !== -1) ? "si" : "no";
      });
    if (r.choque === "si" && estado.choque.length === 0) {
      // Dijo que si pero no preciso cual: se marcan los tres. Nunca se pierde
      // un signo de alarma por falta de detalle.
      datos.sg_dificultad_respirar = "si";
      datos.sg_piel_fria_palida = "si";
      datos.sa_mareo_al_ponerse_de_pie = "si";
    }

    if (r.dia_fiebre === "0") {
      datos.sin_fiebre_nunca = "si";
      datos.fiebre_hoy = "no";
    } else {
      // Sin dia_fiebre en el seguimiento, el dia lo calcula el servidor con el
      // reporte anterior. La fiebre de hoy se pregunta siempre.
      if (r.dia_fiebre) datos.dia_enfermedad = r.dia_fiebre;
      datos.fiebre_hoy = r.fiebre_hoy;
    }

    if (r.fiebre_ayer) datos.fiebre_ayer = r.fiebre_ayer;
    if (r.dias_sin_fiebre) datos.dias_sin_fiebre = r.dias_sin_fiebre;

    datos.rango_edad = r.edad;
    if (estado.municipio) datos.cod_dane_municipio = estado.municipio.cod;
    if (r.embarazo) datos.embarazo = r.embarazo;
    datos.riesgo_social = r.riesgo_social;
    datos.condiciones = estado.condiciones;
    datos.sintomas = estado.sintomas;
    if (r.evolucion) datos.evolucion = r.evolucion;

    return datos;
  }

  function enviar() {
    montar('<div class="tarjeta centro"><p class="sec">Evaluando tus respuestas…</p>' +
      '<div class="progreso-barra"><div class="progreso-relleno" style="width:70%"></div></div></div>');

    fetch("/api/evaluar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tipo_reporte: estado.tipo, respuestas: cargaUtil() })
    })
      .then(function (r) { return r.json(); })
      .then(pintarResultado)
      .catch(function () {
        montar('<div class="tarjeta"><h2>No pudimos evaluar</h2>' +
          '<p class="sec">Revisa tu conexión e inténtalo otra vez. Si tienes algún ' +
          'signo de alarma, no esperes: acude a un servicio de salud.</p>' +
          '<button type="button" class="btn btn-primario" id="reintentar">Reintentar</button></div>');
        var b = document.getElementById("reintentar");
        if (b) b.addEventListener("click", enviar);
      });
  }

  // --- Resultado -----------------------------------------------------------

  /* Las reglas devuelven algunas lineas con "- " al frente: son vinetas de
     texto plano. Dentro de un <li> se veian como "• - dolor de barriga". */
  function sinGuion(linea) {
    return String(linea).replace(/^[-–•]\s*/, "");
  }

  function esLineaDeUrgencias(linea) {
    return /urgencias de inmediato si aparece/i.test(linea);
  }

  function quitarEncabezado(linea) {
    var i = linea.indexOf(":");
    return i === -1 ? linea : linea.slice(i + 1).trim();
  }

  /* La advertencia de AINE no depende del nivel: quien se queda en casa con
     dengue leve es justo quien se automedica ibuprofeno para la fiebre. Antes
     solo aparecia en rojo, donde la persona ya va camino a urgencias. */
  function bloqueMedicamentos() {
    return '<div class="bloque-medicamentos">' +
      "<h3>No tomes estos medicamentos</h3>" +
      "<p style=\"margin:0\">Nada de <strong>ibuprofeno, aspirina, naproxeno ni diclofenaco</strong>. " +
      "En el dengue aumentan el riesgo de sangrado. Para la fiebre y el dolor, " +
      "acetaminofén (paracetamol) según la dosis del empaque.</p></div>";
  }

  /* Valeria llena la evaluacion por su mama y tiene que mostrar algo en
     urgencias. Un resumen corto, sin datos personales, listo para ensenar. */
  function tarjetaParaUrgencias(d) {
    var r = estado.respuestas;
    var filas = [];
    if (d.signos && d.signos.length) {
      filas.push(["Signos de alarma", d.signos.map(sinGuion).join(" · ")]);
    }
    if (r.dia_fiebre && r.dia_fiebre !== "0") {
      filas.push(["Día de fiebre", r.dia_fiebre === "7" ? "7 o más" : r.dia_fiebre]);
    }
    if (r.fiebre_hoy) filas.push(["Fiebre hoy", r.fiebre_hoy === "si" ? "Sí" : "No"]);
    if (r.edad) filas.push(["Rango de edad", r.edad]);
    if (estado.condiciones.length && estado.condiciones[0] !== "ninguna") {
      filas.push(["Condiciones", estado.condiciones.join(", ")]);
    }
    if (estado.municipio) filas.push(["Municipio", estado.municipio.nombre]);
    if (!filas.length) return "";

    return '<details class="tarjeta acordeon resumen-urgencias" style="margin-top:16px">' +
      "<summary>Tarjeta para mostrar en urgencias</summary>" +
      '<p class="chico sec">Lo que respondiste, resumido. Sin nombre ni documento.</p>' +
      "<dl>" + filas.map(function (f) {
        return "<dt>" + escapar(f[0]) + "</dt><dd>" + escapar(f[1]) + "</dd>";
      }).join("") + "</dl></details>";
  }

  var ultimoResultado = null;

  function pintarResultado(d, historial) {
    ultimoResultado = d;
    var html = '<section class="resultado res-' + d.nivel + '">' +
      '<div class="encabezado">' +
        iconoResultado(d.nivel) +
        "<h2>" + escapar(d.titulo) + "</h2>" +
      "</div>";

    if (d.nivel === "rojo") {
      html += '<a class="btn btn-rojo cta-urgencias" target="_blank" rel="noopener" ' +
        'href="https://www.google.com/maps/search/urgencias+mas+cercanas">' +
        'Ubicar urgencias cercanas <span aria-hidden="true">→</span></a>';
    }

    if (d.signos.length) {
      html += '<ul class="lista-signos">' + d.signos.map(function (s) {
        return "<li><span aria-hidden=\"true\">•</span><span>" + escapar(sinGuion(s)) + "</span></li>";
      }).join("") + "</ul>";
    }

    /* La primera linea de las reglas repite el titulo ("Ve a urgencias ahora.
       Nos dijiste:"). En texto plano es util; debajo de un <h2> que dice lo
       mismo, es ruido. */
    /* La linea de "cuando volver a urgencias" es la mas importante de la
       pantalla y venia como quinta vineta de una lista plana, con 60 palabras
       seguidas. Sale de la lista y se destaca. */
    var lineas = d.mensaje.filter(function (m) {
      return sinGuion(m).indexOf(d.titulo) !== 0;
    }).map(sinGuion);
    var vigilancia = lineas.filter(esLineaDeUrgencias);
    lineas = lineas.filter(function (m) { return !esLineaDeUrgencias(m); });

    html += "<ul>" + lineas.map(function (m) {
      return "<li>" + escapar(m) + "</li>";
    }).join("") + "</ul>";

    html += vigilancia.map(function (m) {
      return '<div class="bloque-vigilancia"><h3>Vuelve a urgencias si aparece ' +
        "alguno de estos</h3><p>" + escapar(quitarEncabezado(m)) + "</p></div>";
    }).join("");

    if (d.escalado.length) {
      html += d.escalado.map(function (m) {
        return '<p class="pildora-info">' + escapar(m) + "</p>";
      }).join("");
    }

    html += "</section>";

    html += bloqueMedicamentos();
    if (d.nivel === "rojo") html += tarjetaParaUrgencias(d);

    if (d.municipio) {
      html += '<div class="tarjeta plana" style="margin-top:16px">' +
        '<div class="chico sec">Tu municipio</div>' +
        '<div style="font-weight:800;font-size:17px;margin-bottom:8px">' +
          escapar(d.municipio.nombre) + "</div>" + insignia(d.municipio.nivel) +
        '<p class="mini sec" style="margin:10px 0 0">Probabilidad de brote a 2 semanas: ' +
          escapar(d.municipio.prob) + ". " +
          '<a href="/territorio?municipio=' + escapar(d.municipio.cod) + '">Ver el panel →</a></p>' +
        "</div>";
    }

    if (d.nivel !== "rojo") html += tarjetaSeguimiento(d);

    html += '<div style="margin-top:18px">' +
      '<button type="button" class="btn btn-secundario" id="ver-json">' +
        escapar(TEXTOS.seguimiento.ver_json) + "</button>" +
      '<button type="button" class="btn btn-fantasma" id="reiniciar" ' +
        'style="display:block;margin:10px auto 0">Hacer otra evaluación</button></div>';

    montar(html);
    if (historial !== "ninguno") {
      history.pushState(marcaHistorial({ vista: "resultado" }), "");
    }
    conectarResultado(d);
  }

  /* Seguimiento diario. Antes esta tarjeta era un mini formulario que pedia
     otra vez el dia, la fiebre y la evolucion en la misma pantalla del
     resultado. Ahora es una ACCION: activar el seguimiento guarda en este
     telefono los tres datos del reporte que se acaba de hacer, y manana el
     flujo los calcula en vez de preguntarlos de memoria.

     La cookie se crea solo aqui, al elegir seguir. Reportar una vez no
     significa querer seguimiento diario. */
  function tarjetaSeguimiento(d) {
    var sg = d.seguimiento || {};

    if (sg.terminado) {
      return '<section class="tarjeta plana" style="margin-top:16px">' +
        '<p class="chico sec" style="margin:0">' +
        escapar(TEXTOS_SG.terminado || "") + "</p></section>";
    }

    if (sg.activo) {
      return '<section class="tarjeta" id="seguimiento" style="margin-top:16px">' +
        "<h3 style=\"margin-top:0\">" + escapar(TEXTOS.seguimiento.titulo) + "</h3>" +
        (sg.lineas || []).map(function (l) {
          return '<p class="pildora-info">' + escapar(l) + "</p>";
        }).join("") +
        '<p class="chico sec" style="margin:0 0 10px">' +
        escapar(TEXTOS_SG.otra_persona_ayuda || "") + "</p>" +
        '<button type="button" class="btn btn-secundario" id="sg-otra">' +
        escapar(TEXTOS_SG.otra_persona || "") + "</button>" +
        '<div id="sg-salida"></div></section>';
    }

    if (!sg.activacion) return "";

    return '<section class="tarjeta" id="seguimiento" style="margin-top:16px">' +
      "<h3 style=\"margin-top:0\">" + escapar(TEXTOS.seguimiento.titulo) + "</h3>" +
      '<p class="chico sec">' + escapar(TEXTOS.seguimiento.subtitulo) + "</p>" +
      '<p class="chico sec" style="margin:0 0 12px">' +
      escapar(TEXTOS_SG.activar_ayuda || "") + "</p>" +
      '<button type="button" class="btn btn-turquesa" id="sg-activar">' +
      escapar(TEXTOS_SG.activar || "") + "</button>" +
      '<div id="sg-salida"></div></section>';
  }

  function conectarResultado(d) {
    var verJson = document.getElementById("ver-json");
    if (verJson) verJson.addEventListener("click", function () { abrirModal(d.json_anonimo); });

    var reiniciar = document.getElementById("reiniciar");
    if (reiniciar) reiniciar.addEventListener("click", function () {
      estado.indice = 0;
      estado.respuestas = {};
      estado.condiciones = [];
      estado.sintomas = [];
      estado.choque = [];
      estado.municipio = null;
      pctMaximo = 0; totalPrevio = 0; ahorradas = 0;
      ultimoResultado = null;
      elFlujo.innerHTML = "";
      history.pushState({ anticipad: false }, "");
      mostrarBienvenida();
    });

    var activar = document.getElementById("sg-activar");
    if (activar) activar.addEventListener("click", function () {
      var salida = document.getElementById("sg-salida");
      activar.disabled = true;
      fetch("/seguimiento/activar", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(d.seguimiento.activacion)
      })
        .then(function (r) { return r.json(); })
        .then(function (res) {
          if (!res.activo) throw new Error("no se activo");
          // Sin recargar la pagina, el flujo de seguimiento ya no tiene que
          // preguntar el dia: desde ahora sale de lo que se acaba de guardar.
          SG.activo = true;
          SG.deducidos = ["dia_enfermedad"];
          activar.remove();
          salida.innerHTML = '<div class="pildora-info" style="background:var(--turquesa-suave);' +
            'border-color:#C9EDE8;color:var(--azul)">' +
            escapar(TEXTOS_SG.activado || "") + "</div>";
        })
        .catch(function () {
          activar.disabled = false;
          salida.innerHTML = '<p class="pildora-info">No se pudo activar. Intenta de nuevo.</p>';
        });
    });

    var otra = document.getElementById("sg-otra");
    if (otra) otra.addEventListener("click", function () {
      var salida = document.getElementById("sg-salida");
      otra.disabled = true;
      olvidarSeguimiento(function () {
        otra.remove();
        salida.innerHTML = '<p class="pildora-info">' +
          escapar(TEXTOS_SG.otra_persona_listo || "") + "</p>";
      });
    });
  }

  // --- Modal del JSON anonimizado -----------------------------------------
  function abrirModal(datos) {
    if (!datos) return;
    var caja = document.createElement("div");
    caja.className = "modal";
    caja.innerHTML = '<div class="modal-caja" role="dialog" aria-modal="true" aria-label="JSON anonimizado">' +
      "<h3>Esto es exactamente lo que enviamos</h3>" +
      '<p class="chico sec">Sin nombre, documento, teléfono ni dirección. Solo el ' +
      "código del municipio y el rango de edad. Así viaja al Data Lakehouse.</p>" +
      "<pre>" + escapar(JSON.stringify(datos, null, 2)) + "</pre>" +
      '<button type="button" class="btn btn-primario" id="cerrar-modal">Cerrar</button></div>';
    document.body.appendChild(caja);
    caja.addEventListener("click", function (e) {
      if (e.target === caja || e.target.id === "cerrar-modal") caja.remove();
    });
  }

  // --- Arranque ------------------------------------------------------------
  document.querySelectorAll("[data-para]").forEach(function (b) {
    b.addEventListener("click", function () {
      estado.para = b.getAttribute("data-para");
      document.querySelectorAll("[data-para]").forEach(function (o) {
        o.classList.remove("activa");
        o.setAttribute("aria-pressed", "false");
      });
      b.classList.add("activa");
      b.setAttribute("aria-pressed", "true");
    });
  });

  document.getElementById("btn-empezar").addEventListener("click", function () {
    estado.tipo = "inicial";
    estado.indice = 0;
    pctMaximo = 0; totalPrevio = 0; ahorradas = 0;
    pintar("push");
  });

  document.getElementById("btn-seguimiento").addEventListener("click", function () {
    estado.tipo = "seguimiento";
    estado.indice = 0;
    pctMaximo = 0; totalPrevio = 0; ahorradas = 0;
    pintar("push");
  });
})();
