"use strict";
// The first screen of the window app (app/window.py): which answers to play with, the key, the cap.
const $ = (id) => document.getElementById(id);
let hasKey = false, signed = false, planSaved = "", waiting = 0;
try {
  const t = localStorage.getItem("theme");
  if (t && t !== "auto") document.documentElement.dataset.theme = t;
} catch (e) { /* the default palette */ }

function say(text, bad) { $("msg").textContent = text; $("msg").className = bad ? "bad" : ""; }
function busy(on) { for (const b of document.querySelectorAll("button")) b.disabled = on; }
function askKey(on) { $("keyForm").hidden = !on; if (on) { askLocal(false); showPlan(""); $("key").focus(); } }
function askLocal(on) { $("localForm").hidden = !on; if (on) { askKey(false); showPlan(""); $("address").focus(); } }

async function start(mode, key) {
  busy(true);
  say(mode === "live" ? "Перевіряю ключ і відкриваю гру…" : mode === "local" ? "Шукаю модель і відкриваю гру…"
    : mode === "chatgpt" ? "Відкриваю гру через ChatGPT…" : "Відкриваю гру…");
  try {
    const r = await fetch("/app/start", {
      method: "POST", headers: { "Content-Type": "application/json", "X-Harness": "1" },
      body: JSON.stringify({ mode, key: key || "", budget: Number($("budget").value),
        writer: $("writer").value, local: $("address").value.trim(), plan: $("planModel").value || planSaved }),
    });
    const got = await r.json();
    if (r.ok) { location.reload(); return; }
    say(got.error, true);
    if (got.key) askKey(true);
  } catch (e) { say("Застосунок не відповідає. Закрийте вікно й відкрийте гру ще раз.", true); }
  busy(false);
}

// -- the ChatGPT plan: sign in in the browser, choose a model, play
function showPlan(part) {
  $("planForm").hidden = !part;
  $("planWait").hidden = part !== "wait";
  $("planIn").hidden = part !== "in";
}
async function account(what) {
  const r = await fetch("/app/chatgpt", {
    method: "POST", headers: { "Content-Type": "application/json", "X-Harness": "1" }, body: JSON.stringify(what),
  });
  const s = await r.json();
  signed = s.signed;
  $("planOther").hidden = signed || s.waiting || !s.known;
  $("planWho").textContent = s.email ? "Акаунт: " + s.email + "." : "";
  if (s.error || s.note) say(s.error || s.note, Boolean(s.error));
  return s;
}
async function planOpen() {   // signed in: the models of this account
  say("Дивлюся, які моделі дає підписка…");
  busy(true);
  try {
    const s = await account({ do: "models" });
    if (s.models) {
      $("planModel").replaceChildren(...s.models.map(([id, name]) => new Option(name, id)));
      if (s.models.some(([id]) => id === planSaved)) $("planModel").value = planSaved;
      say("");
      showPlan("in");
      busy(false);
      $("planModel").focus();
    }
  } catch (e) { say("Застосунок не відповідає. Закрийте вікно й відкрийте гру ще раз.", true); }
  busy(false);
}
async function planLogin(fresh) {
  const mine = ++waiting;
  askKey(false); askLocal(false);
  say("");
  showPlan("wait");
  $("planNo").focus();
  try {
    let s = await account({ do: "login", fresh });
    while (s.waiting && mine === waiting) {
      await new Promise((next) => setTimeout(next, 1000));
      if (mine === waiting) s = await account({ do: "look" });
    }
    if (mine !== waiting) return;
    showPlan("");
    if (s.signed) await planOpen();
  } catch (e) {
    if (mine === waiting) { showPlan(""); say("Застосунок не відповідає. Закрийте вікно й відкрийте гру ще раз.", true); }
  }
}
function planStop() { waiting++; showPlan(""); say(""); account({ do: "cancel" }).catch(() => {}); $("plan").focus(); }
$("plan").addEventListener("click", () => {
  if (!$("planWait").hidden && !$("planForm").hidden) return;   // the browser is already open
  if (!$("planForm").hidden) showPlan("");
  else if (signed) { askKey(false); askLocal(false); planOpen(); } else planLogin(false);
});
$("planOther").addEventListener("click", () => planLogin(true));
$("planNo").addEventListener("click", planStop);
$("planOut").addEventListener("click", async () => {
  busy(true);
  say("Виходжу…");
  try { const s = await account({ do: "out" }); showPlan(""); if (!s.note) say("Ви вийшли з ChatGPT."); }
  catch (e) { say("Застосунок не відповідає. Закрийте вікно й відкрийте гру ще раз.", true); }
  busy(false);
  $("plan").focus();
});
$("planForm").addEventListener("submit", (e) => { e.preventDefault(); if (!$("planIn").hidden) start("chatgpt"); });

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
  signed = s.chatgpt;
  planSaved = s.plan;
  if (signed) $("planNote").textContent = "Історію пише ваша підписка. Вхід уже є.";
  $("planSmall").textContent = s.key ? "Дрібні перевірки йдуть через OpenRouter у межах вибраної суми."
    : "Без ключа OpenRouter дрібні перевірки теж витрачають ліміт ChatGPT, і він скінчиться швидше.";
  $("liveName").textContent = s.live ? "Продовжити гру" : "Почати гру";
  $("liveNote").textContent = s.key ? "Зі справжніми моделями, платно з рахунку OpenRouter." : "Зі справжніми моделями. Потрібен ключ OpenRouter, це платно.";
  if (s.demo) $("demoName").textContent = "Продовжити пробну гру";
  $("change").hidden = !s.key;
  $("budget").value = String(s.budget);
  $("address").value = s.local;
  for (const [id, name] of s.writers) $("writer").append(new Option(name, id));
  $("writer").value = s.writer;
});
