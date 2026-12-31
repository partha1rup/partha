#!/usr/bin/env node
/* Builds one standalone playground HTML file: editor + Partha engine +
   examples, no install and no server needed. Open it in any browser. */
"use strict";
const fs = require("fs");
const path = require("path");

const root = path.join(__dirname, "..");
const engine = fs.readFileSync(path.join(root, "js", "partha.js"), "utf8");
const exampleNames = ["hello.partha", "decision.partha", "skills.partha", "landing-page.partha", "hi.partha"];
const examples = {};
for (const name of exampleNames) {
  examples[name] = fs.readFileSync(path.join(root, "examples", name), "utf8");
}

const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Partha Playground - hello.partha</title>
<link rel="manifest" href="manifest.webmanifest">
<style>
  *{box-sizing:border-box} body{margin:0;font-family:Inter,system-ui,sans-serif;background:#0b0b0f;color:#fff}
  header{display:flex;flex-wrap:wrap;gap:12px;align-items:center;padding:16px 20px;background:#052e16}
  header h1{font-size:22px;margin:0} header p{margin:0;color:#bbf7d0;width:100%}
  select,button{font:inherit;font-weight:800;border-radius:999px;border:0;padding:11px 18px;cursor:pointer}
  button{background:#16a34a;color:#fff} button.secondary{background:#fff;color:#052e16}
  main{display:grid;grid-template-columns:1fr 1fr;gap:14px;padding:14px}
  @media(max-width:820px){main{grid-template-columns:1fr}}
  textarea{width:100%;min-height:520px;background:#111827;color:#e5e7eb;border:1px solid #374151;
    border-radius:16px;padding:16px;font:15px/1.6 ui-monospace,Menlo,Consolas,monospace}
  iframe{width:100%;min-height:520px;background:#fff;border:1px solid #374151;border-radius:16px}
  pre{background:#000;color:#4ade80;border-radius:16px;padding:16px;min-height:110px;white-space:pre-wrap}
  label{font-weight:800;display:block;margin:4px 0 8px}
</style>
</head>
<body>
<header>
  <h1>Partha Playground</h1>
  <select id="example" aria-label="Choose an example"></select>
  <button id="run" type="button">Run</button>
  <button id="download" class="secondary" type="button">Download .partha</button>
  <label style="margin:0">Open file <input id="open" type="file" accept=".partha,text/plain"></label>
  <p>Write code in simple English, Hindi, or Hinglish. It starts with hello.partha, always. No install needed.</p>
</header>
<main>
  <section>
    <label for="code">Your Partha code</label>
    <textarea id="code" spellcheck="false"></textarea>
    <label>Output</label>
    <pre id="output"></pre>
  </section>
  <section>
    <label>Website preview</label>
    <iframe id="preview" title="Partha website preview" sandbox="allow-scripts allow-forms allow-popups"></iframe>
  </section>
</main>
<script>${engine}</script>
<script>
var EXAMPLES = ${JSON.stringify(examples)};
var select = document.getElementById("example");
var code = document.getElementById("code");
var output = document.getElementById("output");
var preview = document.getElementById("preview");
Object.keys(EXAMPLES).forEach(function(name){
  var option = document.createElement("option");
  option.value = name; option.textContent = name;
  select.appendChild(option);
});
function loadExample(name){ code.value = EXAMPLES[name]; run(); }
function run(){
  try {
    var result = window.Partha.runPartha(code.value);
    output.textContent = result.output.join("\\n") || "(no output)";
    preview.srcdoc = result.html;
  } catch (error) {
    output.textContent = "Error: " + error.message;
  }
}
select.addEventListener("change", function(){ loadExample(select.value); });
document.getElementById("run").addEventListener("click", run);
document.getElementById("download").addEventListener("click", function(){
  var blob = new Blob([code.value], {type:"text/plain"});
  var link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = select.value || "hello.partha";
  link.click();
  URL.revokeObjectURL(link.href);
});
document.getElementById("open").addEventListener("change", function(event){
  var file = event.target.files[0];
  if (!file) return;
  file.text().then(function(text){ code.value = text; run(); });
});
loadExample("hello.partha");
if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
  navigator.serviceWorker.register("sw.js").catch(function(){});
}
if ("launchQueue" in window) {
  launchQueue.setConsumer(function(params){
    if (params.files && params.files.length) {
      params.files[0].getFile().then(function(file){
        return file.text();
      }).then(function(text){ code.value = text; run(); });
    }
  });
}
</script>
</body>
</html>
`;

const outputDir = path.join(root, "playground");
fs.mkdirSync(outputDir, { recursive: true });
fs.writeFileSync(path.join(outputDir, "playground.partha"), html);
console.log("Built playground/playground.partha");
