const searchForm = document.getElementById("search-form");
const resultsElement = document.getElementById("results");
const searchStatus = document.getElementById("search-status");

function buildSearchParams() {
  const params = new URLSearchParams();
  new FormData(searchForm).forEach((value, key) => {
    const text = String(value).trim();
    if (text) params.set(key, text);
  });
  params.set("size", "100");
  return params;
}

function buildAddress(item) {
  return [item.direccion, item.codigo_postal, item.localidad_nombre, item.provincia_nombre]
    .filter(Boolean)
    .join(", ");
}

async function renderResults(payload) {
  searchStatus.textContent = `${payload.total} entidades encontradas (mostrando ${payload.items.length})`;
  resultsElement.innerHTML = "";

  if (!payload.items.length) {
    const empty = document.createElement("li");
    empty.className = "empty";
    empty.textContent = "Sin resultados para los filtros indicados.";
    resultsElement.appendChild(empty);
    window.BusquifyMap.showEntities([]);
    return;
  }

  for (const item of payload.items) {
    const card = document.createElement("li");
    card.className = "result";

    const title = document.createElement("h3");
    title.textContent = item.nombre;
    card.appendChild(title);

    const tags = document.createElement("div");
    tags.className = "tags";
    for (const [texto, clase] of [
      [AMBITO_NOMBRE[item.ambito] || item.ambito, "tag tag--ambito"],
      [FUENTE_NOMBRE[item.fuente] || item.fuente, "tag"],
    ]) {
      if (!texto) continue;
      const tag = document.createElement("span");
      tag.className = clase;
      tag.textContent = texto;
      tags.appendChild(tag);
    }
    card.appendChild(tags);

    const address = buildAddress(item);
    if (address) {
      const line = document.createElement("p");
      line.textContent = address;
      card.appendChild(line);
    }

    const contact = [item.contacto, item.url].filter(Boolean);
    if (contact.length) {
      const line = document.createElement("p");
      line.className = "contact";
      line.textContent = contact.join(" · ");
      card.appendChild(line);
    }

    const button = document.createElement("button");
    button.type = "button";
    button.className = "link";
    button.textContent = "Ver en el mapa";
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await window.BusquifyMap.focusEntity(item);
      } finally {
        button.disabled = false;
      }
    });
    card.appendChild(button);

    resultsElement.appendChild(card);
  }

  const mapResult = await window.BusquifyMap.showEntities(payload.items, (done, total) => {
    if (total) {
      searchStatus.textContent = `Ubicando ${done + 1} de ${total} resultados sin coordenadas...`;
    }
  });
  searchStatus.textContent = `${payload.total} entidades encontradas (mostrando ${payload.items.length}) · ${mapResult.mapped} en el mapa`;
  if (mapResult.unlocated) searchStatus.textContent += ` · ${mapResult.unlocated} sin ubicación`;
}

searchForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  busquedaActiva = true;
  searchStatus.textContent = "Buscando…";
  try {
    const payload = await apiRequest(`/search?${buildSearchParams()}`);
    await renderResults(payload);
  } catch (error) {
    searchStatus.textContent = `Error: ${error.message}`;
    resultsElement.innerHTML = "";
  }
});

let busquedaActiva = false;
const MENSAJE_INICIAL = "Introduce un filtro y pulsa Buscar entidades, o mueve el mapa.";

searchForm.addEventListener("reset", () => {
  busquedaActiva = false;
  searchStatus.textContent = MENSAJE_INICIAL;
  resultsElement.innerHTML = "";
  window.BusquifyMap.explorarZona();
});

// Sin búsqueda activa, el estado cuenta las entidades de la zona visible del mapa.
window.addEventListener("busquify:zona", (event) => {
  if (busquedaActiva) return;
  const n = event.detail;
  searchStatus.textContent = `${n} ${n === 1 ? "entidad" : "entidades"} en la zona visible del mapa. Usa los filtros para buscar.`;
});
