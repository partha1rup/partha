/* Partha Easy Mode engine for browsers and Node.
   The same .partha file runs in the playground, with npx, and with the
   full LLVM compiler. This engine covers Easy Mode: printing, variables,
   conditions, repeat, lists, pages, links, buttons, cards, and forms. */
(function (global) {
  "use strict";

  function escapeHtml(text) {
    return String(text).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function stripComment(line) {
    var inString = false;
    for (var i = 0; i < line.length; i++) {
      if (line[i] === '"' && line[i - 1] !== "\\") inString = !inString;
      if (line[i] === "#" && !inString) return line.slice(0, i).rstrip ? line.slice(0, i) : line.slice(0, i);
    }
    return line;
  }

  function parseTree(source) {
    var lines = [];
    source.replace(/\r\n?/g, "\n").split("\n").forEach(function (raw, index) {
      var line = stripComment(raw.expandTabs ? raw : raw.replace(/\t/g, "    "));
      if (!line.trim() || line.trim().indexOf("#!") === 0) return;
      if (/^<\/?script/i.test(line.trim())) return;
      var indent = line.length - line.replace(/^ +/, "").length;
      lines.push({ indent: indent, text: line.trim(), line: index + 1, children: [] });
    });
    var root = { indent: -1, text: "", children: [] };
    var stack = [root];
    lines.forEach(function (node) {
      while (stack.length > 1 && node.indent <= stack[stack.length - 1].indent) stack.pop();
      stack[stack.length - 1].children.push(node);
      stack.push(node);
    });
    return root.children;
  }

  function stringsIn(text) {
    var out = [], re = /"((?:\\.|[^"\\])*)"/g, match;
    while ((match = re.exec(text))) {
      out.push(match[1].replace(/\\n/g, "\n").replace(/\\"/g, '"').replace(/\\\\/g, "\\"));
    }
    return out;
  }

  function splitTopLevel(text, separator) {
    var parts = [], depth = 0, inString = false, start = 0;
    for (var i = 0; i < text.length; i++) {
      var ch = text[i];
      if (ch === '"' && text[i - 1] !== "\\") inString = !inString;
      if (inString) continue;
      if (ch === "(" || ch === "[") depth++;
      if (ch === ")" || ch === "]") depth--;
      if (depth === 0 && text.slice(i, i + separator.length) === separator) {
        parts.push(text.slice(start, i));
        start = i + separator.length;
        i = start - 1;
      }
    }
    parts.push(text.slice(start));
    return parts.map(function (part) { return part.trim(); }).filter(Boolean);
  }

  function evalExpr(expr, env) {
    expr = String(expr).trim();
    // Friendly comparisons: "umar 18 ya zyada hai" means umar >= 18.
    var friendly = expr.match(/^(.+?)\s+(-?\d+(?:\.\d+)?)\s+(ya zyada|se zyada|ya kam|se kam)\s+hai$/i);
    if (friendly) {
      var ops = { "ya zyada": ">=", "se zyada": ">", "ya kam": "<=", "se kam": "<" };
      expr = friendly[1] + " " + ops[friendly[3].toLowerCase()] + " " + friendly[2];
    }
    // String interpolation: "Hello {naam}" becomes a template string.
    expr = expr.replace(/"((?:\\.|[^"\\])*)"/g, function (_, body) {
      return "`" + body.replace(/`/g, "\\`").replace(/\{([A-Za-z_][A-Za-z0-9_]*)\}/g, "${$1}") + "`";
    });
    expr = expr
      .replace(/\baur\b/g, "&&")
      .replace(/\bya\b/g, "||")
      .replace(/\bnahi\b/g, "!")
      .replace(/\b(sach|haan)\b/g, "true")
      .replace(/\bjhooth\b/g, "false")
      .replace(/\blen\s*\(/g, "__len(")
      .replace(/\bstr\s*\(/g, "String(")
      .replace(/\bint\s*\(/g, "__int(");
    var helpers = {
      __len: function (value) { return value.length; },
      __int: function (value) { return parseInt(value, 10); },
      abs: Math.abs, min: Math.min, max: Math.max
    };
    var scope = Object.assign({}, helpers, env);
    var names = Object.keys(scope).filter(function (name) { return /^[A-Za-z_$][A-Za-z0-9_$]*$/.test(name); });
    var fn = new Function(names.join(","), "return (" + expr + ");");
    return fn.apply(null, names.map(function (name) { return scope[name]; }));
  }

  function evalDisplay(expr, env) {
    return splitTopLevel(expr, " aur ").map(function (part) {
      var value = evalExpr(part, env);
      return Array.isArray(value) ? value.join(", ") : String(value);
    }).join(" ");
  }

  function runPartha(source) {
    var env = {};
    var output = [];
    var page = {
      title: "Partha App", analytics: "", badge: "", heading: "",
      lede: [], privacy: "", steps: [], body: [], form: null, scripts: []
    };
    var buttonCount = 0;

    function addText(text, style) {
      if (page.form) return;
      if (style === "privacy") { page.privacy = text; return; }
      if (style === "bold") { page.lede.push("<strong>" + escapeHtml(text) + "</strong>"); return; }
      if (page.badge && !page.body.length && page.lede.length < 3 && page.heading) {
        page.lede.push(escapeHtml(text));
      } else {
        page.body.push('<p class="body-text">' + escapeHtml(text) + "</p>");
      }
      output.push(text);
    }

    function parseForm(node) {
      var form = {
        title: stringsIn(node.text)[0] || "Your details", whatsapp: "",
        firstLine: "", lastLine: "", fields: [], submit: "Submit",
        after: "", secure: ""
      };
      node.children.forEach(function (child) {
        var text = child.text, values = stringsIn(text);
        if (/^whatsapp par bhejo/i.test(text)) form.whatsapp = values[0] || "";
        else if (/^message ki pehli line/i.test(text)) form.firstLine = values[0] || "";
        else if (/^message ki aakhri line/i.test(text)) form.lastLine = values[0] || "";
        else if (/^submit button banao/i.test(text)) form.submit = values[0] || "Submit";
        else if (/^submit ke baad text/i.test(text)) form.after = values[0] || "";
        else if (/^secure text dikhao/i.test(text)) form.secure = values[0] || "";
        else if (/^(field|choice) banao/i.test(text)) {
          var field = {
            label: values[0] || "", type: /^choice/i.test(text) ? "choice" : "text",
            placeholder: "", hint: "", error: "", messageName: "",
            minLength: null, maxLength: null, minValue: null, maxValue: null, options: []
          };
          child.children.forEach(function (detail) {
            var d = detail.text, dv = stringsIn(d), num;
            if (/^type\s+/i.test(d)) field.type = d.split(/\s+/)[1].toLowerCase();
            else if (/^placeholder/i.test(d)) field.placeholder = dv[0] || "";
            else if (/^hint/i.test(d)) field.hint = dv[0] || "";
            else if (/^galti par bolo/i.test(d)) field.error = dv[0] || "";
            else if (/^message mein naam/i.test(d)) field.messageName = dv[0] || "";
            else if (/^option/i.test(d)) field.options.push(dv[0] || "");
            else if ((num = d.match(/^kam se kam\s+(\d+)/i))) field.minLength = Number(num[1]);
            else if ((num = d.match(/^zyada se zyada\s+(\d+)/i))) field.maxLength = Number(num[1]);
            else if ((num = d.match(/^(?:umar|value|range)\s+(\d+)\s+se\s+(\d+)/i))) {
              field.minValue = Number(num[1]); field.maxValue = Number(num[2]);
            }
          });
          form.fields.push(field);
        }
      });
      return form;
    }

    function execute(nodes) {
      for (var i = 0; i < nodes.length; i++) {
        var node = nodes[i], text = node.text, values = stringsIn(text), match;
        try {
          if (/^(bhasha|language)\s+/i.test(text)) continue;
          if ((match = text.match(/^page banao\s+(.+)$/i)) || (match = text.match(/^make page\s+(.+)$/i))) {
            page.title = values[0] || match[1]; continue;
          }
          if (/^analytics lagao/i.test(text)) { page.analytics = values[0] || ""; continue; }
          if (/^badge dikhao/i.test(text)) { page.badge = values[0] || ""; output.push(page.badge); continue; }
          if (/^step dikhao/i.test(text)) { page.steps.push(values); continue; }
          if (/^form banao/i.test(text)) { page.form = parseForm(node); continue; }
          if (/^(badi heading|heading) dikhao/i.test(text)) {
            var heading = evalDisplay(text.replace(/^(badi heading|heading) dikhao\s+/i, ""), env);
            if (!page.heading) page.heading = heading;
            else page.body.push('<h2 class="section-title">' + escapeHtml(heading) + "</h2>");
            output.push(heading); continue;
          }
          if (/^bold text dikhao/i.test(text)) { addText(evalDisplay(text.replace(/^bold text dikhao\s+/i, ""), env), "bold"); continue; }
          if (/^privacy text dikhao/i.test(text)) { addText(evalDisplay(text.replace(/^privacy text dikhao\s+/i, ""), env), "privacy"); continue; }
          if (/^text dikhao/i.test(text)) { addText(evalDisplay(text.replace(/^text dikhao\s+/i, ""), env), ""); continue; }
          if (/^section banao/i.test(text)) {
            page.body.push('<h2 class="section-title">' + escapeHtml(values[0] || "") + "</h2>");
            output.push(values[0] || ""); continue;
          }
          if (/^card banao/i.test(text)) {
            page.body.push('<article class="package-card"><h3>' + escapeHtml(values[0] || "") +
              '</h3><p class="price">' + escapeHtml(values[1] || "") + "</p><p>" +
              escapeHtml(values[2] || "") + "</p></article>");
            output.push((values[0] || "") + " - " + (values[1] || "")); continue;
          }
          if (/^link banao/i.test(text)) {
            var url = "#", newTab = false;
            node.children.forEach(function (child) {
              if (/^jaye\s+/i.test(child.text)) url = child.text.replace(/^jaye\s+/i, "").trim();
              if (/naye tab/i.test(child.text)) newTab = true;
            });
            if (!/^(https?:\/\/|mailto:|tel:)/i.test(url)) throw new Error("Unsafe link: " + url);
            page.body.push('<p class="link-row"><a class="cta-link" href="' + escapeHtml(url) + '"' +
              (newTab ? ' target="_blank" rel="noopener noreferrer"' : "") + ">" + escapeHtml(values[0] || "Link") + "</a></p>");
            output.push((values[0] || "Link") + ": " + url); continue;
          }
          if (/^button banao/i.test(text)) {
            buttonCount++;
            var fnName = "parthaButton" + buttonCount, actions = [];
            node.children.forEach(function (child) {
              var action = child.text.replace(/^click par\s+/i, "");
              var msg = action.match(/^message dikhao\s+(.+)$/i);
              var inc = action.match(/^([A-Za-z_][A-Za-z0-9_]*)\s+mein\s+(.+?)\s+jodo$/i);
              if (msg) actions.push("alert(" + JSON.stringify(evalDisplay(msg[1], env)) + ");");
              else if (inc) actions.push("window.__parthaState." + inc[1] + " += " + Number(evalExpr(inc[2], env)) +
                "; document.querySelectorAll('[data-partha-var=\"" + inc[1] + "\"]').forEach(function(el){el.textContent=window.__parthaState." + inc[1] + ";});");
            });
            page.body.push('<button type="button" onclick="' + fnName + '()">' + escapeHtml(values[0] || "Button") + "</button>");
            page.scripts.push("function " + fnName + "(){" + actions.join("") + "}");
            output.push("[Button] " + (values[0] || "")); continue;
          }
          if ((match = text.match(/^(?:agar|if)\s+(.+?)\s*:?$/i))) {
            var elseNode = nodes[i + 1] && /^(nahi to|else)\s*:?$/i.test(nodes[i + 1].text) ? nodes[i + 1] : null;
            if (evalExpr(match[1], env)) execute(node.children);
            else if (elseNode) execute(elseNode.children);
            if (elseNode) i++;
            continue;
          }
          if (/^(nahi to|else)\s*:?$/i.test(text)) continue;
          if ((match = text.match(/^(\d+)\s+baar\s+dohrao/i))) {
            for (var r = 0; r < Number(match[1]); r++) execute(node.children);
            continue;
          }
          if ((match = text.match(/^([A-Za-z_][A-Za-z0-9_]*)\s+mein\s+ye\s+rakho$/i))) {
            env[match[1]] = node.children.map(function (child) { return evalExpr(child.text, env); });
            continue;
          }
          if ((match = text.match(/^har\s+([A-Za-z_][A-Za-z0-9_]*)\s+ke\s+liye$/i))) {
            var list = env[match[1] + "s"] || env[match[1]] || [];
            list.forEach(function (item) { env[match[1]] = item; execute(node.children); });
            continue;
          }
          if ((match = text.match(/^([A-Za-z_][A-Za-z0-9_]*)\s+ko\s+(.+?)\s+(?:yaad\s+)?rakho$/i))) {
            env[match[1]] = evalExpr(match[2], env); continue;
          }
          if ((match = text.match(/^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+)$/))) {
            env[match[1]] = evalExpr(match[2], env); continue;
          }
          if ((match = text.match(/^([A-Za-z_][A-Za-z0-9_]*)\s+mein\s+(.+?)\s+jodo$/i))) {
            env[match[1]] = Number(env[match[1]] || 0) + Number(evalExpr(match[2], env)); continue;
          }
          if ((match = text.match(/^(?:bolo|dikhao|print|show|say|likho)\s+(.+)$/i))) {
            output.push(evalDisplay(match[1], env)); continue;
          }
          if (/^fn\s+/i.test(text) || /^struct\s+/i.test(text) || /^extern\s+/i.test(text)) {
            throw new Error("Core Partha functions/structs need the full LLVM compiler. Easy Mode runs everywhere.");
          }
          // A bare expression, shown like a print for beginners.
          output.push(evalDisplay(text, env));
        } catch (error) {
          throw new Error("Line " + node.line + ": " + error.message + "  [" + text + "]");
        }
      }
    }

    execute(parseTree(source));
    return { output: output, html: renderPage(page, env), title: page.title, env: env };
  }

  function renderPage(page, env) {
    var analytics = page.analytics ?
      '<script async src="https://www.googletagmanager.com/gtag/js?id=' + escapeHtml(page.analytics) + '"></script>' +
      "<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}" +
      "gtag('js',new Date());gtag('config'," + JSON.stringify(page.analytics) + ");</script>" : "";
    var state = {};
    Object.keys(env).forEach(function (key) { if (typeof env[key] === "number") state[key] = env[key]; });

    if (page.form) return renderForm(page, analytics);

    var heading = page.heading ?
      '<h1 class="hero-title">' + escapeHtml(page.heading) + "</h1>" : "";
    var lede = page.lede.length ? '<p class="lead">' + page.lede.join("<br>") + "</p>" : "";
    return "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">" +
      '<meta name="viewport" content="width=device-width, initial-scale=1"><title>' +
      escapeHtml(page.title) + "</title>" + analytics + "<style>" + PAGE_CSS + "</style></head><body>" +
      '<main class="card">' + heading + lede + page.body.join("\n") +
      '<p id="message" role="status"></p></main><script>window.__parthaState=' +
      JSON.stringify(state) + ";" + page.scripts.join("\n") + "</script></body></html>";
  }

  function renderForm(page, analytics) {
    var form = page.form;
    var fields = form.fields.map(function (field, index) {
      var id = "q" + (index + 1);
      var error = '<p class="err" id="err-' + id + '">' + escapeHtml(field.error || "Please fill this field.") + "</p>";
      if (field.type === "choice") {
        var choices = field.options.map(function (option, optionIndex) {
          var oid = id + "-" + (optionIndex + 1);
          return '<span class="choice"><input type="radio" id="' + oid + '" name="' + id + '" value="' +
            escapeHtml(option) + '" autocomplete="off"><label class="pill" for="' + oid +
            '"><span class="key">' + String.fromCharCode(65 + optionIndex) + "</span>" + escapeHtml(option) + "</label></span>";
        }).join("");
        return '<fieldset id="fs-' + id + '"><legend class="q">' + escapeHtml(field.label) +
          ' <span class="req">*</span></legend><div class="choices">' + choices + "</div>" + error + "</fieldset>";
      }
      var inputType = field.type === "whatsapp" ? "tel" : field.type;
      var input = '<input type="' + escapeHtml(inputType) + '" id="' + id + '" name="' + id +
        '" placeholder="' + escapeHtml(field.placeholder) + '" autocomplete="off"' +
        (field.maxLength ? ' maxlength="' + field.maxLength + '"' : "") +
        (field.minValue !== null ? ' min="' + field.minValue + '"' : "") +
        (field.maxValue !== null ? ' max="' + field.maxValue + '"' : "") + " required>";
      if (field.type === "whatsapp") input = '<div class="phone-wrap"><span class="cc">+91</span>' + input + "</div>";
      return '<div class="field"><label class="q" for="' + id + '">' + escapeHtml(field.label) +
        ' <span class="req">*</span></label>' +
        (field.hint ? '<p class="hint">' + escapeHtml(field.hint) + "</p>" : "") + input + error + "</div>";
    }).join("\n");

    var config = {
      whatsappNumber: form.whatsapp, messageFirstLine: form.firstLine,
      messageLastLine: form.lastLine,
      formName: page.title.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, ""),
      fields: form.fields.map(function (field, index) {
        return {
          id: "q" + (index + 1), type: field.type,
          messageName: field.messageName || field.label,
          minLength: field.minLength, minValue: field.minValue, maxValue: field.maxValue
        };
      })
    };
    var after = form.after ? '<p class="after">' +
      escapeHtml(form.after).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>") + "</p>" : "";
    var steps = page.steps.length ? '<ol class="steps">' + page.steps.map(function (step, i) {
      return '<li><span class="n">' + (i + 1) + "</span><div><b>" + escapeHtml(step[0] || "") +
        "</b><span>" + escapeHtml(step[1] || "") + "</span></div></li>";
    }).join("") + "</ol>" : "";

    return "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">" +
      '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">' +
      '<meta name="color-scheme" content="light dark"><link rel="icon" href="favicon.png"><title>' +
      escapeHtml(page.title) + "</title>" + analytics +
      '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>' +
      '<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@500;600;700;800&family=Sora:wght@700;800&display=swap" rel="stylesheet">' +
      "<style>" + FORM_CSS + "</style></head><body><main class=\"wrap\"><div class=\"layout\">" +
      '<section class="panel" aria-label="About this form">' +
      (page.badge ? '<span class="badge">' + escapeHtml(page.badge) + "</span>" : "") +
      "<h1>" + escapeHtml(page.heading || page.title) + '</h1><p class="lede">' + page.lede.join("<br>") + "</p>" +
      steps +
      (page.privacy ? '<p class="privacy"><span>' + escapeHtml(page.privacy) + "</span></p>" : "") +
      '</section><section class="card"><div class="progress-row"><span class="t">' + escapeHtml(form.title) +
      '</span><span class="c" id="progressText">0 of ' + form.fields.length + ' answered</span></div>' +
      '<div class="track"><div class="fill" id="progressFill"></div></div>' +
      '<div class="summary" id="summary" role="alert"></div>' +
      '<form id="leadForm" autocomplete="off" novalidate>' +
      '<div class="hp" aria-hidden="true"><label>Leave this empty<input type="text" id="hpField" tabindex="-1" autocomplete="off"></label></div>' +
      fields +
      '<button type="submit" class="submit" id="submitBtn">' + escapeHtml(form.submit) + "</button>" +
      after +
      (form.secure ? '<p class="secure-line">' + escapeHtml(form.secure) + "</p>" : "") +
      "</form></section></div></main><script>(" + formScript.toString() + ")(" +
      JSON.stringify(config) + ");</script></body></html>";
  }

  function formScript(CONFIG) {
    var form = document.getElementById("leadForm");
    var summary = document.getElementById("summary");
    var fill = document.getElementById("progressFill");
    var progressText = document.getElementById("progressText");
    function el(field) { return document.getElementById(field.id); }
    function radio(field) {
      var checked = form.querySelector('input[name="' + field.id + '"]:checked');
      return checked ? checked.value : "";
    }
    function cleanPhone(v) {
      var d = (v || "").replace(/\D/g, "");
      if (d.length === 12 && d.indexOf("91") === 0) d = d.slice(2);
      if (d.length === 11 && d.charAt(0) === "0") d = d.slice(1);
      return d;
    }
    function value(field) {
      if (field.type === "choice") return radio(field);
      if (field.type === "whatsapp") return "+91 " + cleanPhone(el(field).value);
      if (field.type === "number") return String(parseInt(el(field).value, 10));
      return el(field).value.trim();
    }
    function valid(field) {
      if (field.type === "choice") return !!radio(field);
      var v = el(field).value.trim();
      if (field.type === "whatsapp") return /^[6-9]\d{9}$/.test(cleanPhone(v));
      if (field.type === "number") {
        var n = parseInt(v, 10);
        return !isNaN(n) && (field.minValue === null || n >= field.minValue) &&
          (field.maxValue === null || n <= field.maxValue);
      }
      return v.length >= (field.minLength || 1);
    }
    function showError(field, show) {
      document.getElementById("err-" + field.id).classList.toggle("show", show);
      var fs = document.getElementById("fs-" + field.id);
      if (fs) fs.classList.toggle("invalid", show); else el(field).classList.toggle("invalid", show);
    }
    function progress() {
      var done = CONFIG.fields.filter(valid).length;
      fill.style.width = Math.round(done / CONFIG.fields.length * 100) + "%";
      progressText.textContent = done + " of " + CONFIG.fields.length + " answered";
    }
    form.addEventListener("input", function (e) {
      CONFIG.fields.forEach(function (field) {
        var fs = document.getElementById("fs-" + field.id);
        if ((el(field) === e.target || (fs && fs.contains(e.target))) && valid(field)) showError(field, false);
      });
      summary.classList.remove("show"); progress();
    });
    form.addEventListener("change", progress);
    CONFIG.fields.forEach(function (field) {
      if (field.type === "whatsapp") el(field).addEventListener("input", function () {
        this.value = this.value.replace(/[^\d+ ]/g, "");
      });
    });
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      if (document.getElementById("hpField").value) return;
      var firstBad = null, bad = 0;
      CONFIG.fields.forEach(function (field) {
        var ok = valid(field); showError(field, !ok);
        if (!ok) { bad++; if (!firstBad) firstBad = field; }
      });
      if (bad) {
        summary.textContent = bad === 1 ? "One answer needs attention — please check the highlighted field."
          : bad + " answers need attention — please check the highlighted fields.";
        summary.classList.add("show");
        var fs = document.getElementById("fs-" + firstBad.id);
        var target = fs ? fs.querySelector("input") : el(firstBad);
        if (target) { target.focus(); target.scrollIntoView({ behavior: "smooth", block: "center" }); }
        return;
      }
      var lines = [];
      if (CONFIG.messageFirstLine) lines.push(CONFIG.messageFirstLine, "");
      CONFIG.fields.forEach(function (field) { lines.push(field.messageName + ": " + value(field)); });
      if (CONFIG.messageLastLine) lines.push("", CONFIG.messageLastLine);
      var url = "https://wa.me/" + CONFIG.whatsappNumber + "?text=" + encodeURIComponent(lines.join("\n"));
      if (typeof gtag === "function") {
        gtag("event", "form_submit", { form_name: CONFIG.formName, event_category: "lead", event_label: "whatsapp_redirect" });
        gtag("event", "generate_lead", { form_name: CONFIG.formName, event_category: "lead", event_label: "whatsapp_redirect", transport_type: "beacon", event_callback: function () { window.location.href = url; } });
        setTimeout(function () { window.location.href = url; }, 600);
      } else window.location.href = url;
    });
    progress();
  }

  var PAGE_CSS = "*{box-sizing:border-box}body{margin:0;font-family:Inter,system-ui,sans-serif;" +
    "background:radial-gradient(circle at top left,#14532d 0,#0b0b0f 42%);color:#fff;min-height:100vh}" +
    ".card{max-width:1040px;margin:0 auto;padding:56px 28px 72px}.hero-title{font-size:clamp(2.4rem,7vw,5rem);" +
    "line-height:1.02;margin:18px 0;letter-spacing:-.04em}.lead{font-size:1.2rem;line-height:1.65;color:#d4d4d8;max-width:760px}" +
    ".section-title{font-size:clamp(1.7rem,4vw,2.6rem);margin:56px 0 18px}.body-text{color:#d4d4d8;line-height:1.7}" +
    ".link-row{display:inline-block;margin:10px 10px 10px 0}.cta-link{display:inline-block;background:#16a34a;color:#fff;" +
    "text-decoration:none;font-weight:800;padding:14px 22px;border-radius:999px}button{background:#fff;color:#052e16;border:0;" +
    "border-radius:999px;padding:14px 22px;font-weight:800;cursor:pointer;margin:10px 10px 10px 0}" +
    ".package-card{display:inline-block;vertical-align:top;width:min(300px,100%);margin:0 14px 14px 0;" +
    "background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.12);border-radius:22px;padding:24px}" +
    ".package-card .price{color:#4ade80;font-size:1.8rem;font-weight:900}.package-card p{color:#d4d4d8;line-height:1.6}";

  var FORM_CSS = "  :root{\n    --bg:#eef2f0; --card:#ffffff; --ink:#101613; --muted:#5b6a62; --line:#d9e2dc;\n    --field:#fbfcfb; --green:#0b7a55; --wa:#1faa59; --wa-dark:#128c4a;\n    --panel:#0c1512; --panel-ink:#f2f7f4; --panel-muted:#a9bcb1;\n    --error:#c0392b; --error-bg:#fdf0ee; --focus:rgba(11,122,85,.18);\n    --shadow:0 24px 60px rgba(12,30,22,.14);\n  }\n  @media (prefers-color-scheme: dark){\n    :root{\n      --bg:#0a0f0d; --card:#141b18; --ink:#eef4f0; --muted:#9db0a5; --line:#2a362f;\n      --field:#101713; --green:#35c48d; --focus:rgba(53,196,141,.22);\n      --error:#ff8a7a; --error-bg:#2a1714; --shadow:0 24px 60px rgba(0,0,0,.5);\n    }\n  }\n  *{box-sizing:border-box}\n  html{-webkit-text-size-adjust:100%}\n  body{\n    margin:0; background:var(--bg); color:var(--ink);\n    font-family:\"Manrope\",system-ui,-apple-system,\"Segoe UI\",sans-serif;\n    padding-bottom:max(env(safe-area-inset-bottom,0px),var(--bottom-padding,0px));\n  }\n  .wrap{max-width:720px;margin:0 auto;padding:22px 16px 48px}\n  .layout{display:block}\n\n  /* ---------- side panel ---------- */\n  .panel{\n    background:var(--panel);color:var(--panel-ink);border-radius:24px;\n    padding:30px 30px 24px;margin-bottom:16px;display:flex;flex-direction:column;position:relative;overflow:hidden;\n  }\n  .panel::after{\n    content:\"\";position:absolute;right:-90px;bottom:-90px;width:260px;height:260px;border-radius:50%;\n    border:44px solid rgba(31,170,89,.16);pointer-events:none;\n  }\n  .badge{\n    display:inline-flex;align-items:center;gap:7px;align-self:flex-start;\n    border:1px solid rgba(255,255,255,.22);border-radius:999px;padding:6px 12px;\n    font-size:12.5px;font-weight:700;letter-spacing:.02em;color:#cdeeda;\n  }\n  .badge svg{flex:none}\n  .panel h1{font-family:\"Sora\",sans-serif;font-size:34px;line-height:1.15;margin:20px 0 12px;letter-spacing:-.01em}\n  .panel .lede{color:var(--panel-muted);font-size:15.5px;line-height:1.6;margin:0}\n  .steps{display:none}\n  .steps li{display:flex;gap:13px;align-items:flex-start}\n  .steps .n{\n    flex:none;width:28px;height:28px;border-radius:50%;background:var(--wa);color:#fff;\n    display:grid;place-items:center;font-size:13.5px;font-weight:800;margin-top:1px;\n  }\n  .steps b{display:block;font-size:15px}\n  .steps span{color:var(--panel-muted);font-size:13.5px;line-height:1.5}\n  .privacy{\n    margin-top:0;padding-top:18px;position:relative;z-index:1;\n    display:flex;gap:10px;align-items:flex-start;color:var(--panel-muted);font-size:13px;line-height:1.55;\n  }\n  .privacy svg{flex:none;margin-top:2px;color:#5fd598}\n\n  /* ---------- form card ---------- */\n  .card{background:var(--card);border:1px solid var(--line);border-radius:24px;box-shadow:var(--shadow);padding:30px 30px 26px}\n  .progress-row{display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin-bottom:8px}\n  .progress-row .t{font-weight:800;font-size:14px}\n  .progress-row .c{color:var(--muted);font-size:13px;font-weight:700;white-space:nowrap}\n  .track{height:8px;border-radius:99px;background:var(--line);overflow:hidden;margin-bottom:24px}\n  .fill{height:100%;width:0%;border-radius:99px;background:var(--wa);transition:width .35s ease}\n  @media (prefers-reduced-motion: reduce){.fill{transition:none}}\n\n  .field{margin-bottom:20px}\n  label.q, legend.q{display:block;font-weight:800;font-size:15.5px;margin-bottom:8px;padding:0}\n  .req{color:var(--error);font-weight:800}\n  .hint{color:var(--muted);font-size:13px;margin:-3px 0 9px;line-height:1.45}\n  fieldset{border:0;margin:0 0 20px;padding:0;min-width:0}\n  input[type=\"text\"],input[type=\"tel\"],input[type=\"number\"]{\n    width:100%;min-height:52px;padding:13px 15px;font:inherit;font-size:16px;font-weight:600;\n    color:var(--ink);background:var(--field);border:1.5px solid var(--line);border-radius:13px;\n    outline:none;transition:border-color .15s, box-shadow .15s;-webkit-appearance:none;appearance:none;\n  }\n  input::placeholder{color:var(--muted);font-weight:500;opacity:.75}\n  input:focus{border-color:var(--green);box-shadow:0 0 0 4px var(--focus)}\n  input.invalid{border-color:var(--error)}\n  input.invalid:focus{box-shadow:0 0 0 4px rgba(192,57,43,.15)}\n  .err{display:none;color:var(--error);font-size:13px;font-weight:700;margin-top:7px}\n  .err.show{display:block}\n  .two{display:block}\n  .phone-wrap{position:relative}\n  .phone-wrap .cc{\n    position:absolute;left:15px;top:50%;transform:translateY(-50%);\n    font-weight:800;font-size:15.5px;color:var(--muted);pointer-events:none;\n  }\n  .phone-wrap input{padding-left:52px;letter-spacing:.04em}\n\n  .choices{display:flex;flex-wrap:wrap;gap:10px}\n  .choice{position:relative}\n  .choice input{position:absolute;inset:0;width:100%;height:100%;margin:0;cursor:pointer;\n    -webkit-appearance:none;appearance:none;background:transparent;border:0;z-index:1}\n  .choice .pill{\n    display:inline-flex;align-items:center;gap:9px;min-height:48px;padding:10px 16px 10px 11px;\n    border:1.5px solid var(--line);border-radius:13px;background:var(--field);\n    font-weight:700;font-size:15px;cursor:pointer;transition:border-color .15s,background .15s;\n  }\n  .choice .key{\n    width:24px;height:24px;border-radius:7px;background:var(--line);color:var(--muted);\n    display:grid;place-items:center;font-size:12.5px;font-weight:800;flex:none;transition:background .15s,color .15s;\n  }\n  .choice input:focus{outline:none;background:transparent}\n  .choice input:checked + .pill{border-color:var(--green);background:var(--focus)}\n  .choice input:checked + .pill .key{background:var(--wa);color:#fff}\n  .choice input:focus-visible + .pill{box-shadow:0 0 0 4px var(--focus);border-color:var(--green)}\n  fieldset.invalid .pill{border-color:var(--error)}\n\n  .summary{display:none;background:var(--error-bg);border:1px solid var(--error);color:var(--error);\n    border-radius:13px;padding:12px 15px;font-size:14px;font-weight:700;margin-bottom:18px;line-height:1.5}\n  .summary.show{display:block}\n\n  .submit{\n    width:100%;min-height:58px;border:0;border-radius:15px;cursor:pointer;\n    background:#111;color:#fff;font:inherit;font-size:17px;font-weight:800;\n    display:flex;align-items:center;justify-content:center;gap:11px;padding:14px 18px;\n    transition:background .15s, transform .1s;\n  }\n  .submit:hover{background:#000}\n  .submit:active{transform:scale(.99)}\n  .submit:focus-visible{outline:3px solid var(--focus);outline-offset:2px}\n  .submit svg{flex:none}\n  .after{text-align:center;color:var(--muted);font-size:13.5px;line-height:1.55;margin:13px 4px 0}\n  .after b{color:var(--ink)}\n  .secure-line{display:flex;justify-content:center;gap:7px;align-items:center;color:var(--muted);\n    font-size:12.5px;font-weight:700;margin-top:14px}\n  .secure-line svg{color:var(--green);flex:none}\n  .hp{position:absolute;left:-9999px;top:auto;width:1px;height:1px;overflow:hidden}\n\n  @media (max-width:820px){\n    .wrap{padding:14px 12px 40px}\n    .layout{grid-template-columns:1fr;gap:14px}\n    .panel{padding:24px 22px;border-radius:20px}\n    .panel h1{font-size:27px;margin:15px 0 9px}\n    .steps{display:none}\n    .privacy{padding-top:16px}\n    .card{padding:22px 18px 20px;border-radius:20px}\n    .two{grid-template-columns:1fr;gap:0}\n    .choice .pill{font-size:14.5px}\n  }";

  function runCurrentPage() {
    var block = document.querySelector('script[type="text/partha"]');
    var source = block ? block.textContent : document.body.innerText;
    var result = runPartha(source);
    document.open();
    document.write(result.html);
    document.close();
    return result;
  }

  var api = { runPartha: runPartha, runCurrentPage: runCurrentPage, escapeHtml: escapeHtml, version: "1.1.0" };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  global.Partha = api;
})(typeof window !== "undefined" ? window : globalThis);
