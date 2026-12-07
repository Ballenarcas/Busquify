// Mashup de navegación geográfica. Es independiente del buscador: al abrir la página pide a la API de
// búsqueda TODAS las entidades cargadas (GeoJSON) y las pinta; las búsquedas del formulario no lo
// cambian. Al pasar el ratón por un punto se muestra la información de esa entidad.
(() => {
  const vectorSource = new ol.source.Vector();
  const estilo = new ol.style.Style({
    image: new ol.style.Circle({
      radius: 6,
      fill: new ol.style.Fill({ color: "#5c6b54" }),
      stroke: new ol.style.Stroke({ color: "#ffffff", width: 1.5 }),
    }),
  });
  const estiloResaltado = new ol.style.Style({
    image: new ol.style.Circle({
      radius: 8,
      fill: new ol.style.Fill({ color: "#b5532f" }),
      stroke: new ol.style.Stroke({ color: "#ffffff", width: 2 }),
    }),
    zIndex: 1,
  });

  const map = new ol.Map({
    target: "map",
    layers: [
      new ol.layer.Tile({ source: new ol.source.OSM() }),
      new ol.layer.Vector({ source: vectorSource, style: estilo }),
    ],
    view: new ol.View({ center: ol.proj.fromLonLat([-3.7, 40.4]), zoom: 5 }),
  });
  // Vista inicial: la Península, Baleares y Canarias (las tres fuentes) en pantalla.
  map.getView().fit(ol.proj.transformExtent([-18.3, 27.4, 4.5, 43.9], "EPSG:4326", "EPSG:3857"), {
    padding: [24, 24, 24, 24],
  });

  const popupElement = document.getElementById("map-popup");
  const popup = new ol.Overlay({
    element: popupElement,
    positioning: "bottom-center",
    stopEvent: false,
    offset: [0, -10],
  });
  map.addOverlay(popup);

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function contenidoPopup(p) {
    const lineas = [
      AMBITO_NOMBRE[p.ambito] || p.ambito,
      p.direccion,
      [p.codigo_postal, p.localidad].filter(Boolean).join(" "),
      p.provincia,
      p.contacto,
      p.url,
    ].filter(Boolean);
    return `<strong>${escapeHtml(p.nombre)}</strong>`
      + lineas.map((l) => `<span>${escapeHtml(l)}</span>`).join("")
      + `<small>${escapeHtml(FUENTE_NOMBRE[p.fuente] || p.fuente)}</small>`;
  }

  // ------------------------------------------------------------ todos los puntos cargados
  const estado = document.getElementById("map-status");

  async function cargarPuntos() {
    try {
      const datos = await apiBusqueda("/search/geojson?limit=20000");
      vectorSource.clear();
      vectorSource.addFeatures(new ol.format.GeoJSON().readFeatures(datos, { featureProjection: "EPSG:3857" }));
      const n = datos.features.length;
      if (estado) estado.textContent = `${n} ${n === 1 ? "entidad cargada" : "entidades cargadas"} en el mapa.`;
    } catch (error) {
      if (estado) estado.textContent = `No se pudieron cargar los puntos del mapa: ${error.message}`;
    }
  }

  // ------------------------------------------------------------ información al pasar el ratón
  let resaltado = null;

  map.on("pointermove", (event) => {
    if (event.dragging) return;
    const feature = map.forEachFeatureAtPixel(event.pixel, (f) => f, { hitTolerance: 4 });
    if (feature === resaltado) return;
    if (resaltado) resaltado.setStyle(undefined);
    resaltado = feature || null;
    map.getTargetElement().style.cursor = feature ? "pointer" : "";
    if (!feature) {
      popupElement.classList.add("hidden");
      popup.setPosition(undefined);
      return;
    }
    feature.setStyle(estiloResaltado);
    popupElement.innerHTML = contenidoPopup(feature.getProperties());
    popupElement.classList.remove("hidden");
    // La ficha se abre hacia el lado con más espacio, para que no se corte en los bordes del mapa.
    const [ancho, alto] = map.getSize();
    const [x, y] = event.pixel;
    const vertical = y < alto / 2 ? "top" : "bottom";
    const horizontal = x < ancho / 3 ? "left" : x > (2 * ancho) / 3 ? "right" : "center";
    popup.setPositioning(`${vertical}-${horizontal}`);
    popup.setOffset([0, vertical === "top" ? 10 : -10]);
    popup.setPosition(feature.getGeometry().getCoordinates());
  });

  map.getViewport().addEventListener("mouseleave", () => {
    if (resaltado) resaltado.setStyle(undefined);
    resaltado = null;
    popupElement.classList.add("hidden");
    popup.setPosition(undefined);
  });

  cargarPuntos();
})();
