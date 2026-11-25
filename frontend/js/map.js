window.BusquifyMap = (() => {
  let renderSequence = 0;
  const vectorSource = new ol.source.Vector();
  const vectorLayer = new ol.layer.Vector({
    source: vectorSource,
    style: new ol.style.Style({
      image: new ol.style.Circle({
        radius: 7,
        fill: new ol.style.Fill({ color: "#5c6b54" }),
        stroke: new ol.style.Stroke({ color: "#ffffff", width: 2 }),
      }),
    }),
  });

  const map = new ol.Map({
    target: "map",
    layers: [
      new ol.layer.Tile({ source: new ol.source.OSM() }),
      vectorLayer,
    ],
    view: new ol.View({
      center: ol.proj.fromLonLat([-3.7, 40.4]),
      zoom: 5,
    }),
  });

  const popupElement = document.getElementById("map-popup");
  const popup = new ol.Overlay({
    element: popupElement,
    positioning: "bottom-center",
    stopEvent: false,
    offset: [0, -8],
  });
  map.addOverlay(popup);
  // Vista inicial: la Península, Baleares y Canarias (las tres fuentes) en pantalla.
  map.getView().fit(ol.proj.transformExtent([-18.3, 27.4, 4.5, 43.9], "EPSG:4326", "EPSG:3857"), {
    padding: [24, 24, 24, 24],
  });

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function hasCoordinates(item) {
    return item.latitud != null && item.longitud != null;
  }

  function toFeature(item) {
    const feature = new ol.Feature({
      geometry: new ol.geom.Point(
        ol.proj.fromLonLat([item.longitud, item.latitud])
      ),
      nombre: item.nombre,
      municipio: item.localidad_nombre || "",
      fuente: item.fuente,
    });
    feature.setId(`${item.fuente}:${item.source_id}`);
    return feature;
  }

  async function geocodeEntity(item) {
    if (!item.id) return null;
    try {
      return await apiRequest(`/geocode/entities/${item.id}`, { method: "POST" });
    } catch (error) {
      console.warn("No se pudieron geocodificar los resultados de la búsqueda.", error);
      return null;
    }
  }

  // ------------------------------------------------------------ zona visible
  // Sin búsqueda activa, el mapa muestra las entidades de la zona visible y se actualiza al moverlo.
  let modoZona = true;
  let temporizadorZona;

  function bboxVisible() {
    const [minLon, minLat, maxLon, maxLat] = ol.proj.transformExtent(
      map.getView().calculateExtent(map.getSize()), "EPSG:3857", "EPSG:4326"
    );
    return [Math.max(minLon, -180), Math.max(minLat, -90), Math.min(maxLon, 180), Math.min(maxLat, 90)]
      .map((n) => n.toFixed(5))
      .join(",");
  }

  async function cargarZona() {
    if (!modoZona) return;
    const sequence = ++renderSequence;
    try {
      const datos = await apiRequest(`/search/geojson?bbox=${bboxVisible()}&limit=2000`);
      if (sequence !== renderSequence || !modoZona) return;
      vectorSource.clear();
      vectorSource.addFeatures(datos.features.map((f) => new ol.Feature({
        geometry: new ol.geom.Point(ol.proj.fromLonLat(f.geometry.coordinates)),
        nombre: f.properties.nombre,
        municipio: f.properties.localidad || "",
        fuente: f.properties.fuente,
      })));
      window.dispatchEvent(new CustomEvent("busquify:zona", { detail: datos.features.length }));
    } catch (error) {
      console.warn("No se pudieron cargar las entidades de la zona visible.", error);
    }
  }

  function explorarZona() {
    modoZona = true;
    popup.setPosition(undefined);
    cargarZona();
  }

  map.on("moveend", () => {
    clearTimeout(temporizadorZona);
    temporizadorZona = setTimeout(cargarZona, 250);
  });

  async function showEntities(items, onGeocodeProgress = () => {}) {
    modoZona = false;
    const sequence = ++renderSequence;
    vectorSource.clear();
    const valid = items.filter(hasCoordinates);
    vectorSource.addFeatures(valid.map(toFeature));
    if (valid.length) {
      fitToFeatures(valid);
    }

    const missing = items.filter((item) => !hasCoordinates(item));
    const candidates = missing;
    let geocoded = 0;
    let processed = 0;
    for (const item of candidates) {
      onGeocodeProgress(processed, candidates.length);
      const coordinates = await geocodeEntity(item);
      processed += 1;
      if (sequence !== renderSequence) {
        return { geocoded, unlocated: missing.length, mapped: vectorSource.getFeatures().length };
      }
      if (coordinates) {
        const located = { ...item, ...coordinates };
        vectorSource.addFeature(toFeature(located));
        geocoded += 1;
        if (vectorSource.getFeatures().length === 1) {
          focusEntity(located);
        }
      }
    }
    if (sequence === renderSequence && vectorSource.getFeatures().length) {
      fitToFeatures(vectorSource.getFeatures().map((feature) => {
        const coordinate = ol.proj.toLonLat(feature.getGeometry().getCoordinates());
        return { longitud: coordinate[0], latitud: coordinate[1] };
      }));
    }
    return {
      geocoded,
      unlocated: Math.max(0, missing.length - geocoded),
      mapped: vectorSource.getFeatures().length,
    };
  }

  function fitToFeatures(items) {
    if (items.length === 1) {
      const [item] = items;
      map.getView().animate({
        center: ol.proj.fromLonLat([item.longitud, item.latitud]),
        zoom: 15,
        duration: 400,
      });
      return;
    }
    const extent = vectorSource.getExtent();
    map.getView().fit(extent, {
      padding: [60, 60, 60, 60],
      maxZoom: 14,
      duration: 400,
    });
  }

  async function focusEntity(item) {
    let located = item;
    if (!hasCoordinates(located)) {
      const coordinates = await geocodeEntity(item);
      if (!coordinates) return;
      located = { ...item, ...coordinates };
      if (!vectorSource.getFeatureById(`${item.fuente}:${item.source_id}`)) {
        vectorSource.addFeature(toFeature(located));
      }
    }
    map.getView().animate({
      center: ol.proj.fromLonLat([located.longitud, located.latitud]),
      zoom: 15,
      duration: 500,
    });
  }

  map.on("singleclick", (event) => {
    const feature = map.forEachFeatureAtPixel(event.pixel, (candidate) => candidate);
    if (!feature) {
      popup.setPosition(undefined);
      return;
    }
    popupElement.innerHTML = `<strong>${escapeHtml(
      feature.get("nombre")
    )}</strong><span>${escapeHtml(feature.get("municipio"))}</span><small>${escapeHtml(
      FUENTE_NOMBRE[feature.get("fuente")] || feature.get("fuente")
    )}</small>`;
    popup.setPosition(event.coordinate);
  });

  return { showEntities, focusEntity, explorarZona };
})();
