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

    resultsElement.appendChild(card);
  }
}

// Buscador: solo muestra la lista de resultados. Es independiente del mapa (map.js), que siempre
// enseña todas las entidades cargadas.
searchForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  searchStatus.textContent = "Buscando…";
  try {
    const payload = await apiBusqueda(`/search?${buildSearchParams()}`);
    await renderResults(payload);
  } catch (error) {
    searchStatus.textContent = `Error: ${error.message}`;
    resultsElement.innerHTML = "";
  }
});

const MENSAJE_INICIAL = "Introduce un filtro y pulsa Buscar entidades.";

searchForm.addEventListener("reset", () => {
  searchStatus.textContent = MENSAJE_INICIAL;
  resultsElement.innerHTML = "";
});
