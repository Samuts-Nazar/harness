"use strict";
// The first screen of the window app (app/window.py): which answers to play with, the key, the cap.
const $ = (id) => document.getElementById(id);
let hasKey = false;
try {
  const t = localStorage.getItem("theme");
  if (t && t !== "auto") document.documentElement.dataset.theme = t;
} catch (e) { /* the default palette */ }

function say(text, bad) { $("msg").textContent = text; $("msg").className = bad ? "bad" : ""; }
function busy(on) { for (const b of document.querySelectorAll("button")) b.disabled = on; }
function askKey(on) { $("keyForm").hidden = !on; if (on) { askLocal(false); $("key").focus(); } }
function askLocal(on) { $("localForm").hidden = !on; if (on) { askKey(false); $("address").focus(); } }

async function start(mode, key) {
  busy(true);
  say(mode === "live" ? "Перевіряю ключ і відкриваю гру…" : mode === "local" ? "Шукаю модель і відкриваю гру…" : "Відкриваю гру…");
  try {
    const r = await fetch("/app/start", {
      method: "POST", headers: { "Content-Type": "application/json", "X-Harness": "1" },
      body: JSON.stringify({ mode, key: key || "", budget: Number($("budget").value),
        writer: $("writer").value, local: $("address").value.trim() }),
    });
    const got = await r.json();
    if (r.ok) { location.reload(); return; }
    say(got.error, true);
    if (got.key) askKey(true);
  } catch (e) { say("Застосунок не відповідає. Закрийте вікно й відкрийте гру ще раз.", true); }
  busy(false);
}

$("live").addEventListener("click", () => { if (hasKey) start("live"); else askKey(true); });
$("local").addEventListener("click", () => askLocal($("localForm").hidden));
$("localNo").addEventListener("click", () => askLocal(false));
$("localForm").addEventListener("submit", (e) => { e.preventDefault(); start("local"); });
$("demo").addEventListener("click", () => start("demo"));
$("change").addEventListener("click", () => askKey(true));
$("keyNo").addEventListener("click", () => askKey(false));
$("keyForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const key = $("key").value.trim();
  if (key) start("live", key); else say("Вставте ключ.", true);
});
fetch("/app/status").then((r) => r.json()).then((s) => {
  hasKey = s.key;
  $("liveName").textContent = s.live ? "Продовжити гру" : "Почати гру";
  $("liveNote").textContent = s.key ? "Зі справжніми моделями, платно з рахунку OpenRouter." : "Зі справжніми моделями. Потрібен ключ OpenRouter, це платно.";
  if (s.demo) $("demoName").textContent = "Продовжити пробну гру";
  $("change").hidden = !s.key;
  $("budget").value = String(s.budget);
  $("address").value = s.local;
  for (const [id, name] of s.writers) $("writer").append(new Option(name, id));
  $("writer").value = s.writer;
});
