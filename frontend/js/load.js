const loadForm = document.getElementById("load-form");
const loadStatus = document.getElementById("load-status");
const loadReport = document.getElementById("load-report");
const runsElement = document.getElementById("runs");

loadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = new FormData(loadForm);
  const fuente = data.get("fuente");
  loadStatus.textContent = "Procesando fichero...";
  loadReport.textContent = "Sin datos.";

  try {
    const report = await apiRequest(`/load/${encodeURIComponent(fuente)}`, {
      method: "POST",
      body: data,
    });
    loadStatus.textContent = `Carga completada: ${report.correctos} correctos, ${report.reparados} reparados, ${report.erroneos} erróneos.`;
    loadReport.textContent = JSON.stringify(report, null, 2);
    await loadRuns();
  } catch (error) {
    loadStatus.textContent = `Error: ${error.message}`;
  }
});

async function loadRuns() {
  try {
    const runs = await apiRequest("/load/runs?limit=10");
    runsElement.innerHTML = "";
    if (!runs.length) {
      const empty = document.createElement("li");
      empty.className = "empty";
      empty.textContent = "Sin cargas registradas.";
      runsElement.appendChild(empty);
      return;
    }
    for (const run of runs) {
      const item = document.createElement("li");
      item.className = "result";
      const title = document.createElement("h3");
      title.textContent = `${run.fuente} · ${run.estado}`;
      const detail = document.createElement("p");
      detail.className = "meta";
      detail.textContent = `${run.correctos}/${run.total} correctos · ${run.reparados} reparados · ${run.erroneos} erróneos`;
      const date = document.createElement("p");
      date.className = "contact";
      date.textContent = new Date(run.iniciada_en).toLocaleString();
      item.append(title, detail, date);
      runsElement.appendChild(item);
    }
  } catch (error) {
    runsElement.innerHTML = "";
    const failed = document.createElement("li");
    failed.className = "empty";
    failed.textContent = `No se pudo cargar el historial: ${error.message}`;
    runsElement.appendChild(failed);
  }
}

loadRuns();
