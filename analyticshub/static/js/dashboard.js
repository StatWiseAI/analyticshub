document.addEventListener("DOMContentLoaded", () => {
  const palette = ["#e51b32", "#17191d", "#8c929a", "#c7cbd0", "#f28a98", "#555d68", "#b5bac1"];
  document.querySelectorAll(".chart[data-chart]").forEach(el => {
    const c = JSON.parse(el.dataset.chart), p = c.prefix || "";
    const layout = {paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
      font: {family: "DM Sans, sans-serif", color: "#777c83", size: 11},
      margin: {l: c.type === "hbar" ? 150 : 48, r: 15, t: 12, b: 48}, showlegend: c.type === "doughnut",
      legend: {orientation: "h", y: -.2}, xaxis: {gridcolor: "#eef0f2", automargin: true}, yaxis: {gridcolor: "#eef0f2", automargin: true}};
    let t;
    if (c.type === "doughnut") {
      t = {type: "pie", hole: .68, labels: c.labels, values: c.values, marker: {colors: palette}, textinfo: "none",
           hovertemplate: "%{label}<br>" + p + "%{value:,.0f}<extra></extra>"};
    } else if (c.type === "hbar") {
      t = {type: "bar", orientation: "h", x: c.values, y: c.labels, marker: {color: "#191b1f"},
           hovertemplate: "%{y}<br>" + p + "%{x:,.2~f}<extra></extra>"};
      layout.yaxis.autorange = "reversed";
    } else if (c.type === "line") {
      t = {type: "scatter", mode: "lines+markers", x: c.labels, y: c.values, line: {color: "#e51b32", width: 3},
           marker: {color: "#e51b32", size: 5}, fill: "tozeroy", fillcolor: "rgba(229,27,50,.06)",
           hovertemplate: "%{x}<br>" + p + "%{y:,.2~f}<extra></extra>"};
    } else {
      t = {type: "bar", x: c.labels, y: c.values, marker: {color: "#191b1f"}, hovertemplate: "%{x}<br>" + p + "%{y:,.2~f}<extra></extra>"};
    }
    Plotly.newPlot(el, [t], layout, {responsive: true, displayModeBar: false});
  });
  const f = document.getElementById("file");
  if (f) f.addEventListener("change", () => { document.getElementById("fname").textContent = f.files[0] ? f.files[0].name : "Choose a CSV or Excel file"; });
});
