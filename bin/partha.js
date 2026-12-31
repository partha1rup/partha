#!/usr/bin/env node
/* Partha CLI for Node: run any .partha file anywhere Node runs.
   Full native/WASM compilation stays in the Python + LLVM compiler. */
"use strict";
const fs = require("fs");
const path = require("path");
const { runPartha, version } = require("../js/partha.js");

function usage() {
  console.log(`Partha ${version} - write code in simple English, Hindi, or Hinglish

Usage:
  partha hello.partha                 Run a .partha file
  partha run hello.partha             Run a .partha file
  partha check hello.partha           Check a .partha file
  partha build hi.partha --target web -o dist
                                      Build the website from a .partha file
  partha new my-app                   Create a new Partha project
  partha --version`);
}

function readSource(file) {
  if (!file) { console.error("error: give a .partha file name"); process.exit(1); }
  return fs.readFileSync(file, "utf8");
}

function main(argv) {
  const args = argv.slice(2);
  if (!args.length || args[0] === "--help" || args[0] === "-h") return usage();
  if (args[0] === "--version" || args[0] === "-v") return console.log("partha " + version);

  let command = args[0];
  let file = args[1];
  if (command.toLowerCase().endsWith(".partha")) { file = command; command = "run"; }

  try {
    if (command === "new") {
      const name = file || "my-app";
      if (fs.existsSync(name)) { console.error(`error: '${name}' already exists`); process.exit(1); }
      fs.mkdirSync(name, { recursive: true });
      fs.writeFileSync(path.join(name, "hello.partha"),
        '#!/usr/bin/env partha\nbhasha hinglish\n\nnaam ko "Partha" yaad rakho\nbolo "Hello doston, main {naam} hun"\n');
      fs.writeFileSync(path.join(name, "README.md"),
        `# ${name}\n\nRun it:\n\n\`\`\`bash\npartha hello.partha\n\`\`\`\n`);
      return console.log(`Created Partha project ${name} with hello.partha`);
    }
    if (command === "check") {
      runPartha(readSource(file));
      return console.log(`${file}: OK`);
    }
    if (command === "run") {
      const result = runPartha(readSource(file));
      result.output.forEach((line) => console.log(line));
      return;
    }
    if (command === "build") {
      const targetIndex = args.indexOf("--target");
      const target = targetIndex >= 0 ? args[targetIndex + 1] : "web";
      if (target !== "web") {
        console.error("error: the Node CLI builds --target web. Use the full Partha compiler for native/WASM.");
        process.exit(1);
      }
      const outIndex = args.indexOf("-o");
      const output = outIndex >= 0 ? args[outIndex + 1] : "dist";
      const result = runPartha(readSource(file));
      fs.mkdirSync(output, { recursive: true });
      const pageName = path.basename(file).replace(/\.partha$/i, "") + ".partha";
      fs.writeFileSync(path.join(output, pageName), result.html);
      return console.log(`Built ${path.join(output, pageName)} (web)`);
    }
    console.error(`error: unknown command '${command}'`);
    usage();
    process.exit(1);
  } catch (error) {
    console.error("error: " + error.message);
    process.exit(1);
  }
}

main(process.argv);
