// Peças do PDF: página, diagrama e estilo, com a mesma identidade da interface.
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, "../..");
const url = (...parts) => pathToFileURL(join(...parts)).href;
const font = (family, file) =>
  url(root, "node_modules/@fontsource-variable", family, "files", file);

export const image = (name, alt) =>
  `<img src="${url(here, "images", `${name}.jpg`)}" alt="${alt}">`;

export const list = (items) =>
  `<ul>${items.map((item) => `<li>${item}</li>`).join("")}</ul>`;

export const table = (head, rows) =>
  `<table><thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows
    .map((row) => `<tr>${row.map((cell) => `<td>${cell}</td>`).join("")}</tr>`)
    .join("")}</tbody></table>`;

export const card = (title, body, kind = "") =>
  `<div class="card ${kind}"><h3>${title}</h3>${body}</div>`;

// Diagramas: caixas em SVG. "person" marca onde uma pessoa decide.
export function box({ x, y, w = 200, h = 84, title, lines = [], kind = "" }) {
  const top = y + h / 2 - (lines.length * 17) / 2 + 5;
  return `<g class="box ${kind}"><rect x="${x}" y="${y}" width="${w}" height="${h}" rx="16"/>
    <text class="t" x="${x + w / 2}" y="${top}">${title}</text>
    ${lines.map((line, i) => `<text x="${x + w / 2}" y="${top + 18 + i * 16}">${line}</text>`).join("")}</g>`;
}

export function arrow(points, { label, at, dashed } = {}) {
  const path = points.map(([x, y], i) => `${i ? "L" : "M"}${x} ${y}`).join(" ");
  const text = label
    ? `<text class="label" x="${at[0]}" y="${at[1]}">${label}</text>`
    : "";
  return `<path class="arrow${dashed ? " dashed" : ""}" d="${path}" marker-end="url(#tip)"/>${text}`;
}

export const diagram = (height, parts, label) =>
  `<svg class="diagram" viewBox="0 0 1000 ${height}" role="img" aria-label="${label}">
    <defs><marker id="tip" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M1 1L9 5L1 9" fill="none" stroke="#66666b" stroke-width="1.6"/></marker></defs>
    ${parts.join("")}</svg>`;

// Passos em linhas de quatro ou cinco, na ordem de leitura.
export function flow(steps, { perRow = 4, y = 10, h = 92, gap = 60 } = {}) {
  const space = 44;
  const w = (1000 - space * (perRow - 1)) / perRow;
  const place = (i) => ({
    x: (i % perRow) * (w + space),
    y: y + Math.floor(i / perRow) * (h + gap),
  });
  const parts = steps.map((step, i) => box({ ...place(i), w, h, ...step }));
  for (let i = 1; i < steps.length; i++) {
    const from = place(i - 1);
    const to = place(i);
    if (from.y === to.y)
      parts.push(
        arrow([
          [from.x + w, from.y + h / 2],
          [to.x - 2, to.y + h / 2],
        ]),
      );
    else {
      const middle = from.y + h + gap / 2;
      parts.push(
        arrow([
          [from.x + w / 2, from.y + h],
          [from.x + w / 2, middle],
          [to.x + w / 2, middle],
          [to.x + w / 2, to.y - 2],
        ]),
      );
    }
  }
  return { parts, place, w, h };
}

