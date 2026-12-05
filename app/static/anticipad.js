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
    lista: '<path d="M8 6h12M8 12h12M8 18h12"/><path d="M4 6h.01M4 12h.01M4 18h.01"/>'
  };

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

    var lista = TARJETAS.filter(function (t) {
      // Sin fiebre nunca: no tiene sentido preguntar si hay fiebre hoy ni la
      // fase 3, que existe para graduar el riesgo de una fiebre en curso.
      if (sinFiebre && (t.id === "fiebre_hoy" || t.fase === 3)) return false;
      if (t.id === "embarazo" && t.omitir_si_edad && t.omitir_si_edad.indexOf(edad) !== -1) return false;
      return true;
    });

    if (estado.tipo === "seguimiento") lista = lista.concat([TARJETA_EVOLUCION]);
    return lista;
  }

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

  function cabeceraProgreso(indice, total) {
    var pct = Math.max(5, Math.round((indice / total) * 100));
    return '' +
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
      '<button type="button" class="btn btn-primario" style="margin-top:16px" id="continuar">' +
      (tarjeta.opcional ? "Continuar" : "Continuar") + ' <span aria-hidden="true">→</span></button>' +
      (tarjeta.opcional ? '<button type="button" class="btn-fantasma" id="omitir" style="display:block;margin:8px auto 0">Omitir esta pregunta</button>' : "");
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
        '<button type="button" class="btn btn-primario" style="margin-top:14px" id="continuar">' +
        'Continuar <span aria-hidden="true">→</span></button>' +
      "</div>";
  }

  function cuerpoMunicipio() {
    var m = estado.municipio;
    return '' +
      '<div class="buscador">' +
        '<label class="solo-lectores" for="q-municipio">Buscar municipio</label>' +
        '<input id="q-municipio" type="search" autocomplete="off" inputmode="search" ' +
          'placeholder="Escribe el municipio o el código DANE">' +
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
      '<button type="button" class="btn btn-primario" style="margin-top:14px" id="continuar">' +
      'Continuar <span aria-hidden="true">→</span></button>';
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
  function pintar() {
    var lista = tarjetasActivas();
    if (estado.indice >= lista.length) return enviar();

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
      "</article>"
    );

    conectar(t);
  }

  function avanzar() {
    estado.indice += 1;
    pintar();
  }

  function retroceder() {
    if (estado.indice === 0) {
      elFlujo.classList.add("oculto");
      elBienvenida.classList.remove("oculto");
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    estado.indice -= 1;
    pintar();
  }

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
            else { pintar(); }   // despliega "¿cuál de estos?"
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
            // Dias 4 a 6: el aviso se queda en pantalla un momento antes de
            // avanzar. Es informacion clinica, no decoracion.
            caja.innerHTML = '<p class="pildora-info">' + escapar(t.avisos[clave]) + "</p>";
            setTimeout(avanzar, 1900);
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
    } else if (r.dia_fiebre) {
      datos.dia_enfermedad = r.dia_fiebre;
      datos.fiebre_hoy = r.fiebre_hoy;
    }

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
  var EMOJI = { rojo: "🚨", amarillo: "⚠️", verde: "🏠" };

  function bloqueMedicamentos() {
    return '<div class="bloque-medicamentos">' +
      "<h3>No tomes estos medicamentos</h3>" +
      "<p style=\"margin:0\">Nada de <strong>ibuprofeno, aspirina, naproxeno ni diclofenaco</strong>. " +
      "En el dengue aumentan el riesgo de sangrado. Para la fiebre y el dolor, " +
      "acetaminofén (paracetamol) según la dosis del empaque.</p></div>";
  }

  function pintarResultado(d) {
    var html = '<section class="resultado res-' + d.nivel + '">' +
      '<div class="encabezado">' +
        '<div class="emoji" aria-hidden="true">' + EMOJI[d.nivel] + "</div>" +
        "<h2>" + escapar(d.titulo) + "</h2>" +
      "</div>";

    if (d.signos.length) {
      html += '<ul class="lista-signos">' + d.signos.map(function (s) {
        return "<li><span aria-hidden=\"true\">•</span><span>" + escapar(s) + "</span></li>";
      }).join("") + "</ul>";
    }

    html += "<ul>" + d.mensaje.map(function (m) {
      return "<li>" + escapar(m) + "</li>";
    }).join("") + "</ul>";

    if (d.escalado.length) {
      html += d.escalado.map(function (m) {
        return '<p class="pildora-info">' + escapar(m) + "</p>";
      }).join("");
    }

    html += "</section>";

    if (d.nivel === "rojo") {
      html += bloqueMedicamentos();
      html += '<a class="btn btn-rojo" target="_blank" rel="noopener" ' +
        'href="https://www.google.com/maps/search/urgencias+mas+cercanas">' +
        'Ubicar urgencias cercanas <span aria-hidden="true">→</span></a>';
    }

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

    if (d.nivel !== "rojo") html += tarjetaSeguimiento();

    html += '<div style="margin-top:18px">' +
      '<button type="button" class="btn btn-secundario" id="ver-json">' +
        escapar(TEXTOS.seguimiento.ver_json) + "</button>" +
      '<button type="button" class="btn btn-fantasma" id="reiniciar" ' +
        'style="display:block;margin:10px auto 0">Hacer otra evaluación</button></div>';

    montar(html);
    conectarResultado(d);
  }

  function tarjetaSeguimiento() {
    var dias = [1, 2, 3, 4, 5, 6, 7].map(function (n) {
      return '<button type="button" class="pildora" data-dia="' + n + '">Día ' + n + "</button>";
    }).join("");

    return '<section class="tarjeta seguimiento-tarjeta" id="seguimiento">' +
      "<h3>" + escapar(TEXTOS.seguimiento.titulo) + "</h3>" +
      '<p class="chico sec">' + escapar(TEXTOS.seguimiento.subtitulo) + "</p>" +
      '<div class="seguimiento-paso"><span>' + escapar(TEXTOS.seguimiento.dia) + "</span>" +
        '<div class="pildoras" id="sg-dia">' + dias + "</div></div>" +
      '<div class="seguimiento-paso"><span>1. ' + escapar(TEXTOS.seguimiento.fiebre) + "</span>" +
        '<div class="sino" id="sg-fiebre">' +
          '<button type="button" class="btn-sino" data-valor="si">Sí</button>' +
          '<button type="button" class="btn-sino" data-valor="no">No</button></div></div>' +
      '<div class="seguimiento-paso"><span>2. ' + escapar(TEXTOS.seguimiento.signo_nuevo) + "</span>" +
        '<div class="sino" id="sg-signo">' +
          '<button type="button" class="btn-sino" data-valor="si">Sí</button>' +
          '<button type="button" class="btn-sino" data-valor="no">No</button></div></div>' +
      '<div class="seguimiento-paso"><span>3. ' + escapar(TEXTOS.seguimiento.evolucion) + "</span>" +
        '<div class="pildoras" id="sg-evolucion">' +
          GUION.evoluciones.map(function (e) {
            return '<button type="button" class="pildora" data-valor="' + e.valor + '">' +
              escapar(e.etiqueta) + "</button>";
          }).join("") + "</div></div>" +
      '<button type="button" class="btn btn-turquesa" id="sg-enviar">' +
        escapar(TEXTOS.seguimiento.enviar) + "</button>" +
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
      elFlujo.classList.add("oculto");
      elFlujo.innerHTML = "";
      elBienvenida.classList.remove("oculto");
      window.scrollTo({ top: 0, behavior: "smooth" });
    });

    var sg = { dia: null, fiebre: null, signo: null, evolucion: null };

    function grupo(id, campo, atributo) {
      var caja = document.getElementById(id);
      if (!caja) return;
      caja.querySelectorAll("button").forEach(function (b) {
        b.addEventListener("click", function () {
          caja.querySelectorAll("button").forEach(function (o) {
            o.classList.remove("elegida"); o.classList.remove("activa");
          });
          b.classList.add(b.classList.contains("pildora") ? "activa" : "elegida");
          sg[campo] = b.getAttribute(atributo);

          // Signo de alarma nuevo: se escala en el acto, sin esperar el envio.
          if (campo === "signo" && sg.signo === "si") escalarARojo();
        });
      });
    }

    grupo("sg-dia", "dia", "data-dia");
    grupo("sg-fiebre", "fiebre", "data-valor");
    grupo("sg-signo", "signo", "data-valor");
    grupo("sg-evolucion", "evolucion", "data-valor");

    var enviarSg = document.getElementById("sg-enviar");
    if (enviarSg) enviarSg.addEventListener("click", function () {
      var salida = document.getElementById("sg-salida");
      if (!sg.evolucion || !sg.fiebre || !sg.dia) {
        salida.innerHTML = '<p class="pildora-info">Marca el día, si hay fiebre hoy y cómo te sientes.</p>';
        return;
      }
      estado.tipo = "seguimiento";
      estado.respuestas.evolucion = sg.evolucion;
      estado.respuestas.fiebre_hoy = sg.fiebre;
      estado.respuestas.dia_fiebre = sg.dia;

      salida.innerHTML = '<p class="chico sec" style="margin-top:12px">Enviando…</p>';
      fetch("/api/evaluar", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tipo_reporte: "seguimiento", respuestas: cargaUtil() })
      })
        .then(function (r) { return r.json(); })
        .then(function (res) {
          if (res.nivel === "rojo") return pintarResultado(res);
          salida.innerHTML = '<div class="pildora-info" style="background:var(--turquesa-suave);' +
            'border-color:#C9EDE8;color:var(--azul)">' + escapar(TEXTOS.seguimiento.confirmacion) +
            '</div><button type="button" class="btn btn-secundario" style="margin-top:12px" id="sg-json">' +
            escapar(TEXTOS.seguimiento.ver_json) + "</button>";
          document.getElementById("sg-json").addEventListener("click", function () {
            abrirModal(res.json_anonimo);
          });
        })
        .catch(function () {
          salida.innerHTML = '<p class="pildora-info">No se pudo enviar. Intenta de nuevo.</p>';
        });
    });
  }

  function escalarARojo() {
    var salida = document.getElementById("sg-salida");
    if (!salida) return;
    salida.innerHTML = '<div class="resultado res-rojo" style="margin-top:14px">' +
      '<div class="encabezado"><div class="emoji" aria-hidden="true">🚨</div>' +
      "<h2>Acude a urgencias de inmediato</h2></div>" +
      "<p>Un signo de alarma nuevo cambia todo: no esperes al reporte de mañana.</p>" +
      "</div>" + bloqueMedicamentos() +
      '<a class="btn btn-rojo" target="_blank" rel="noopener" ' +
      'href="https://www.google.com/maps/search/urgencias+mas+cercanas">' +
      'Ubicar urgencias cercanas <span aria-hidden="true">→</span></a>' +
      '<button type="button" class="btn btn-secundario" id="precisar" style="margin-top:10px">' +
      "Precisar qué signo (6 preguntas)</button>";

    document.getElementById("precisar").addEventListener("click", function () {
      estado.tipo = "seguimiento";
      estado.indice = 0;
      estado.respuestas = { evolucion: "peor" };
      estado.choque = [];
      pintar();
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
    pintar();
  });

  document.getElementById("btn-seguimiento").addEventListener("click", function () {
    estado.tipo = "seguimiento";
    estado.indice = 0;
    pintar();
  });
})();
