from __future__ import annotations

import html
import json
import re
from pathlib import Path

from .ast_nodes import Analytics, Badge, Form, Heading, Literal, Page, Step, Text


def _text_of(expr) -> str:
    return str(expr.value) if isinstance(expr, Literal) else ""


def _bold_markup(text: str) -> str:
    escaped = html.escape(text)
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


FORM_CSS = '  :root{\n    --bg:#eef2f0; --card:#ffffff; --ink:#101613; --muted:#5b6a62; --line:#d9e2dc;\n    --field:#fbfcfb; --green:#0b7a55; --wa:#1faa59; --wa-dark:#128c4a;\n    --panel:#0c1512; --panel-ink:#f2f7f4; --panel-muted:#a9bcb1;\n    --error:#c0392b; --error-bg:#fdf0ee; --focus:rgba(11,122,85,.18);\n    --shadow:0 24px 60px rgba(12,30,22,.14);\n  }\n  @media (prefers-color-scheme: dark){\n    :root{\n      --bg:#0a0f0d; --card:#141b18; --ink:#eef4f0; --muted:#9db0a5; --line:#2a362f;\n      --field:#101713; --green:#35c48d; --focus:rgba(53,196,141,.22);\n      --error:#ff8a7a; --error-bg:#2a1714; --shadow:0 24px 60px rgba(0,0,0,.5);\n    }\n  }\n  *{box-sizing:border-box}\n  html{-webkit-text-size-adjust:100%}\n  body{\n    margin:0; background:var(--bg); color:var(--ink);\n    font-family:"Manrope",system-ui,-apple-system,"Segoe UI",sans-serif;\n    padding-bottom:max(env(safe-area-inset-bottom,0px),var(--bottom-padding,0px));\n  }\n  .wrap{max-width:720px;margin:0 auto;padding:22px 16px 48px}\n  .layout{display:block}\n\n  /* ---------- side panel ---------- */\n  .panel{\n    background:var(--panel);color:var(--panel-ink);border-radius:24px;\n    padding:30px 30px 24px;margin-bottom:16px;display:flex;flex-direction:column;position:relative;overflow:hidden;\n  }\n  .panel::after{\n    content:"";position:absolute;right:-90px;bottom:-90px;width:260px;height:260px;border-radius:50%;\n    border:44px solid rgba(31,170,89,.16);pointer-events:none;\n  }\n  .badge{\n    display:inline-flex;align-items:center;gap:7px;align-self:flex-start;\n    border:1px solid rgba(255,255,255,.22);border-radius:999px;padding:6px 12px;\n    font-size:12.5px;font-weight:700;letter-spacing:.02em;color:#cdeeda;\n  }\n  .badge svg{flex:none}\n  .panel h1{font-family:"Sora",sans-serif;font-size:34px;line-height:1.15;margin:20px 0 12px;letter-spacing:-.01em}\n  .panel .lede{color:var(--panel-muted);font-size:15.5px;line-height:1.6;margin:0}\n  .steps{display:none}\n  .steps li{display:flex;gap:13px;align-items:flex-start}\n  .steps .n{\n    flex:none;width:28px;height:28px;border-radius:50%;background:var(--wa);color:#fff;\n    display:grid;place-items:center;font-size:13.5px;font-weight:800;margin-top:1px;\n  }\n  .steps b{display:block;font-size:15px}\n  .steps span{color:var(--panel-muted);font-size:13.5px;line-height:1.5}\n  .privacy{\n    margin-top:0;padding-top:18px;position:relative;z-index:1;\n    display:flex;gap:10px;align-items:flex-start;color:var(--panel-muted);font-size:13px;line-height:1.55;\n  }\n  .privacy svg{flex:none;margin-top:2px;color:#5fd598}\n\n  /* ---------- form card ---------- */\n  .card{background:var(--card);border:1px solid var(--line);border-radius:24px;box-shadow:var(--shadow);padding:30px 30px 26px}\n  .progress-row{display:flex;justify-content:space-between;align-items:baseline;gap:12px;margin-bottom:8px}\n  .progress-row .t{font-weight:800;font-size:14px}\n  .progress-row .c{color:var(--muted);font-size:13px;font-weight:700;white-space:nowrap}\n  .track{height:8px;border-radius:99px;background:var(--line);overflow:hidden;margin-bottom:24px}\n  .fill{height:100%;width:0%;border-radius:99px;background:var(--wa);transition:width .35s ease}\n  @media (prefers-reduced-motion: reduce){.fill{transition:none}}\n\n  .field{margin-bottom:20px}\n  label.q, legend.q{display:block;font-weight:800;font-size:15.5px;margin-bottom:8px;padding:0}\n  .req{color:var(--error);font-weight:800}\n  .hint{color:var(--muted);font-size:13px;margin:-3px 0 9px;line-height:1.45}\n  fieldset{border:0;margin:0 0 20px;padding:0;min-width:0}\n  input[type="text"],input[type="tel"],input[type="number"]{\n    width:100%;min-height:52px;padding:13px 15px;font:inherit;font-size:16px;font-weight:600;\n    color:var(--ink);background:var(--field);border:1.5px solid var(--line);border-radius:13px;\n    outline:none;transition:border-color .15s, box-shadow .15s;-webkit-appearance:none;appearance:none;\n  }\n  input::placeholder{color:var(--muted);font-weight:500;opacity:.75}\n  input:focus{border-color:var(--green);box-shadow:0 0 0 4px var(--focus)}\n  input.invalid{border-color:var(--error)}\n  input.invalid:focus{box-shadow:0 0 0 4px rgba(192,57,43,.15)}\n  .err{display:none;color:var(--error);font-size:13px;font-weight:700;margin-top:7px}\n  .err.show{display:block}\n  .two{display:block}\n  .phone-wrap{position:relative}\n  .phone-wrap .cc{\n    position:absolute;left:15px;top:50%;transform:translateY(-50%);\n    font-weight:800;font-size:15.5px;color:var(--muted);pointer-events:none;\n  }\n  .phone-wrap input{padding-left:52px;letter-spacing:.04em}\n\n  .choices{display:flex;flex-wrap:wrap;gap:10px}\n  .choice{position:relative}\n  .choice input{position:absolute;inset:0;width:100%;height:100%;margin:0;cursor:pointer;\n    -webkit-appearance:none;appearance:none;background:transparent;border:0;z-index:1}\n  .choice .pill{\n    display:inline-flex;align-items:center;gap:9px;min-height:48px;padding:10px 16px 10px 11px;\n    border:1.5px solid var(--line);border-radius:13px;background:var(--field);\n    font-weight:700;font-size:15px;cursor:pointer;transition:border-color .15s,background .15s;\n  }\n  .choice .key{\n    width:24px;height:24px;border-radius:7px;background:var(--line);color:var(--muted);\n    display:grid;place-items:center;font-size:12.5px;font-weight:800;flex:none;transition:background .15s,color .15s;\n  }\n  .choice input:focus{outline:none;background:transparent}\n  .choice input:checked + .pill{border-color:var(--green);background:var(--focus)}\n  .choice input:checked + .pill .key{background:var(--wa);color:#fff}\n  .choice input:focus-visible + .pill{box-shadow:0 0 0 4px var(--focus);border-color:var(--green)}\n  fieldset.invalid .pill{border-color:var(--error)}\n\n  .summary{display:none;background:var(--error-bg);border:1px solid var(--error);color:var(--error);\n    border-radius:13px;padding:12px 15px;font-size:14px;font-weight:700;margin-bottom:18px;line-height:1.5}\n  .summary.show{display:block}\n\n  .submit{\n    width:100%;min-height:58px;border:0;border-radius:15px;cursor:pointer;\n    background:#111;color:#fff;font:inherit;font-size:17px;font-weight:800;\n    display:flex;align-items:center;justify-content:center;gap:11px;padding:14px 18px;\n    transition:background .15s, transform .1s;\n  }\n  .submit:hover{background:#000}\n  .submit:active{transform:scale(.99)}\n  .submit:focus-visible{outline:3px solid var(--focus);outline-offset:2px}\n  .submit svg{flex:none}\n  .after{text-align:center;color:var(--muted);font-size:13.5px;line-height:1.55;margin:13px 4px 0}\n  .after b{color:var(--ink)}\n  .secure-line{display:flex;justify-content:center;gap:7px;align-items:center;color:var(--muted);\n    font-size:12.5px;font-weight:700;margin-top:14px}\n  .secure-line svg{color:var(--green);flex:none}\n  .hp{position:absolute;left:-9999px;top:auto;width:1px;height:1px;overflow:hidden}\n\n  @media (max-width:820px){\n    .wrap{padding:14px 12px 40px}\n    .layout{grid-template-columns:1fr;gap:14px}\n    .panel{padding:24px 22px;border-radius:20px}\n    .panel h1{font-size:27px;margin:15px 0 9px}\n    .steps{display:none}\n    .privacy{padding-top:16px}\n    .card{padding:22px 18px 20px;border-radius:20px}\n    .two{grid-template-columns:1fr;gap:0}\n    .choice .pill{font-size:14.5px}\n  }'