export const style = `
@font-face{font-family:Inter;src:url("${font("inter", "inter-latin-opsz-normal.woff2")}");font-weight:100 900}
@font-face{font-family:Voice;src:url("${font("source-serif-4", "source-serif-4-latin-opsz-normal.woff2")}");font-weight:200 900}
@page{size:297mm 210mm;margin:0}
*{box-sizing:border-box;margin:0;padding:0}
html{-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{font:400 10.2pt/1.5 Inter;color:#1d1d1f;font-optical-sizing:auto}
.page{position:relative;width:297mm;height:210mm;padding:15mm 18mm 16mm;background:#f5f5f7;overflow:hidden;break-after:page;display:flex;flex-direction:column}
.page:last-child{break-after:auto}
.body{flex:1;min-height:0;display:flex;flex-direction:column;gap:5mm}
h1{font-size:25pt;line-height:1.1;font-weight:600;letter-spacing:-.022em}
.lead{font-size:12pt;line-height:1.45;color:#66666b;margin:1.6mm 0 5.5mm;max-width:240mm;text-wrap:pretty}
h3{font-size:10.6pt;line-height:1.3;font-weight:600;margin-bottom:1mm}
footer{position:absolute;left:18mm;right:18mm;bottom:7mm;display:flex;justify-content:space-between;font-size:8pt;color:#66666b}
a{color:inherit;text-decoration:none}
.card{background:#fff;border-radius:4.5mm;padding:4mm 5mm}
.card.warm{background:#fbeee8}
.card.caution{background:#fcefd3}
.grid{display:grid;gap:4mm}
.two{grid-template-columns:1fr 1fr}.three{grid-template-columns:repeat(3,1fr)}.wide{grid-template-columns:1.6fr 1fr}.grid>p{margin:0}
.notes{flex:1;max-height:30mm}.notes .card{background:none;border:.3mm dashed #b9b9c1}
ul{padding-left:4.2mm}li{margin-bottom:.9mm}li::marker{color:#d97757}
p+p{margin-top:1.8mm}
.muted{color:#66666b}
code{font:500 8.8pt/1.4 Consolas,monospace;color:#1d1d1f;overflow-wrap:anywhere}
.small{font-size:9pt;line-height:1.45}
img{display:block;width:100%;border-radius:3.5mm;border:.25mm solid #dcdce1}
.solo{display:grid;grid-template-columns:170mm 1fr;gap:7mm}
.solo .text{display:grid;gap:4mm;align-content:start}
table{width:100%;border-collapse:collapse;font-size:9.2pt;line-height:1.4}
th{text-align:left;font-weight:500;color:#66666b;padding:0 3mm 1.4mm 0}
td{border-top:.25mm solid #e3e3e8;padding:1.35mm 3mm 1.35mm 0;vertical-align:top}
td:first-child{font-weight:500}
.diagram{width:100%;display:block;flex:none}
.diagram text{font:400 12.2px Inter;fill:#66666b;text-anchor:middle}
.diagram .t{font-weight:600;font-size:14px;fill:#1d1d1f}
.diagram rect{fill:#fff;stroke:#d5d5db}
.diagram .person rect{fill:#b04d29;stroke:none}.diagram .person text,.diagram .person .t{fill:#fff}
.diagram .ai rect{fill:#fbeee8;stroke:#e9b9a5}
.diagram .zone rect{fill:none;stroke:#b9b9c1;stroke-dasharray:5 5}
.arrow{fill:none;stroke:#66666b;stroke-width:1.5}.dashed{stroke-dasharray:5 5}
.diagram .label{font-size:11.5px}
.zone-name{text-anchor:start!important}
.key{display:flex;gap:7mm;font-size:9pt;color:#66666b}
.key span::before{content:"";display:inline-block;width:3.2mm;height:3.2mm;border-radius:1mm;margin-right:1.8mm;vertical-align:-.4mm;background:var(--c);border:.25mm solid #d5d5db}
.voice{font-family:Voice;font-size:12pt;line-height:1.5}
.number{font-size:22pt;line-height:1.15;font-weight:600;letter-spacing:-.02em}
.toc{columns:3;column-gap:10mm}.toc div{break-inside:avoid;margin-bottom:4.5mm}
.toc a{display:flex;justify-content:space-between;border-top:.25mm solid #dcdce1;padding:1.2mm 0}
.toc a span:last-child{color:#66666b}
.cover h1{font-size:46pt;line-height:1.02;margin-top:44mm;width:120mm}
.cover .lead{width:98mm;font-size:14pt;margin-top:6mm}
.cover img{position:absolute;left:142mm;top:36mm;width:205mm;max-width:none}
.brand{display:flex;align-items:center;gap:3mm;font-weight:600;font-size:13pt}
.phones{display:grid;grid-template-columns:repeat(3,47mm) 1fr;gap:6mm}
`;
