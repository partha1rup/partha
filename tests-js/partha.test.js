"use strict";
const test = require("node:test");
const assert = require("node:assert");
const fs = require("fs");
const path = require("path");
const { runPartha } = require("../js/partha.js");

const examples = path.join(__dirname, "..", "examples");
function runExample(name) {
  return runPartha(fs.readFileSync(path.join(examples, name), "utf8"));
}

test("hello.partha always runs first", () => {
  assert.deepStrictEqual(runExample("hello.partha").output, [
    "Hello doston, main Partha hun",
    "Digital skills seekho asaan bhasha mein"
  ]);
});

test("decision and repeat work in Hinglish", () => {
  const output = runExample("decision.partha").output;
  assert.strictEqual(output[0], "Tum vote kar sakte ho");
  assert.strictEqual(output.length, 6);
});

test("lists work", () => {
  assert.deepStrictEqual(runExample("skills.partha").output, [
    "Video Editing", "Canva", "AI Tools", "Video Editing, Canva, AI Tools", "3"
  ]);
});

test("hi.partha builds the form website", () => {
  const html = runExample("hi.partha").html;
  for (const text of ["Digital Platform Selection Form", "Your Full Name", "House Wife",
    "Submit on WhatsApp", "916001433476", "G-NS63570YDZ"]) {
    assert.ok(html.includes(text), text);
  }
});

test("landing page builds cards and links", () => {
  const html = runExample("landing-page.partha").html;
  assert.ok(html.includes("Marketing Package"));
  assert.ok(html.includes("https://tally.so/r/NqVa6l"));
});