def generate_form_page(program, output_dir: Path, page_name: str = "hi.partha") -> list[Path]:
    """Render a Partha form page: intro panel + validated WhatsApp form."""
    title = "Partha Form"
    analytics_id = ""
    badge = ""
    heading = ""
    lede_parts: list[str] = []
    privacy = ""
    steps: list[Step] = []
    form: Form | None = None

    for stmt in program.body:
        if isinstance(stmt, Page):
            title = stmt.title
        elif isinstance(stmt, Analytics):
            analytics_id = stmt.measurement_id
        elif isinstance(stmt, Badge):
            badge = stmt.text
        elif isinstance(stmt, Heading):
            heading = _text_of(stmt.value)
        elif isinstance(stmt, Text):
            text = _text_of(stmt.value)
            if stmt.style == "privacy":
                privacy = text
            elif stmt.style == "bold":
                lede_parts.append(f'<strong style="color:var(--panel-ink)">{html.escape(text)}</strong>')
            elif text:
                lede_parts.append(html.escape(text))
        elif isinstance(stmt, Step):
            steps.append(stmt)
        elif isinstance(stmt, Form):
            form = stmt

    if form is None:
        raise ValueError("generate_form_page needs a Form statement")
    if not heading:
        heading = title

    analytics_head = ""
    if analytics_id:
        safe_id = html.escape(analytics_id, quote=True)
        analytics_head = f"""<!-- Google Analytics 4 -->
<script async src="https://www.googletagmanager.com/gtag/js?id={safe_id}"></script>
<script>
  window.dataLayer = window.dataLayer || [];
  function gtag(){{dataLayer.push(arguments);}}
  gtag('js', new Date());
  gtag('config', {json.dumps(analytics_id)});
</script>
"""

    badge_html = ""
    if badge:
        badge_html = f"""<span class="badge">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>
        {html.escape(badge)}
      </span>"""

    steps_html = ""
    if steps:
        items = "".join(
            f'<li><span class="n">{i}</span><div><b>{html.escape(step.title)}</b>'
            f"<span>{html.escape(step.description)}</span></div></li>"
            for i, step in enumerate(steps, start=1)
        )
        steps_html = f'<ol class="steps">{items}</ol>'

    privacy_html = ""
    if privacy:
        privacy_html = f"""<p class="privacy">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>
        <span>{html.escape(privacy)}</span>
      </p>"""

    fields_html: list[str] = []
    field_config = []
    for index, field in enumerate(form.fields, start=1):
        field_id = f"q{index}"
        required_mark = ' <span class="req" aria-hidden="true">*</span>' if field.required else ""
        error_text = field.error or f"Please enter {field.label.lower()}."
        field_config.append({
            "id": field_id,
            "label": field.label,
            "messageName": field.message_name or field.label,
            "type": field.field_type,
            "required": field.required,
            "minLength": field.min_length,
            "minValue": field.min_value,
            "maxValue": field.max_value,
        })
        if field.field_type == "choice":
            choices = []
            for option_index, option in enumerate(field.options):
                option_id = f"{field_id}-{option_index + 1}"
                key = chr(ord("A") + option_index)
                choices.append(
                    f'<span class="choice"><input type="radio" id="{option_id}" name="{field_id}" '
                    f'value="{html.escape(option, quote=True)}" autocomplete="off">'
                    f'<label class="pill" for="{option_id}"><span class="key">{key}</span>{html.escape(option)}</label></span>'
                )
            fields_html.append(f"""<fieldset id="fs-{field_id}">
          <legend class="q">{html.escape(field.label)}{required_mark}</legend>
          <div class="choices">{''.join(choices)}</div>
          <p class="err" id="err-{field_id}">{html.escape(error_text)}</p>
        </fieldset>""")
            continue

        input_type = {"whatsapp": "tel", "number": "number", "email": "email", "tel": "tel"}.get(field.field_type, "text")
        attrs = [
            f'type="{input_type}"', f'id="{field_id}"', f'name="{field_id}"',
            f'placeholder="{html.escape(field.placeholder, quote=True)}"',
            'autocomplete="off"',
        ]
        if field.field_type == "text":
            attrs.append('autocapitalize="words" spellcheck="false"')
        if field.field_type in {"number", "whatsapp", "tel"}:
            attrs.append('inputmode="numeric"')
        if field.min_value is not None:
            attrs.append(f'min="{field.min_value}"')
        if field.max_value is not None:
            attrs.append(f'max="{field.max_value}"')
        if field.max_length is not None:
            attrs.append(f'maxlength="{field.max_length}"')
        if field.required:
            attrs.append("required")
        hint_html = f'<p class="hint">{html.escape(field.hint)}</p>' if field.hint else ""
        input_html = f"<input {' '.join(attrs)}>"
        if field.field_type == "whatsapp":
            input_html = f'<div class="phone-wrap"><span class="cc" aria-hidden="true">+91</span>{input_html}</div>'
        fields_html.append(f"""<div class="field">
          <label class="q" for="{field_id}">{html.escape(field.label)}{required_mark}</label>
          {hint_html}
          {input_html}
          <p class="err" id="err-{field_id}">{html.escape(error_text)}</p>
        </div>""")

    config = {
        "whatsappNumber": form.whatsapp_number,
        "messageFirstLine": form.message_first_line,
        "messageLastLine": form.message_last_line,
        "formName": _slug(title),
        "fields": field_config,
    }

    after_html = f'<p class="after">{_bold_markup(form.after_text)}</p>' if form.after_text else ""
    secure_html = ""
    if form.secure_text:
        secure_html = f"""<p class="secure-line">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>
          {html.escape(form.secure_text)}
        </p>"""

    index = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
