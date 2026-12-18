const sourcesForm = document.getElementById("sources-form");
const todas = document.getElementById("todas");
const casillas = [...sourcesForm.querySelectorAll('input[name="fuente"]')];
const borrar = document.getElementById("borrar");
const verNavegador = document.getElementById("ver-navegador");
const loadForm = document.getElementById("load-form");
const loadStatus = document.getElementById("load-status");
const loadReport = document.getElementById("load-report");
const runsElement = document.getElementById("runs");

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

function renderReports(reports) {
  const texto = JSON.stringify(reports, null, 2);
  loadReport.innerHTML = "";
  loadReport.append(renderDescarga(texto), renderJson(texto));
  for (const report of reports) loadReport.appendChild(renderReport(report));
}

// Botón visible para descargar el informe de la carga (la respuesta tal cual de la API) en JSON.
function renderDescarga(texto) {
  const acciones = el("div", "actions");
  const descargar = el("button", "btn", "Descargar informe de carga (JSON)");
  descargar.type = "button";
  descargar.addEventListener("click", () => {
    const url = URL.createObjectURL(new Blob([texto], { type: "application/json" }));
    const enlace = el("a");
    enlace.href = url;
    enlace.download = `informe-carga-${new Date().toISOString().replace(/[:.]/g, "-")}.json`;
    enlace.click();
    URL.revokeObjectURL(url);
  });
  acciones.appendChild(descargar);
  return acciones;
}

// Muestra la respuesta tal cual de la API.
function renderJson(texto) {
  const detalles = el("details", "upload");
  detalles.appendChild(el("summary", null, "Ver JSON de la carga"));
  const pre = el("pre", null, texto);
  pre.style.cssText = "max-height:24rem;overflow:auto;white-space:pre-wrap";
  detalles.appendChild(pre);
  return detalles;
}

function renderReport(report) {
  const bloque = el("article", "informe");
  bloque.appendChild(el("h3", null, FUENTE_NOMBRE[report.fuente] || report.fuente));

  const stats = el("dl", "stats");
  for (const [label, value] of [
    ["Total", report.total],
    ["Correctos", report.correctos],
    ["Reparados", report.reparados],
    ["Erróneos", report.erroneos],
    ["Duplicados", report.duplicados ?? 0],
  ]) {
    const stat = el("div", "stat");
    stat.append(el("dt", null, label), el("dd", null, String(value)));
    stats.appendChild(stat);
  }
  bloque.appendChild(stats);

  const cuadra = report.total === report.correctos + report.erroneos + (report.duplicados ?? 0);
  bloque.appendChild(
    el("p", "check-line", cuadra
      ? "Total = correctos + erróneos + duplicados: cuadra."
      : "Atención: total ≠ correctos + erróneos + duplicados.")
  );

  if (!report.incidencias.length) {
    bloque.appendChild(el("p", "empty", "Sin incidencias."));
    return bloque;
  }

  // Primero los errores (registros rechazados), luego las reparaciones y los avisos.
  const orden = { error: 0, reparado: 1, aviso: 2 };
  const incidencias = [...report.incidencias].sort((a, b) => orden[a.severidad] - orden[b.severidad]);

  const wrap = el("div", "table-wrap");
  const table = el("table", "incidencias");
  const head = el("tr");
  for (const titulo of ["Severidad", "Registro", "Campo", "Detalle"]) head.appendChild(el("th", null, titulo));
  table.appendChild(el("thead")).appendChild(head);
  const body = table.appendChild(el("tbody"));
  for (const inc of incidencias) {
    const row = el("tr");
    const sev = el("td");
    sev.appendChild(el("span", `sev sev--${inc.severidad}`, inc.severidad));
    row.append(sev, el("td", null, inc.source_id || "—"), el("td", null, inc.campo || "—"), el("td", null, inc.mensaje));
    body.appendChild(row);
  }
  wrap.appendChild(table);
  bloque.appendChild(wrap);
  return bloque;
}

// ---------------------------------------------------------------- fuentes seleccionadas
function sincronizarTodas() {
  const marcadas = casillas.filter((c) => c.checked).length;
  todas.checked = marcadas === casillas.length;
  todas.indeterminate = marcadas > 0 && marcadas < casillas.length;
}

todas.addEventListener("change", () => {
  for (const c of casillas) c.checked = todas.checked;
});
for (const c of casillas) c.addEventListener("change", sincronizarTodas);

sourcesForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const fuentes = casillas.filter((c) => c.checked).map((c) => c.value);
  if (!fuentes.length) {
    loadStatus.textContent = "Selecciona al menos una fuente.";
    return;
  }
  const boton = sourcesForm.querySelector('button[type="submit"]');
  boton.disabled = true;
  loadStatus.textContent = `Cargando ${fuentes.map((f) => FUENTE_NOMBRE[f]).join(", ")}…`;
  try {
    const reports = await apiCarga("/load", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ fuentes, ver_navegador: verNavegador.checked }),
    });
    loadStatus.textContent = "Carga terminada.";
    renderReports(reports);
    await loadRuns();
  } catch (error) {
    loadStatus.textContent = `Error: ${error.message}`;
  } finally {
    boton.disabled = false;
  }
});

sourcesForm.addEventListener("reset", () => {
  loadStatus.textContent = "";
  todas.indeterminate = false;
});

borrar.addEventListener("click", async () => {
  if (!window.confirm("Se borrarán todas las entidades, localidades, provincias y el historial de cargas. ¿Continuar?")) {
    return;
  }
  borrar.disabled = true;
  try {
    const borradas = await apiCarga("/load", { method: "DELETE" });
    loadStatus.textContent = `Almacén borrado: ${borradas.entidades} entidades, ${borradas.localidades} localidades, ${borradas.provincias} provincias.`;
    loadReport.innerHTML = "";
    loadReport.appendChild(el("p", "empty", "El almacén está vacío."));
    await loadRuns();
  } catch (error) {
    loadStatus.textContent = `Error: ${error.message}`;
  } finally {
    borrar.disabled = false;
  }
});

loadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = new FormData(loadForm);
  const fuente = data.get("fuente");
  data.append("ver_navegador", verNavegador.checked);
  const boton = loadForm.querySelector('button[type="submit"]');
  boton.disabled = true;
  loadStatus.textContent = "Procesando el fichero…";

  try {
    const report = await apiCarga(`/load/${encodeURIComponent(fuente)}`, {
      method: "POST",
      body: data,
    });
    loadStatus.textContent = `Carga de ${FUENTE_NOMBRE[report.fuente] || report.fuente} completada.`;
    renderReports([report]);
    await loadRuns();
  } catch (error) {
    loadStatus.textContent = `Error: ${error.message}`;
  } finally {
    boton.disabled = false;
  }
});


async function loadRuns() {
  try {
    const runs = await apiCarga("/load/runs?limit=10");
    runsElement.innerHTML = "";
    if (!runs.length) {
      runsElement.appendChild(el("li", "empty", "Sin cargas registradas."));
      return;
    }
    for (const run of runs) {
      const item = el("li", "result run");
      item.append(
        el("h3", null, `${FUENTE_NOMBRE[run.fuente] || run.fuente} · ${run.estado}`),
        el("p", null, `${run.correctos} de ${run.total} correctos · ${run.reparados} reparados · ${run.erroneos} erróneos`),
        el("p", "contact", new Date(run.iniciada_en).toLocaleString("es-ES")),
      );
      runsElement.appendChild(item);
    }
  } catch (error) {
    runsElement.innerHTML = "";
    runsElement.appendChild(el("li", "empty", `No se pudo cargar el historial: ${error.message}`));
  }
}

loadRuns();
