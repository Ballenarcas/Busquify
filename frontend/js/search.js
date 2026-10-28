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

    const meta = document.createElement("p");
    meta.className = "meta";
    meta.textContent = [item.ambito, item.fuente].filter(Boolean).join(" · ");
    card.appendChild(meta);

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
    button.className = "link-button";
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
  searchStatus.textContent = "Buscando...";
  try {
    const payload = await apiRequest(`/search?${buildSearchParams()}`);
    await renderResults(payload);
  } catch (error) {
    searchStatus.textContent = `Error: ${error.message}`;
    resultsElement.innerHTML = "";
  }
});

searchForm.addEventListener("reset", () => {
  searchStatus.textContent = "Introduce filtros y pulsa Buscar.";
  resultsElement.innerHTML = "";
  window.BusquifyMap.showEntities([]);
});