<meta name="color-scheme" content="light dark" />
<link rel="icon" href="favicon.png" />
<title>{html.escape(title)}</title>
{analytics_head}<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Manrope:wght@500;600;700;800&family=Sora:wght@700;800&display=swap" rel="stylesheet">
<style>
{FORM_CSS}
</style>
</head>
<body>
<main class="wrap">
  <div class="layout">
    <section class="panel" aria-label="About this form">
      {badge_html}
      <h1>{html.escape(heading)}</h1>
      <p class="lede">{'<br>'.join(lede_parts)}</p>
      {steps_html}
      {privacy_html}
    </section>
    <section class="card">
      <div class="progress-row">
        <span class="t">{html.escape(form.title)}</span>
        <span class="c" id="progressText">0 of {len(form.fields)} answered</span>
      </div>
      <div class="track" aria-hidden="true"><div class="fill" id="progressFill"></div></div>
      <div class="summary" id="summary" role="alert"></div>
      <form id="leadForm" autocomplete="off" novalidate>
        <div class="hp" aria-hidden="true">
          <label>Leave this empty<input type="text" id="hpField" name="q_extra" tabindex="-1" autocomplete="off"></label>
        </div>
        {''.join(fields_html)}
        <button type="submit" class="submit" id="submitBtn">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 0 1-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 0 1-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 0 1 2.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0 0 12.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 0 0 5.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 0 0-3.48-8.413Z"/></svg>
          {html.escape(form.submit_label)}
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>
        </button>
        {after_html}
        {secure_html}
      </form>
    </section>
  </div>
</main>
<script>
(function(){{
  var CONFIG = {json.dumps(config, ensure_ascii=False)};
  var form = document.getElementById("leadForm");
  var summary = document.getElementById("summary");
  var fill = document.getElementById("progressFill");
  var progressText = document.getElementById("progressText");
  function elementFor(field) {{ return document.getElementById(field.id); }}
  function radioValue(field) {{
    var el = form.querySelector('input[name="' + field.id + '"]:checked');
    return el ? el.value : "";
  }}
  function cleanPhone(v) {{
    var d = (v || "").replace(/\\D/g, "");
    if (d.length === 12 && d.indexOf("91") === 0) d = d.slice(2);
    if (d.length === 11 && d.charAt(0) === "0") d = d.slice(1);
    return d;
  }}
  function fieldValue(field) {{
    if (field.type === "choice") return radioValue(field);
    var el = elementFor(field);
    if (field.type === "whatsapp") return "+91 " + cleanPhone(el.value);
    if (field.type === "number") return String(parseInt(el.value, 10));
    return el.value.trim();
  }}
  function isValid(field) {{
    if (!field.required && field.type !== "choice" && !elementFor(field).value.trim()) return true;
    if (field.type === "choice") return !!radioValue(field);
    var value = elementFor(field).value.trim();
    if (field.type === "whatsapp") return /^[6-9]\\d{{9}}$/.test(cleanPhone(value));
    if (field.type === "number") {{
      var n = parseInt(value, 10);
      if (isNaN(n)) return false;
      if (field.minValue !== null && n < field.minValue) return false;
      if (field.maxValue !== null && n > field.maxValue) return false;
      return true;
    }}
    if (field.type === "email") return /^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$/.test(value);
    return value.length >= (field.minLength || 1);
  }}
  function showError(field, show) {{
    var err = document.getElementById("err-" + field.id);
    if (err) err.classList.toggle("show", show);
    var fs = document.getElementById("fs-" + field.id);
    if (fs) fs.classList.toggle("invalid", show);
    else elementFor(field).classList.toggle("invalid", show);
  }}
  function updateProgress() {{
    var done = CONFIG.fields.filter(isValid).length;
    fill.style.width = Math.round(done / CONFIG.fields.length * 100) + "%";
    progressText.textContent = done + " of " + CONFIG.fields.length + " answered";
  }}
  form.addEventListener("input", function(e) {{
    CONFIG.fields.forEach(function(field) {{
      var fs = document.getElementById("fs-" + field.id);
      if ((elementFor(field) === e.target || (fs && fs.contains(e.target))) && isValid(field)) showError(field, false);
    }});
    summary.classList.remove("show");
    updateProgress();
  }});
  form.addEventListener("change", updateProgress);
  CONFIG.fields.forEach(function(field) {{
    if (field.type === "whatsapp") {{
      elementFor(field).addEventListener("input", function() {{
        this.value = this.value.replace(/[^\\d+ ]/g, "");
      }});
    }}
  }});
  form.addEventListener("submit", function(e) {{
    e.preventDefault();
    if (document.getElementById("hpField").value) return;
    var firstBad = null, badCount = 0;
    CONFIG.fields.forEach(function(field) {{
      var valid = isValid(field);
      showError(field, !valid);
      if (!valid) {{ badCount++; if (!firstBad) firstBad = field; }}
    }});
    if (badCount) {{
      summary.textContent = badCount === 1
        ? "One answer needs attention \u2014 please check the highlighted field."
        : badCount + " answers need attention \u2014 please check the highlighted fields.";
      summary.classList.add("show");
      var fs = document.getElementById("fs-" + firstBad.id);
      var target = fs ? fs.querySelector("input") : elementFor(firstBad);
      if (target) {{ target.focus({{preventScroll:false}}); target.scrollIntoView({{behavior:"smooth", block:"center"}}); }}
      return;
    }}
    var lines = [];
    if (CONFIG.messageFirstLine) {{ lines.push(CONFIG.messageFirstLine, ""); }}
    CONFIG.fields.forEach(function(field) {{
      lines.push(field.messageName + ": " + fieldValue(field));
    }});
    if (CONFIG.messageLastLine) {{ lines.push("", CONFIG.messageLastLine); }}
    var url = "https://wa.me/" + CONFIG.whatsappNumber + "?text=" + encodeURIComponent(lines.join("\\n"));
    if (typeof gtag === "function") {{
      gtag('event', 'form_submit', {{ form_name: CONFIG.formName, event_category: 'lead', event_label: 'whatsapp_redirect' }});
      gtag('event', 'generate_lead', {{ form_name: CONFIG.formName, event_category: 'lead', event_label: 'whatsapp_redirect', transport_type: 'beacon', event_callback: function(){{ window.location.href = url; }} }});
      setTimeout(function(){{ window.location.href = url; }}, 600);
    }} else {{
      window.location.href = url;
    }}
  }});
  updateProgress();
}})();
</script>
</body>
</html>
"""
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / page_name
    path.write_text(index, encoding="utf-8")
    return [path]
