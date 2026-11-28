// UI pipeline'u 3D – karty 1–6. Stan „Z dysku” trzymany w przeglądarce, wyniki i oceny w folderze output.
// Kategoria i pola manifestu (wymiar, origin, szkielet, dwustronny, tris, tex, glowa) idą z elementami przez karty 2→3→4→6;
// ustawienia „auto” w kartach 2–4 = wg manifestu, a gdy go nie ma – wg presetu kategorii (ui/presety.json).
let PRESETY = {};
const manifestOpis = a => Object.entries(a.manifest || {}).map(([k, v]) => `${k}: ${v}`).join(", ");
const asset = e => ({kategoria: e.kategoria, manifest_id: e.manifest_id, manifest: e.manifest});
const presetWartosc = (e, pole) => (e.manifest && e.manifest[pole] != null && e.manifest[pole] !== "") ? e.manifest[pole] : (PRESETY[(e.kategoria || "").toLowerCase()] || {})[pole];
const $ = id => document.getElementById(id);
const api = async (url, dane) => {
  const r = await fetch(url, dane === undefined ? {} : {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(dane)});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.detail || `HTTP ${r.status}`);
  return j;
};
const plik = (p, wersja) => `/api/plik?p=${encodeURIComponent(p)}${wersja ? "&v=" + encodeURIComponent(wersja) : ""}`;
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const pamiec = {get: (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
                set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} }};
const obrazPodglad = $("obrazPodglad");
const pokazObraz = obraz => {
  $("obrazPodgladImg").src = obraz.src;
  $("obrazPodgladImg").alt = obraz.alt || "";
  $("obrazPodgladOpis").textContent = obraz.dataset.opis || obraz.alt || "";
  obrazPodglad.showModal();
};
document.addEventListener("click", e => {
  const obraz = e.target.closest("img.obraz-klik");
  if (obraz) pokazObraz(obraz);
});
document.addEventListener("keydown", e => {
  const obraz = e.target.closest?.("img.obraz-klik");
  if (obraz && (e.key === "Enter" || e.key === " ")) {
    e.preventDefault();
    pokazObraz(obraz);
  }
});
$("obrazPodglad").querySelector(".obraz-podglad-zamknij").onclick = () => obrazPodglad.close();
obrazPodglad.addEventListener("click", e => {
  if (e.target === obrazPodglad) obrazPodglad.close();
});

// ---------- zakładki ----------
document.querySelectorAll("#nav button").forEach(b => b.onclick = () => {
  document.querySelectorAll("#nav button").forEach(x => x.classList.remove("on")); b.classList.add("on");
  document.querySelectorAll(".karta").forEach(k => k.classList.remove("on")); $("k" + b.dataset.k).classList.add("on");
  pamiec.set("karta", b.dataset.k);
});
const zapKarta = new URLSearchParams(location.search).get("karta") || pamiec.get("karta", "1"); document.querySelector(`#nav button[data-k="${zapKarta}"]`)?.click();   // ?karta=N – od razu wybrana karta
document.querySelectorAll("[data-los]").forEach(b => b.onclick = () => $(b.dataset.los).value = Math.floor(Math.random() * 2 ** 31));

// ---------- górny pasek: output, karty, Qwen, zadania ----------
let logDl = 0, bylAktywny = false, output = null, KARTY_NAZWY = {0: "RTX 3090", 1: "RTX 3080", 2: "RTX 3060"}, KARTY_DOMYSLNE = {};
// ---------- wybór kart GPU dla kroku (karty 2, 4, 5) – zapamiętywany w przeglądarce ----------
function gpuSelektor(elId, klucz) {
  const el = $(elId); if (!el || el.dataset.gotowe) return;
  const wyb = new Set(pamiec.get("gpu_" + klucz, KARTY_DOMYSLNE[klucz] || [0]));
  el.innerHTML = `<span class="dim small">Karty GPU:</span>` + [0, 1, 2].map(i => `<label><input type="checkbox" data-gpu="${i}" ${wyb.has(i) ? "checked" : ""}> ${esc(KARTY_NAZWY[i] || "GPU " + i)}</label>`).join("");
  el.querySelectorAll("[data-gpu]").forEach(c => c.onchange = () => pamiec.set("gpu_" + klucz, [...el.querySelectorAll("[data-gpu]:checked")].map(x => +x.dataset.gpu)));
  el.dataset.gotowe = "1";
}
const gpuWybrane = elId => { const w = [...$(elId).querySelectorAll("[data-gpu]:checked")].map(x => +x.dataset.gpu); return w.length ? w : [0]; };
$("zmienOutput").onclick = async () => {
  const r = await api("/api/output/wybierz", {});
  if (!r.anulowano) { await odswiezStan(); await odswiezWyniki(); }
};
$("qwenStop").onclick = async () => { await api("/api/qwen/zatrzymaj", {}); odswiezStan(); };

async function odswiezStan() {
  const s = await api(`/api/stan?log_od=${logDl}`);
  output = s.output;
  $("output").textContent = output || "— nie wybrano —";
  document.querySelectorAll(".outRel").forEach(e => e.textContent = output || "<output>");
  if (s.karty_nazwy) { KARTY_NAZWY = s.karty_nazwy; KARTY_DOMYSLNE = s.karty_domyslne || {}; gpuSelektor("m3Gpu", "model3d"); gpuSelektor("skGpu", "szkielet"); gpuSelektor("tkGpu", "tekstury"); }
  ["generuj", "edytuj", "m3Uruchom", "clUruchom", "skUruchom", "tkUruchom", "anGeneruj", "anNaloz", "ekUruchom"].forEach(id => { $(id).disabled = !output; $(id).title = output ? "" : "najpierw wybierz folder output (górny pasek)"; });
  $("karty").innerHTML = s.karty.map(k => {
    const zaj = k.procesy.filter(p => p.mb > 300);
    const kol = zaj.length ? "var(--warn)" : "var(--ok)";
    const opis = zaj.length ? "zajęta: " + zaj.map(p => `${p.nazwa} (${(p.mb / 1024).toFixed(1)} GB)`).join(", ") : "wolna";
    return `<span class="chip"><span class="dot" style="background:${kol}"></span>RTX ${esc(k.nazwa.replace("RTX ", ""))}: <b>${esc(opis)}</b></span>`;
  }).join("");
  $("qwenStan").textContent = s.qwen;
  const z = s.zadania;
  if (z.log.length) { $("log").textContent += z.log.join("\n") + "\n"; logDl = z.log_dlugosc; $("log").scrollTop = 1e9; }
  if (z.aktywne) {
    const p = z.postep;
    const inne = Object.keys(z.aktywne_lista || {}).filter(n => n !== z.aktywne);
    $("zadanie").innerHTML = `<b>${esc(z.aktywne)}</b>${inne.length ? ` <span class="dim">+ równolegle: ${esc(inne.join(", "))}</span>` : ""}${z.czeka ? ` · w kolejce: ${z.czeka}` : ""}`;
    $("krok").textContent = p ? `${p.element}/${p.z} · ${p.id} · krok ${p.krok}/${p.kroki}` : "przygotowanie…";
    $("pasek").style.width = p ? `${100 * ((p.element - 1) + p.krok / Math.max(1, p.kroki)) / p.z}%` : "3%";
  } else {
    $("zadanie").textContent = "brak zadań"; $("krok").textContent = ""; $("pasek").style.width = "0";
  }
  if (bylAktywny && !z.aktywne) odswiezWyniki();
  if (z.aktywne) odswiezWynikiCoJakis();
  bylAktywny = !!z.aktywne;
}
let ostWyn = 0;
const odswiezWynikiCoJakis = () => { if (Date.now() - ostWyn > 5000) odswiezWyniki(); };

// ---------- karta 1A: generowanie ----------
let genTryb = "single", manifest = [], genRodzaj = null;
document.querySelectorAll("#genRodzaj button").forEach(b => b.onclick = () => {
  document.querySelectorAll("#genRodzaj button").forEach(x => x.classList.remove("on")); b.classList.add("on"); genRodzaj = b.dataset.r;
});
document.querySelectorAll("#genTryb button").forEach(b => b.onclick = () => {
  document.querySelectorAll("#genTryb button").forEach(x => x.classList.remove("on")); b.classList.add("on");
  genTryb = b.dataset.t; $("genSingle").classList.toggle("hide", genTryb !== "single"); $("genBatch").classList.toggle("hide", genTryb !== "batch");
});
$("manifestWybierz").onclick = async () => {
  const r = await api("/api/wybierz", {rodzaj: "manifest"});
  if (!r.sciezki.length) return;
  try {
    manifest = (await api("/api/qwen/manifest", {sciezka: r.sciezki[0]})).assets;
    $("manifestSciezka").textContent = r.sciezki[0];
    $("manifestLista").innerHTML = manifest.map((a, i) => `<tr><td><input type="checkbox" data-m="${i}" checked></td><td>${esc(a.id)}</td><td>${esc(a.category)}</td><td>${esc(a.resolution)}</td><td class="dim small">${esc(manifestOpis(a))}</td><td class="dim" title="${esc(a.prompt)}">${esc(a.prompt.slice(0, 70))}…</td></tr>`).join("");
  } catch (e) { $("genBlad").textContent = e.message; }
};
$("manifestWszystkie").onchange = e => document.querySelectorAll("[data-m]").forEach(c => c.checked = e.target.checked);

const ustawienia = p => ({kroki: +$(p + "Kroki").value, rozdzielczosc: $(p + "Rozd").value, cfg: +$(p + "Cfg").value,
                         seed: $(p + "Seed").value === "" ? null : +$(p + "Seed").value});
$("generuj").onclick = async () => {
  $("genBlad").textContent = "";
  const zad = genTryb === "single"
    ? [{id: $("genId").value.trim() || null, prompt: $("genPrompt").value}]
    : [...document.querySelectorAll("[data-m]:checked")].map(c => manifest[+c.dataset.m]);
  if (!genRodzaj) { $("genBlad").textContent = "wybierz: postać (przód + tył), moduł (arkusz A | B) czy zwierzę / roślina / inne (jeden obraz)"; return; }
  try { await api("/api/qwen/generuj", {...ustawienia("gen"), zadania: zad, dwa_widoki: genRodzaj === "postac", modul: genRodzaj === "modul"}); odswiezStan(); }
  catch (e) { $("genBlad").textContent = e.message; }
};

// ---------- karta 1B: edycja ----------
let dysk = pamiec.get("q_dysk", []);           // [{sciezka, zaznaczony}]
const zapiszDysk = () => { pamiec.set("q_dysk", dysk); rysujDysk(); };
const dodajDoDysku = sc => { const juz = new Set(dysk.map(d => d.sciezka)); sc.forEach(s => juz.has(s) || dysk.push({sciezka: s, zaznaczony: true})); zapiszDysk(); };
$("dyskPliki").onclick = async () => dodajDoDysku((await api("/api/wybierz", {rodzaj: "obrazy"})).sciezki);
$("dyskFolder").onclick = async () => dodajDoDysku((await api("/api/wybierz", {rodzaj: "obrazy", folder: true})).sciezki);
$("dyskWyczysc").onclick = () => { dysk = []; zapiszDysk(); };
function miniatura(src, nazwa, zaznaczony, atrybut) {
  return `<div class="th ${zaznaczony ? "sel" : ""}"><input type="checkbox" class="cb" ${atrybut} ${zaznaczony ? "checked" : ""}>
    <div class="img"><img src="${src}" loading="lazy"></div><div class="nm" title="${esc(nazwa)}">${esc(nazwa)}</div></div>`;
}
function rysujDysk() {
  $("dysk").innerHTML = dysk.length ? dysk.map((d, i) => miniatura(plik(d.sciezka), d.sciezka.split("/").pop(), d.zaznaczony, `data-d="${i}"`)).join("")
                                    : `<div class="pusto">Nic nie wybrano – użyj przycisków powyżej.</div>`;
  document.querySelectorAll("[data-d]").forEach(c => c.onchange = () => { dysk[+c.dataset.d].zaznaczony = c.checked; zapiszDysk(); });
}
$("edTyl").onchange = e => $("tylBox").classList.toggle("hide", !e.target.checked);
$("edytuj").onclick = async () => {
  $("edBlad").textContent = "";
  const zA = [...document.querySelectorAll("[data-a]:checked")].map(c => ({sciezka: c.dataset.a, id: c.dataset.id}));
  const zD = dysk.filter(d => d.zaznaczony).map(d => ({sciezka: d.sciezka}));
  try {
    await api("/api/qwen/edytuj", {...ustawienia("ed"), wejscia: [...zA, ...zD], prompt: $("edPrompt").value,
                                   tyl: $("edTyl").checked, prompt_tyl: $("edPromptTyl").value});
    odswiezStan();
  } catch (e) { $("edBlad").textContent = e.message; }
};

// ---------- wyniki + oceny ----------
const STATUS = {zaakceptowany: ["✔ zaakceptowany", "acc"], odrzucony: ["✕ odrzucony", "rej"]};
const przyciski = (krok, rodzaj, d) => `<div class="akc">
  <button class="btn ${d.ocena === "zaakceptowany" ? "on-ok" : ""}" data-oc="zaakceptowany" data-krok="${krok}" data-id="${esc(d.id)}" title="akceptuj">✔</button>
  <button class="btn" data-powt="${rodzaj}" data-id="${esc(d.id)}" title="powtórz z nowym seedem">↻</button>
  <button class="btn ${d.ocena === "odrzucony" ? "on-bad" : ""}" data-oc="odrzucony" data-krok="${krok}" data-id="${esc(d.id)}" title="odrzuć">✕</button></div>`;
async function odswiezWyniki() {
  ostWyn = Date.now();
  m3OdswiezWyniki(); clOdswiezWyniki(); skOdswiezWyniki(); tkOdswiezWyniki(); anOdswiezWyniki(); ekOdswiezWyniki(); pcOdswiez(); tlOdswiez();
  if (!output) { ["genWyniki", "gotoweA", "edWyniki"].forEach(id => $(id).innerHTML = `<div class="pusto">Wybierz folder output (górny pasek).</div>`); return; }
  const w = await api("/api/qwen/wyniki");
  $("genWyniki").innerHTML = w.generate.length ? w.generate.map(d => {
    const [t, k] = STATUS[d.ocena] || ["do oceny", "new"];
    return `<div class="th"><div class="img" style="height:120px"><img class="obraz-klik" tabindex="0" role="button" aria-label="Powiększ obraz ${esc(d.id)}" data-opis="${esc(d.id)}" src="${plik(d.sciezka, d.utworzono)}" loading="lazy"></div>
      <div class="nm" title="${esc(d.prompt)}">${esc(d.id)}${d.widoki ? " · przód+tył" : ""}</div><span class="st ${k}">${t}</span>${przyciski("01_qwen/generate", "generate", d)}</div>`;
  }).join("") : `<div class="pusto">Brak wygenerowanych obrazów.</div>`;
  $("gotoweIle").textContent = w.gotowe_z_a.length ? `${w.gotowe_z_a.length}` : "";
  $("gotoweA").innerHTML = w.gotowe_z_a.length ? w.gotowe_z_a.map(d => miniatura(plik(d.sciezka, d.utworzono), d.id, true, `data-a="${esc(d.sciezka)}" data-id="${esc(d.id)}"`)).join("")
                                               : `<div class="pusto">Brak – zaakceptuj obrazy w części A (✔).</div>`;
  $("edWyniki").innerHTML = w.edit.length ? w.edit.map(d => {
    const [t, k] = STATUS[d.ocena] || ["do oceny", "new"];
    const tyl = d.tyl ? `<div><img class="obraz-klik" tabindex="0" role="button" aria-label="Powiększ tylny widok ${esc(d.id)}" data-opis="${esc(d.id)} – tył" src="${plik(d.tyl.sciezka, d.tyl.utworzono)}" loading="lazy"></div>` : `<div class="dim">bez tyłu</div>`;
    return `<div class="para"><div class="tr"><div><img class="obraz-klik" tabindex="0" role="button" aria-label="Powiększ obraz źródłowy ${esc(d.id)}" data-opis="${esc(d.id)} – źródło" src="${plik(d.zrodlo)}" loading="lazy"></div><div><img class="obraz-klik" tabindex="0" role="button" aria-label="Powiększ wygenerowany obraz ${esc(d.id)}" data-opis="${esc(d.id)} – wynik" src="${plik(d.sciezka, d.utworzono)}" loading="lazy"></div>${tyl}</div>
      <div class="small" style="padding:4px 2px;display:flex;justify-content:space-between"><span>${esc(d.id)}</span><span class="st ${k}" style="position:static">${t}</span></div>
      ${przyciski("01_qwen/edit", "edit", d)}${d.tyl ? `<div class="akc"><button class="btn" data-powt="tyl" data-id="${esc(d.id)}" style="font-size:10.5px">↻ tylko tył</button></div>` : ""}</div>`;
  }).join("") : `<div class="pusto">Brak wyników edycji.</div>`;
  podepnijOceny();
  document.querySelectorAll("[data-powt]").forEach(b => b.onclick = async () => {
    await api("/api/qwen/powtorz", {rodzaj: b.dataset.powt, id: b.dataset.id}); odswiezStan();
  });
}

function podepnijOceny() {
  document.querySelectorAll("[data-oc]").forEach(b => b.onclick = async () => {
    const nowa = b.classList.contains("on-ok") ? null : b.dataset.oc;
    if (nowa === "odrzucony" && !confirm(`Odrzucić i usunąć „${b.dataset.id}”? Pliki wyniku zostaną skasowane.`)) return;
    await api("/api/ocena", {krok: b.dataset.krok, id: b.dataset.id, ocena: nowa}); odswiezWyniki();
  });
}

// ---------- karta 2: Modelowanie 3D ----------
let m3Dysk = pamiec.get("m3_dysk", []);          // [{sciezka, tyl, zaznaczony}]
const m3Zapisz = () => { pamiec.set("m3_dysk", m3Dysk); m3RysujDysk(); };
const m3Dodaj = sc => { const juz = new Set(m3Dysk.map(d => d.sciezka)); sc.forEach(s => juz.has(s) || m3Dysk.push({sciezka: s, tyl: null, zaznaczony: true})); m3Zapisz(); };
$("m3Pliki").onclick = async () => m3Dodaj((await api("/api/wybierz", {rodzaj: "obrazy"})).sciezki);
$("m3Folder").onclick = async () => m3Dodaj((await api("/api/wybierz", {rodzaj: "obrazy", folder: true})).sciezki);
$("m3Wyczysc").onclick = () => { m3Dysk = []; m3Zapisz(); };
let m3Twarz = pamiec.get("m3_twarz", {});        // {ścieżka obrazu: true|false} – drugi przebieg na głowę (brak wpisu = wg presetu)
const m3TwarzWybrana = (obraz, domyslnie) => obraz in m3Twarz ? !!m3Twarz[obraz] : !!domyslnie;
const m3PoleTwarzy = (obraz, domyslnie = false) => `<label style="display:flex;gap:4px;font-size:11px;padding:0 6px 6px;cursor:pointer" title="drugi przebieg TRELLIS na samą głowę (postacie ludzkie)"><input type="checkbox" data-m3tw="${esc(obraz)}" ${m3TwarzWybrana(obraz, domyslnie) ? "checked" : ""}> 🙂 dokładna twarz</label>`;
function m3PodepnijTwarz() {
  document.querySelectorAll("[data-m3tw]").forEach(c => c.onchange = () => { m3Twarz[c.dataset.m3tw] = c.checked; pamiec.set("m3_twarz", m3Twarz); });
}
function m3Miniatura(obraz, tyl, nazwa, zaznaczony, atrybut, dodatki = "") {
  const img = tyl ? `<div class="para2"><div class="img"><img src="${plik(obraz)}" loading="lazy"></div><div class="img"><img src="${plik(tyl)}" loading="lazy"></div></div>`
                  : `<div class="img"><img src="${plik(obraz)}" loading="lazy"></div>`;
  return `<div class="th ${zaznaczony ? "sel" : ""}"><input type="checkbox" class="cb" ${atrybut} ${zaznaczony ? "checked" : ""}>${img}
    <div class="nm" title="${esc(nazwa)}">${esc(nazwa)}${tyl ? " · przód+tył" : ""}</div>${dodatki}</div>`;
}
function m3RysujDysk() {
  $("m3Dysk").innerHTML = m3Dysk.length ? m3Dysk.map((d, i) => m3Miniatura(d.sciezka, d.tyl, d.sciezka.split("/").pop(), d.zaznaczony, `data-m3d="${i}"`,
      m3PoleTwarzy(d.sciezka) + `<div class="akc" style="padding:0 4px 4px"><button class="btn" data-m3tyl="${i}" style="font-size:10.5px">${d.tyl ? "✕ tył" : "+ tył"}</button></div>`)).join("")
    : `<div class="pusto">Nic nie wybrano – użyj przycisków powyżej.</div>`;
  document.querySelectorAll("[data-m3d]").forEach(c => c.onchange = () => { m3Dysk[+c.dataset.m3d].zaznaczony = c.checked; m3Zapisz(); });
  m3PodepnijTwarz();
  document.querySelectorAll("[data-m3tyl]").forEach(b => b.onclick = async () => {
    const d = m3Dysk[+b.dataset.m3tyl];
    if (d.tyl) d.tyl = null; else { const s = (await api("/api/wybierz", {rodzaj: "obrazy", jeden: true})).sciezki; if (s.length) d.tyl = s[0]; }
    m3Zapisz();
  });
}
$("m3Uruchom").onclick = async () => {
  $("m3Blad").textContent = "";
  const zG = [...document.querySelectorAll("[data-m3g]:checked")].map(c => JSON.parse(c.dataset.m3g));
  const zD = m3Dysk.filter(d => d.zaznaczony).map(d => ({obraz: d.sciezka, tyl: d.tyl}));
  if (!zG.length && !zD.length && !document.querySelector("[data-m3p]:checked")) { $("m3Blad").textContent = "nie zaznaczono obrazów"; return; }
  const el = [...zG, ...zD].map(e => ({...e, glowa: m3TwarzWybrana(e.obraz, e.glowa)}));
  try {
    await api("/api/model3d/uruchom", {elementy: el, typ: $("m3Typ").value, seed: $("m3Seed").value === "" ? null : +$("m3Seed").value,
      tris: $("m3Tris").value === "auto" ? null : +$("m3Tris").value, tex: $("m3Tex").value === "auto" ? null : +$("m3Tex").value, tyl: $("m3Tyl").value, wideo: $("m3Wideo").value === "1", gpu: gpuWybrane("m3Gpu"),
      postacie: [...document.querySelectorAll("[data-m3p]:checked")].map(c => c.dataset.m3p), seedy: $("m3Seedy").value.split(/[ ,;]+/).filter(Boolean).map(Number),
      nadpisz: $("m3Nadpisz").checked, ponawiaj_oom: $("m3Oom").checked});
    odswiezStan();
  } catch (e) { $("m3Blad").textContent = e.message; }
};
async function m3Postacie() {
  const p = (await api("/api/model3d/postacie")).postacie;
  $("m3PostacieIle").textContent = p.length ? `${p.length} · z bryłą ${p.filter(x => x.bryla).length}` : "";
  $("m3Postacie").innerHTML = p.length ? p.map(x => `<label class="small" style="display:block;padding:3px 6px;border:1px solid var(--line);border-radius:6px"><input type="checkbox" data-m3p="${esc(x.id)}"> <b>${esc(x.id)}</b><br><span class="dim">${x.bryla ? "ma bryłę" : "bez bryły"}${x.tyl ? " · przód+tył" : " · tylko przód"}</span></label>`).join("") : `<div class="pusto">Brak grafik w postacie_zatwierdzone/.</div>`;
}
$("m3PostWsz").onchange = e => document.querySelectorAll("[data-m3p]").forEach(c => c.checked = e.target.checked);
async function m3OdswiezWyniki() {
  if (output) m3Postacie();
  if (!output) { ["m3Gotowe", "m3Wyniki"].forEach(id => $(id).innerHTML = `<div class="pusto">Wybierz folder output (górny pasek).</div>`); return; }
  const w = await api("/api/model3d/wyniki");
  $("m3GotoweIle").textContent = w.gotowe.length ? `${w.gotowe.length}` : "";
  $("m3Gotowe").innerHTML = w.gotowe.length ? w.gotowe.map(g => m3Miniatura(g.obraz, g.tyl, g.id + (g.kategoria ? ` · ${g.kategoria}` : ""), true, `data-m3g="${esc(JSON.stringify({obraz: g.obraz, tyl: g.tyl, id: g.id, glowa: g.glowa, ...asset(g)}))}"`, m3PoleTwarzy(g.obraz, g.glowa))).join("")
                                             : `<div class="pusto">Brak – zaakceptuj obrazy w karcie 1 (✔).</div>`;
  $("m3Wyniki").innerHTML = w.wyniki.length ? w.wyniki.map(d => {
    const [t, k] = STATUS[d.ocena] || ["do oceny", "new"];
    const podglad = d.wideo ? `<video src="${plik(d.wideo, d.utworzono)}" autoplay loop muted playsinline style="width:100%;height:100%;object-fit:contain"></video>`
                            : `<img src="${plik(d.po_wycieciu, d.utworzono)}" style="height:100%;object-fit:contain">`;
    const czas = Object.values(d.czas || {}).reduce((a, b) => a + b, 0);
    return `<div class="k"><div class="wid">${podglad}<div class="mini"><img src="${plik(d.po_wycieciu, d.utworzono)}" style="width:100%;height:100%;object-fit:contain"></div></div>
      <div class="info"><b>${esc(d.id)}</b> · <span class="st ${k}" style="position:static;background:none">${t}</span>${d.tyl ? " · przód+tył" : ""}<br>
        ${(d.trojkaty || 0).toLocaleString("pl")} trójkątów · tekstura ${d.tekstura} · ${d.typ} · seed ${d.seed}${d.kategoria ? ` · ${esc(d.kategoria)}` : ""}${d.manifest_id ? ` · ${esc(d.manifest_id)}` : ""}<br>${Math.round(czas)} s · VRAM ${d.vram_szczyt_gb} GB · ${d.plik_mb} MB
        ${d.glowa_glb ? `<br><span class="tag t">🙂 głowa ✓</span>` : ""}</div>
      <div class="akc"><button class="btn" data-blender="${esc(d.glb)}">🧊 Obejrzyj w 3D</button></div>
      <div class="akc"><button class="btn ${d.ocena === "zaakceptowany" ? "on-ok" : ""}" data-oc="zaakceptowany" data-krok="02_model3d" data-id="${esc(d.id)}">✔ akceptuj</button>
        <button class="btn" data-m3powt="${esc(d.id)}">↻ powtórz</button>
        <button class="btn ${d.ocena === "odrzucony" ? "on-bad" : ""}" data-oc="odrzucony" data-krok="02_model3d" data-id="${esc(d.id)}">✕ odrzuć</button></div></div>`;
  }).join("") : `<div class="pusto">Brak modeli.</div>`;
  podepnijOceny(); m3PodepnijTwarz();
  document.querySelectorAll("[data-blender]").forEach(b => b.onclick = () => api("/api/blender", {sciezka: b.dataset.blender}));
  document.querySelectorAll("[data-m3powt]").forEach(b => b.onclick = async () => { await api("/api/model3d/powtorz", {id: b.dataset.m3powt}); odswiezStan(); });
}

// ---------- karta 3: Clean mesh ----------
let clDysk = pamiec.get("cl_dysk", []);           // [{sciezka, wysokosc, zaznaczony}]
let clWys = pamiec.get("cl_wys", {});             // wysokości wpisane przy modelach z karty 2: {id: m}
const clZapisz = () => { pamiec.set("cl_dysk", clDysk); clRysujDysk(); };
const clDodaj = sc => { const juz = new Set(clDysk.map(d => d.sciezka)); sc.forEach(s => juz.has(s) || clDysk.push({sciezka: s, wysokosc: "", zaznaczony: true})); clZapisz(); };
$("clPliki").onclick = async () => clDodaj((await api("/api/wybierz", {rodzaj: "modele"})).sciezki);
$("clFolder").onclick = async () => clDodaj((await api("/api/wybierz", {rodzaj: "modele", folder: true})).sciezki);
$("clWyczysc").onclick = () => { clDysk = []; clZapisz(); };
const clPoleWys = (wartosc, atrybut, auto = "") => `<div class="wys">wys. <input type="number" step="0.1" min="0.01" value="${esc(wartosc)}" placeholder="${esc(auto || "auto")}" title="puste = ${esc(auto ? "z manifestu/presetu: " + auto : "wysokość z ustawień")}" ${atrybut}> m</div>`;
const clAuto = g => { const wym = presetWartosc(g, "wymiar"), or = presetWartosc(g, "origin"); return [wym, or && or !== "podstawa_srodek" ? or : ""].filter(Boolean).join(" · "); };
function clRysujDysk() {
  $("clDysk").innerHTML = clDysk.length ? clDysk.map((d, i) => `<div class="th ${d.zaznaczony ? "sel" : ""}"><input type="checkbox" class="cb" data-cld="${i}" ${d.zaznaczony ? "checked" : ""}>
      <div class="img">🧊</div><div class="nm" title="${esc(d.sciezka)}">${esc(d.sciezka.split("/").pop())}</div>${clPoleWys(d.wysokosc, `data-clwd="${i}"`)}</div>`).join("")
    : `<div class="pusto">Nic nie wybrano – użyj przycisków powyżej.</div>`;
  document.querySelectorAll("[data-cld]").forEach(c => c.onchange = () => { clDysk[+c.dataset.cld].zaznaczony = c.checked; clZapisz(); });
  document.querySelectorAll("[data-clwd]").forEach(c => c.onchange = () => { clDysk[+c.dataset.clwd].wysokosc = c.value; pamiec.set("cl_dysk", clDysk); });
}
const clAutoLubLiczba = id => $(id).value === "auto" || $(id).value === "" ? null : +$(id).value;
const clUstawienia = () => ({wysokosc: clAutoLubLiczba("clWys"), tris: clAutoLubLiczba("clTris"), tex: clAutoLubLiczba("clTex"),
  formaty: [$("clGlb").checked && "glb", $("clFbx").checked && "fbx"].filter(Boolean), dwustronny: $("clDwu").value === "auto" ? null : $("clDwu").value === "1",
  glowa: $("clGlowa").checked});
$("clUruchom").onclick = async () => {
  $("clBlad").textContent = "";
  const zG = [...document.querySelectorAll("[data-clg]:checked")].map(c => ({...JSON.parse(c.dataset.clg), wysokosc: clWys[JSON.parse(c.dataset.clg).id] || null}));
  const zD = clDysk.filter(d => d.zaznaczony).map(d => ({model: d.sciezka, wysokosc: d.wysokosc || null}));
  try { await api("/api/clean/uruchom", {...clUstawienia(), elementy: [...zG, ...zD]}); odswiezStan(); }
  catch (e) { $("clBlad").textContent = e.message; }
};
async function clOdswiezWyniki() {
  if (!output) { ["clGotowe", "clWyniki"].forEach(id => $(id).innerHTML = `<div class="pusto">Wybierz folder output (górny pasek).</div>`); return; }
  const w = await api("/api/clean/wyniki");
  $("clGotoweIle").textContent = w.gotowe.length ? `${w.gotowe.length}` : "";
  $("clGotowe").innerHTML = w.gotowe.length ? w.gotowe.map(g => `<div class="th sel"><input type="checkbox" class="cb" checked data-clg="${esc(JSON.stringify({model: g.model, id: g.id, ...asset(g)}))}">
      <div class="img"><img src="${plik(g.podglad)}" loading="lazy"></div><div class="nm" title="${esc(g.id)}${g.kategoria ? " · " + esc(g.kategoria) : ""}${g.manifest ? " · " + esc(manifestOpis(g)) : ""}">${esc(g.id)}${g.kategoria ? ` <span class="dim">· ${esc(g.kategoria)}</span>` : ""}</div>${clPoleWys(clWys[g.id] || "", `data-clwg="${esc(g.id)}"`, clAuto(g))}</div>`).join("")
    : `<div class="pusto">Brak – zaakceptuj modele w karcie 2 (✔).</div>`;
  document.querySelectorAll("[data-clwg]").forEach(c => c.onchange = () => { clWys[c.dataset.clwg] = c.value; pamiec.set("cl_wys", clWys); });
  $("clWyniki").innerHTML = w.wyniki.length ? w.wyniki.map(d => {
    const [t, k] = STATUS[d.ocena] || ["do oceny", "new"];
    const maska = d.maska_alfa.length ? `<span class="tag t">maska alfa: tak (${d.maska_alfa.map(m => m["przezroczyste_px_%"]).join(", ")}% tekstury)</span>` : `<span class="tag n">maska alfa: nie (tekstura bez dziur)</span>`;
    const pliki = Object.entries(d.pliki).map(([f, v]) => `<span class="tag t">${f.toUpperCase()} ${v.mb} MB</span>`).join("");
    const [x, y, z] = d.wymiary_m;
    return `<div class="k"><img src="${plik(d.podglad, d.czas_s + d.id)}" style="width:100%;display:block;background:#bfbfbf">
      <div class="info"><b>${esc(d.id)}</b> · <span class="st ${k}" style="position:static;background:none">${t}</span>${d.kategoria ? ` · ${esc(d.kategoria)}` : ""}<br>
        ${z.toFixed(2)} × ${x.toFixed(2)} × ${y.toFixed(2)} m · ${d.trojkaty_po.toLocaleString("pl")} trójkątów${d.wymiar ? ` · ${esc(d.wymiar)}` : ""}${d.origin && d.origin !== "podstawa_srodek" ? ` · origin ${esc(d.origin)}` : ""}${d.ustawienia_skad ? ` <span class="dim" title="skąd ustawienia: ${esc(Object.entries(d.ustawienia_skad).map(([a, b]) => a + ": " + b).join(", "))}">ⓘ</span>` : ""}<br>
        ${maska}<span class="tag ${d.dwustronny ? "t" : "n"}">${d.dwustronny ? "dwustronny" : "jednostronny"}</span>${pliki}
        ${!d.glowa ? "" : d.glowa.blad ? `<span class="tag" style="color:var(--bad)">🙂 głowa: ${esc(d.glowa.blad)} (zostaje zwykła)</span>` : `<span class="tag t">🙂 głowa podmieniona · ${d.glowa.dopasowanie_mm} mm</span>`}</div>
      <div class="akc">${d.glb ? `<button class="btn" data-blender="${esc(d.glb)}">🧊 Obejrzyj w 3D</button>` : ""}<button class="btn" data-folder="${esc(d.katalog)}">📂 Pokaż pliki</button></div>
      <div class="akc"><button class="btn ${d.ocena === "zaakceptowany" ? "on-ok" : ""}" data-oc="zaakceptowany" data-krok="03_clean" data-id="${esc(d.id)}">✔ akceptuj</button>
        <button class="btn" data-clpowt="${esc(JSON.stringify({model: d.zrodlo, nadpisz: d.id, wymiar: d.wymiar || (d.ustawienia.wysokosc_m ? "z:" + d.ustawienia.wysokosc_m : null), origin: d.origin, ...asset(d)}))}">↻ powtórz</button>
        <button class="btn ${d.ocena === "odrzucony" ? "on-bad" : ""}" data-oc="odrzucony" data-krok="03_clean" data-id="${esc(d.id)}">✕ odrzuć</button></div></div>`;
  }).join("") : `<div class="pusto">Brak oczyszczonych modeli.</div>`;
  podepnijOceny();
  document.querySelectorAll("#clWyniki [data-blender]").forEach(b => b.onclick = () => api("/api/blender", {sciezka: b.dataset.blender}));
  document.querySelectorAll("[data-folder]").forEach(b => b.onclick = () => api("/api/folder", {sciezka: b.dataset.folder}));
  document.querySelectorAll("[data-clpowt]").forEach(b => b.onclick = async () => {
    try { await api("/api/clean/uruchom", {...clUstawienia(), elementy: [JSON.parse(b.dataset.clpowt)]}); odswiezStan(); } catch (e) { $("clBlad").textContent = e.message; }
  });
}

// ---------- karta 4: Szkielet ----------
const TYPY = ["auto", "człowiek", "zwierzę", "ptak", "ryba", "inny obiekt"];
const TYP_AUTO = {czlowiek: "człowiek", zwierze: "zwierzę", ptak: "ptak", ryba: "ryba", brak: "inny obiekt", inny: "inny obiekt"};
let skDysk = pamiec.get("sk_dysk", []);          // [{sciezka, typ, zaznaczony}]
let skTypy = pamiec.get("sk_typy", {});          // typy wybrane dla modeli z karty 3: {id: typ}
const skZapisz = () => { pamiec.set("sk_dysk", skDysk); skRysujDysk(); };
const skDodaj = sc => { const juz = new Set(skDysk.map(d => d.sciezka)); sc.forEach(s => juz.has(s) || skDysk.push({sciezka: s, typ: "człowiek", zaznaczony: true})); skZapisz(); };
$("skPliki").onclick = async () => skDodaj((await api("/api/wybierz", {rodzaj: "modele"})).sciezki);
$("skFolder").onclick = async () => skDodaj((await api("/api/wybierz", {rodzaj: "modele", folder: true})).sciezki);
$("skWyczysc").onclick = () => { skDysk = []; skZapisz(); };
const skSelect = (typ, atr, auto = null) => `<div class="typ"><select ${atr} title="${esc(auto ? "auto = " + (TYP_AUTO[auto] || auto) + " (manifest/preset)" : "")}">${TYPY.filter(x => x !== "auto" || auto).map(x => `<option value="${x}" ${x === typ ? "selected" : ""}>${x === "auto" ? `auto (${TYP_AUTO[auto] || auto})` : x}</option>`).join("")}</select></div>`;
function skRysujDysk() {
  $("skDysk").innerHTML = skDysk.length ? skDysk.map((d, i) => `<div class="th ${d.zaznaczony ? "sel" : ""}"><input type="checkbox" class="cb" data-skd="${i}" ${d.zaznaczony ? "checked" : ""}>
      <div class="img">🧊</div><div class="nm" title="${esc(d.sciezka)}">${esc(d.sciezka.split("/").pop())}</div>${skSelect(d.typ, `data-sktd="${i}"`)}</div>`).join("")
    : `<div class="pusto">Nic nie wybrano – użyj przycisków powyżej.</div>`;
  document.querySelectorAll("[data-skd]").forEach(c => c.onchange = () => { skDysk[+c.dataset.skd].zaznaczony = c.checked; skZapisz(); });
  document.querySelectorAll("[data-sktd]").forEach(c => c.onchange = () => { skDysk[+c.dataset.sktd].typ = c.value; pamiec.set("sk_dysk", skDysk); });
}
const skUstawienia = () => ({transfer: $("skTransfer").value === "1", formaty: $("skFormat").value.split(","),
  top_k: +$("skTopK").value, top_p: +$("skTopP").value, temperature: +$("skTemp").value, num_beams: +$("skBeams").value, gpu: gpuWybrane("skGpu")});
$("skUruchom").onclick = async () => {
  $("skBlad").textContent = "";
  const zG = [...document.querySelectorAll("[data-skg]:checked")].map(c => { const g = JSON.parse(c.dataset.skg); return {...g, typ: skTypy[g.id] || (g.typ_domyslny ? "auto" : "człowiek")}; });
  const zD = skDysk.filter(d => d.zaznaczony).map(d => ({model: d.sciezka, typ: d.typ}));
  const zP = [...document.querySelectorAll("[data-skpost]:checked")].filter(c => c.dataset.sklej === "1").map(c => c.dataset.skpost);
  const pominiete = [...document.querySelectorAll("[data-skpost]:checked")].filter(c => c.dataset.sklej !== "1").map(c => c.dataset.skpost);
  if (pominiete.length && !confirm(`Niesklejone z tekstury – pominięte w szkielecie: ${pominiete.join(", ")}.\nNajpierw „Sklej zaznaczone”. Kontynuować bez nich?`)) return;
  try { const r = await api("/api/szkielet/uruchom", {...skUstawienia(), elementy: [...zG, ...zD], postacie: zP, instancje: +$("skInst").value || 1, do_skutku: $("skSkutek").checked,
    proces_unreal: $("skProcesAuto").checked, wagi_proc: (+$("skProg").value || 8) / 100, wagi_k: +$("skK").value || 2.5}); odswiezStan(); }
  catch (e) { $("skBlad").textContent = e.message; }
};
const OPIS_TYPU = {czlowiek: "człowiek", zwierze: "zwierzę", ptak: "ptak", ryba: "ryba", inny: "inny obiekt"};
async function skPostacieIProces(w) {
  const p = (await api("/api/szkielet/postacie")).postacie;
  $("skPostacieIle").textContent = p.length ? `${p.length} · sklejone ${p.filter(x => x.sklejona).length} · ze szkieletem ${p.filter(x => x.szkielet_jest).length}` : "";
  $("skPostacie").innerHTML = p.length ? p.map(x => `<label class="small" style="display:block;padding:3px 6px;border:1px solid var(--line);border-radius:6px">
      <input type="checkbox" data-skpost="${esc(x.id)}" data-sklej="${x.sklejona ? 1 : 0}"> <b>${esc(x.id)}</b><br><span class="dim">${x.sklejona ? "sklejona z tekstury" : `<span style="color:var(--warn)">niesklejona – najpierw „Sklej”</span>`}${x.szkielet === "z tekstury" ? " · szkielet" : x.szkielet ? ` · <span style="color:var(--warn)">szkielet sprzed tekstury</span>` : ""}</span></label>`).join("")
    : `<div class="pusto">Brak postaci w zatwierdzone/.</div>`;
  $("skProces").innerHTML = w.wyniki.length ? w.wyniki.map(d => {
    const pr = d.proces || {}, k = pr.kontrola, wg = pr.wagi, r = pr.ruch;
    return `<tr><td><input type="checkbox" data-skproc="${esc(d.id)}" data-skglb="${esc(d.glb || "")}" data-skmid="${esc(d.manifest_id || d.id)}"></td><td><b>${esc(d.manifest_id || d.id)}</b></td><td>${esc(d.kosci ?? "")}</td>
      <td class="small">${k ? (k.ok ? `<b style="color:var(--ok)">OK</b>` : `<b style="color:var(--warn)">${esc(k.bledy.join("; "))}</b>`) : `<span class="dim">–</span>`}</td>
      <td class="small">${wg ? (wg.blad ? `<b style="color:var(--warn)">błąd</b>` : `poprawione ${wg.wierzcholkow_poprawionych}`) : `<span class="dim">–</span>`}</td>
      <td class="small">${r ? `ciągnięcie ${Math.round(r.ciagniecie * 100)}% · rozciąganie ${r.rozciagniete_proc.toFixed(2)}%` : `<span class="dim">–</span>`}</td></tr>`;
  }).join("") : `<tr><td colspan="6" class="pusto">Brak szkieletów.</td></tr>`;
}
$("skPostacieWsz").onchange = e => document.querySelectorAll("[data-skpost]").forEach(c => c.checked = e.target.checked);
$("skProcWsz").onchange = e => document.querySelectorAll("[data-skproc]").forEach(c => c.checked = e.target.checked);
async function skAkcja(url, cialo) { $("skBlad2").textContent = ""; try { await api(url, cialo); odswiezStan(); } catch (e) { $("skBlad2").textContent = e.message; } }
const skProcZaz = () => [...document.querySelectorAll("[data-skproc]:checked")];
$("skSklej").onclick = () => skAkcja("/api/szkielet/sklej", {ids: [...document.querySelectorAll("[data-skpost]:checked")].map(c => c.dataset.skpost)});
$("skKontrola").onclick = () => skAkcja("/api/szkielet/kontrola", {ids: skProcZaz().map(c => c.dataset.skproc)});
$("skWagi").onclick = () => skAkcja("/api/szkielet/wagi", {ids: skProcZaz().map(c => c.dataset.skproc), proc: (+$("skProg").value || 8) / 100, k: +$("skK").value || 2.5});
$("skRuch").onclick = () => skAkcja("/api/szkielet/ruch", {ids: skProcZaz().map(c => c.dataset.skproc)});
$("skBlender").onclick = () => skAkcja("/api/podglad/paczka", {elementy: skProcZaz().filter(c => c.dataset.skglb).map(c => ({plik: c.dataset.skglb, etykieta: c.dataset.skmid}))});
async function skOdswiezWyniki() {
  if (!output) { ["skGotowe", "skWyniki"].forEach(id => $(id).innerHTML = `<div class="pusto">Wybierz folder output (górny pasek).</div>`); return; }
  const w = await api("/api/szkielet/wyniki");
  $("skGotoweIle").textContent = w.gotowe.length ? `${w.gotowe.length}` : "";
  $("skGotowe").innerHTML = w.gotowe.length ? w.gotowe.map(g => `<div class="th sel"><input type="checkbox" class="cb" checked data-skg="${esc(JSON.stringify({model: g.model, id: g.id, typ_domyslny: g.typ_domyslny, ...asset(g)}))}">
      <div class="img"><img src="${plik(g.podglad)}" loading="lazy"></div><div class="nm" title="${esc(g.id)}${g.kategoria ? " · " + esc(g.kategoria) : ""}">${esc(g.id)}${g.kategoria ? ` <span class="dim">· ${esc(g.kategoria)}</span>` : ""}</div>${g.uwaga ? `<div class="small" style="color:var(--warn);padding:2px 6px;white-space:normal">⚠ ${esc(g.uwaga)}</div>` : ""}${skSelect(skTypy[g.id] || (g.typ_domyslny ? "auto" : "człowiek"), `data-sktg="${esc(g.id)}"`, g.typ_domyslny)}</div>`).join("")
    : `<div class="pusto">Brak – zaakceptuj modele w karcie 3 (✔).</div>`;
  document.querySelectorAll("[data-sktg]").forEach(c => c.onchange = () => { skTypy[c.dataset.sktg] = c.value; pamiec.set("sk_typy", skTypy); });
  $("skWyniki").innerHTML = w.wyniki.length ? w.wyniki.map(d => {
    const [t, k] = STATUS[d.ocena] || ["do oceny", "new"];
    const nazwane = d.typ !== "inny" ? (Object.keys(d.mapowanie_kosci || {}).length ? `<span class="tag t">nazwane ${Object.keys(d.mapowanie_kosci).length} (${esc(d.nazwy)})</span>` : `<span class="tag" style="color:var(--bad)">${esc(d.nazwy)}</span>`)
                                      : `<span class="tag n">nazwy: bone_0…</span>`;
    const root = d.root_dodany ? `<span class="tag t">Root ✓</span>` : d.typ !== "inny" ? `<span class="tag n">bez Root</span>` : "";
    const uwagi = (d.uwagi || []).length ? `<span class="tag" style="color:var(--warn)" title="${esc(d.uwagi.join("\n"))}">⚠ ${d.uwagi.length} uwag – najedź</span>` : "";
    const pliki = Object.entries(d.pliki || {}).map(([f, v]) => `<span class="tag t">${f.toUpperCase()} ${v.mb} MB</span>`).join("");
    return `<div class="k"><img src="${plik(d.poza, d.id + (d.ocena || ""))}" style="width:100%;display:block;background:#bfbfbf">
      <div class="info"><b>${esc(d.id)}</b> · ${OPIS_TYPU[d.typ] || d.typ}${d.typ_skad && d.typ_skad !== "model" ? ` <span class="dim">(${esc(d.typ_skad)})</span>` : ""} · <span class="st ${k}" style="position:static;background:none">${t}</span>${d.kategoria ? ` · ${esc(d.kategoria)}` : ""}<br>
        ${d.kosci} kości · ${d.wierzcholki.toLocaleString("pl")} wierzchołków<br>
        <span class="tag ${d.bez_wag ? "" : "t"}">${d.bez_wag} bez wag</span><span class="tag t">maks. ${d.max_wplywow} wpływy</span>${nazwane}${root}${uwagi}${pliki}</div>
      <div class="akc">${d.glb ? `<button class="btn" data-skpokaz="${esc(d.glb)}">🎬 Obejrzyj ruch w Blenderze</button>` : ""}<button class="btn" data-folder="${esc(d.katalog)}">📂 Pokaż pliki</button></div>
      <div class="akc"><button class="btn ${d.ocena === "zaakceptowany" ? "on-ok" : ""}" data-oc="zaakceptowany" data-krok="04_szkielet" data-id="${esc(d.id)}">✔ akceptuj</button>
        <button class="btn" data-skpowt="${esc(JSON.stringify({model: d.model, nadpisz: d.id, typ: OPIS_TYPU[d.typ] || d.typ, ...asset(d)}))}">↻ powtórz</button>
        <button class="btn ${d.ocena === "odrzucony" ? "on-bad" : ""}" data-oc="odrzucony" data-krok="04_szkielet" data-id="${esc(d.id)}">✕ odrzuć</button></div></div>`;
  }).join("") : `<div class="pusto">Brak szkieletów.</div>`;
  podepnijOceny();
  document.querySelectorAll("[data-skpokaz]").forEach(b => b.onclick = () => api("/api/szkielet/pokaz", {sciezka: b.dataset.skpokaz}));
  document.querySelectorAll("#skWyniki [data-folder]").forEach(b => b.onclick = () => api("/api/folder", {sciezka: b.dataset.folder}));
  await skPostacieIProces(w);
  document.querySelectorAll("[data-skpowt]").forEach(b => b.onclick = async () => {
    try { await api("/api/szkielet/uruchom", {...skUstawienia(), elementy: [JSON.parse(b.dataset.skpowt)]}); odswiezStan(); } catch (e) { $("skBlad").textContent = e.message; }
  });
}

// ---------- karta 5: Tekstury (postacie: 4 widoki – profile Qwen + rzut; reszta: TRELLIS.2) ----------
let tkOdznaczone = new Set(pamiec.get("tk_odznaczone", []));
$("tkUruchom").onclick = async () => {
  $("tkBlad").textContent = "";
  const el = [...document.querySelectorAll("[data-tk]:checked")].map(c => JSON.parse(c.dataset.tk));
  try {
    await api("/api/tekstury/uruchom", {elementy: el, gpu: gpuWybrane("tkGpu"), tex_czesc: +$("tkTexCzesc").value, tex_caly: +$("tkTexCaly").value,
                                       wyostrz: $("tkWyostrz").checked, formaty: $("tkFormat").value.split(",")});
    odswiezStan();
  } catch (e) { $("tkBlad").textContent = e.message; }
};
function tk4w(d) {     // tekstura z 4 widoków: zgodność obrysu profili Qwena z bryłą (IoU; poniżej 0,95 – do sprawdzenia)
  const pr = Object.entries(d.profile || {}).map(([v, x]) => `<span class="tag ${(x.iou || 0) >= 0.95 ? "t" : ""}" ${(x.iou || 0) < 0.95 ? `style="color:var(--bad)"` : ""}>${v === "profil_lewy" ? "lewy" : "prawy"} ${x.iou ?? "?"}${x.seed === 7 ? " (2. próba)" : ""}</span>`).join("");
  return `${esc(d.manifest_id || "")} · 4 widoki${d.wzrost_m ? ` · ${d.wzrost_m} m` : ""} · ${(d.trojkaty || 0).toLocaleString("pl")} trójkątów${d.czas_s ? ` · ${Math.round(d.czas_s)} s` : ""}<br>profile: ${pr || "–"}`;
}
async function tkOdswiezWyniki() {
  if (!output) { ["tkGotowe", "tkWyniki"].forEach(id => $(id).innerHTML = `<div class="pusto">Wybierz folder output (górny pasek).</div>`); return; }
  const w = await api("/api/tekstury/wyniki");
  $("tkWyostrz").disabled = !w.wyostrz;
  $("tkGotoweIle").textContent = w.gotowe.length ? `${w.gotowe.length}` : "";
  $("tkGotowe").innerHTML = w.gotowe.length ? w.gotowe.map(g => {
    const zaz = !tkOdznaczone.has(g.id);
    return `<div class="th ${zaz ? "sel" : ""}"><input type="checkbox" class="cb" data-tk="${esc(JSON.stringify(g))}" data-tkid="${esc(g.id)}" ${zaz ? "checked" : ""}>
      <div class="img"><img src="${plik(g.podglad)}" loading="lazy"></div><div class="nm" title="${esc(g.id)}${g.kategoria ? " · " + esc(g.kategoria) : ""}">${esc(g.id)}</div>
      <div class="small dim" style="padding:0 6px 6px;font-size:10.5px">${{czesci: "cięcie wg kości", "4widoki": "4 widoki: profile Qwen + rzut"}[g.tryb] || "w całości"}${g.rodzaj === "szkielet" ? " · ze szkieletem" : ""}${g.kategoria ? ` · ${esc(g.kategoria)}` : ""}${g.obraz_przod ? "" : `<br><span style="color:var(--bad)">brak arkusza z karty 1</span>`}</div></div>`;
  }).join("") : `<div class="pusto">Brak – zaakceptuj szkielety w karcie 5 albo modele bez szkieletu w karcie 3.</div>`;
  document.querySelectorAll("[data-tk]").forEach(c => c.onchange = () => { c.checked ? tkOdznaczone.delete(c.dataset.tkid) : tkOdznaczone.add(c.dataset.tkid); pamiec.set("tk_odznaczone", [...tkOdznaczone]); c.closest(".th").classList.toggle("sel", c.checked); });
  $("tkWyniki").innerHTML = w.wyniki.length ? w.wyniki.map(d => {
    const [t, k] = STATUS[d.ocena] || ["do oceny", "new"];
    const czesci = Object.keys(d.czesci || {});
    const szk = d.szkielet && typeof d.szkielet === "object" ? `<span class="tag t">szkielet ${d.szkielet.kosci} kości · ${esc(d.szkielet.korzen)}${d.szkielet.bez_wag ? ` · ${d.szkielet.bez_wag} bez wag` : ""}</span>` : d.rodzaj === "szkielet" ? `<span class="tag" style="color:var(--bad)">szkielet nieprzypięty</span>` : `<span class="tag n">statyczny</span>`;
    const pliki = Object.entries(d.pliki || {}).map(([f, v]) => `<span class="tag t">${f.toUpperCase()} ${v.mb} MB</span>`).join("");
    const czasy = Object.values(d.czasy_czesci || {}).reduce((a, b) => a + b, 0);
    return `<div class="k"><img src="${plik(d.podglad, d.czas_s + d.id)}" style="width:100%;display:block;background:#bfbfbf">
      <div class="info"><b>${esc(d.id)}</b> · <span class="st ${k}" style="position:static;background:none">${t}</span>${d.kategoria ? ` · ${esc(d.kategoria)}` : ""}<br>
        ${d.tryb === "4widoki" ? tk4w(d) : `${(d.trojkaty || 0).toLocaleString("pl")} trójkątów · ${czesci.length} ${czesci.length === 1 ? "tekstura" : "tekstur"} (${esc(czesci.join(", "))}) · ${Math.round(czasy)} s + ${d.czas_s} s`}<br>${szk}${pliki}</div>
      <div class="akc">${d.glb ? `<button class="btn" data-blender="${esc(d.glb)}">🧊 Obejrzyj w 3D</button>` : ""}<button class="btn" data-folder="${esc(d.katalog)}">📂 Pokaż pliki</button></div>
      <div class="akc"><button class="btn ${d.ocena === "zaakceptowany" ? "on-ok" : ""}" data-oc="zaakceptowany" data-krok="05_tekstury" data-id="${esc(d.id)}">✔ akceptuj</button>
        <button class="btn" data-tkpowt="${esc(JSON.stringify({id: d.id, nadpisz: d.id, model: d.model, rig: d.rig, model_clean: d.model_clean, rodzaj: d.rodzaj, tryb: d.tryb, obraz_przod: null, ...asset(d)}))}">↻ powtórz</button>
        <button class="btn ${d.ocena === "odrzucony" ? "on-bad" : ""}" data-oc="odrzucony" data-krok="05_tekstury" data-id="${esc(d.id)}">✕ odrzuć</button></div></div>`;
  }).join("") : `<div class="pusto">Brak oteksturowanych modeli.</div>`;
  podepnijOceny();
  document.querySelectorAll("#tkWyniki [data-blender]").forEach(b => b.onclick = () => api("/api/blender", {sciezka: b.dataset.blender}));
  document.querySelectorAll("#tkWyniki [data-folder]").forEach(b => b.onclick = () => api("/api/folder", {sciezka: b.dataset.folder}));
  document.querySelectorAll("[data-tkpowt]").forEach(b => b.onclick = async () => {
    const d = JSON.parse(b.dataset.tkpowt); const g = w.gotowe.find(x => x.id === d.id) || {};
    try { await api("/api/tekstury/uruchom", {elementy: [{...g, ...d, obraz_przod: g.obraz_przod || d.obraz_przod, obraz_tyl: g.obraz_tyl}], gpu: gpuWybrane("tkGpu"), tex_czesc: +$("tkTexCzesc").value, tex_caly: +$("tkTexCaly").value, wyostrz: $("tkWyostrz").checked, formaty: $("tkFormat").value.split(",")}); odswiezStan(); }
    catch (e) { $("tkBlad").textContent = e.message; }
  });
}

// ---------- karta 6: Animacja ----------
let anPresetyWyb = new Set(pamiec.get("an_presety", ["stanie", "chod", "bieg"]));
let anSek = pamiec.get("an_sek", [{prompt: "", sekundy: 3}, {prompt: "", sekundy: 3}]);
let anPostacieDysk = pamiec.get("an_postacie_dysk", []);   // [{sciezka, zaznaczony}]
let anRuchyWyb = pamiec.get("an_ruchy_wyb", null);          // null = wszystkie zaakceptowane
let anPresety = [];                                          // lista: 1 krok = ruch, 2+ kroki = seria
document.querySelectorAll("#anTryb button").forEach(b => b.onclick = () => {
  document.querySelectorAll("#anTryb button").forEach(x => x.classList.toggle("on", x === b));
  $("anTabPoj").classList.toggle("hide", b.dataset.t !== "poj"); $("anTabSer").classList.toggle("hide", b.dataset.t !== "ser");
  pamiec.set("an_tryb", b.dataset.t);
});
document.querySelector(`#anTryb [data-t="${pamiec.get("an_tryb", "poj")}"]`)?.click();
function anRysujSek() {
  $("anSekwencja").innerHTML = anSek.map((k, i) => `<div class="sekw"><span class="dim">${i + 1}.</span><input type="text" data-skp="${i}" value="${esc(k.prompt)}" placeholder="np. A woman walks forward.">
    <input type="number" data-sks="${i}" value="${k.sekundy}" min="1" max="30" title="sekundy"><button class="btn" data-skx="${i}" style="padding:2px">✕</button></div>`).join("");
  document.querySelectorAll("[data-skp]").forEach(c => c.onchange = () => { anSek[+c.dataset.skp].prompt = c.value; pamiec.set("an_sek", anSek); });
  document.querySelectorAll("[data-sks]").forEach(c => c.onchange = () => { anSek[+c.dataset.sks].sekundy = +c.value; pamiec.set("an_sek", anSek); });
  document.querySelectorAll("[data-skx]").forEach(b => b.onclick = () => { anSek.splice(+b.dataset.skx, 1); if (!anSek.length) anSek.push({prompt: "", sekundy: 3}); pamiec.set("an_sek", anSek); anRysujSek(); });
}
$("anSekDodaj").onclick = () => { anSek.push({prompt: "", sekundy: 3}); pamiec.set("an_sek", anSek); anRysujSek(); };
const anChip = p => `<label class="${anPresetyWyb.has(p.nazwa) ? "on" : ""}" title="${esc(p.kroki.map(k => `${k.prompt} (${k.sekundy} s)`).join(" → "))}"><input type="checkbox" data-pr="${esc(p.nazwa)}" ${anPresetyWyb.has(p.nazwa) ? "checked" : ""}> ${esc(p.nazwa)}${p.kroki.length > 1 ? ` <span class="dim">(${p.kroki.length} kroki)</span>` : ""} <b data-prx="${esc(p.nazwa)}" style="cursor:pointer;color:var(--dim)" title="usuń z listy">×</b></label>`;
function anRysujPresety() {
  const poj = anPresety.filter(p => p.kroki.length === 1), ser = anPresety.filter(p => p.kroki.length > 1);
  $("anPresety").innerHTML = poj.length ? poj.map(anChip).join("") : `<span class="dim small">lista pusta</span>`;
  $("anSerie").innerHTML = ser.length ? ser.map(anChip).join("") : `<span class="dim small">lista pusta</span>`;
  const ileP = poj.filter(p => anPresetyWyb.has(p.nazwa)).length, ileS = ser.filter(p => anPresetyWyb.has(p.nazwa)).length;
  $("anIlePoj").textContent = `(${ileP})`; $("anIleSer").textContent = `(${ileS})`;
  $("anIle").textContent = `zaznaczone: ${ileP} ruchów + ${ileS} serii · ~20–30 s na ruch · RTX 3090`;
  document.querySelectorAll("[data-pr]").forEach(c => c.onchange = () => { c.checked ? anPresetyWyb.add(c.dataset.pr) : anPresetyWyb.delete(c.dataset.pr); pamiec.set("an_presety", [...anPresetyWyb]); anRysujPresety(); });
  document.querySelectorAll("[data-prx]").forEach(b => b.onclick = async e => {
    e.preventDefault();
    if (!confirm(`Usunąć „${b.dataset.prx}” z listy?`)) return;
    anPresety = (await api("/api/animacja/lista_usun", {nazwa: b.dataset.prx})).presety;
    anPresetyWyb.delete(b.dataset.prx); pamiec.set("an_presety", [...anPresetyWyb]); anRysujPresety();
  });
}
async function anDodajDoListy(nazwa, kroki) {
  $("anBlad").textContent = "";
  const przed = new Set(anPresety.map(p => p.nazwa));
  try { anPresety = (await api("/api/animacja/lista_dodaj", {nazwa, kroki})).presety; } catch (e) { $("anBlad").textContent = e.message; return false; }
  anPresety.filter(p => !przed.has(p.nazwa)).forEach(p => anPresetyWyb.add(p.nazwa));
  pamiec.set("an_presety", [...anPresetyWyb]); anRysujPresety(); return true;
}
$("anWlasnyDodaj").onclick = async () => {
  if (!$("anWlasny").value.trim()) { $("anBlad").textContent = "wpisz opis ruchu"; return; }
  if (await anDodajDoListy($("anWlasnyNazwa").value.trim(), [{prompt: $("anWlasny").value, sekundy: +$("anWlasnySek").value}])) $("anWlasnyNazwa").value = $("anWlasny").value = "";
};
$("anSerDodaj").onclick = async () => {
  const sk = anSek.filter(k => k.prompt.trim());
  if (sk.length < 2) { $("anBlad").textContent = "seria potrzebuje co najmniej 2 kroków z opisem"; return; }
  if (await anDodajDoListy($("anSekNazwa").value.trim(), sk)) { anSek = [{prompt: "", sekundy: 3}, {prompt: "", sekundy: 3}]; pamiec.set("an_sek", anSek); $("anSekNazwa").value = ""; anRysujSek(); }
};
$("anGeneruj").onclick = async () => {
  $("anBlad").textContent = "";
  const zad = anPresety.filter(p => anPresetyWyb.has(p.nazwa)).map(p => ({nazwa: p.nazwa, kroki: p.kroki}));
  try { await api("/api/animacja/generuj", {zadania: zad, seed: $("anSeed").value === "" ? null : +$("anSeed").value, warianty: +$("anWarianty").value, kroki_dyfuzji: +$("anKroki").value}); odswiezStan(); }
  catch (e) { $("anBlad").textContent = e.message; }
};
const anZapiszDysk = () => pamiec.set("an_postacie_dysk", anPostacieDysk);
$("anPostacDysk").onclick = async () => { const s = (await api("/api/wybierz", {rodzaj: "modele"})).sciezki; const juz = new Set(anPostacieDysk.map(d => d.sciezka)); s.forEach(x => juz.has(x) || anPostacieDysk.push({sciezka: x, zaznaczony: true})); anZapiszDysk(); anOdswiezWyniki(); };
$("anPostacWyczysc").onclick = () => { anPostacieDysk = []; anZapiszDysk(); anOdswiezWyniki(); };
$("anNaloz").onclick = async () => {
  $("anBladB").textContent = "";
  const p = [...document.querySelectorAll("[data-anp]:checked")].map(c => JSON.parse(c.dataset.anp));
  const r = [...document.querySelectorAll("[data-anr]:checked")].map(c => c.dataset.anr);
  try { await api("/api/animacja/naloz", {postacie: p, ruchy: r, fbx: $("anFbx").checked, w_miejscu: $("anMiejsce").checked}); odswiezStan(); }
  catch (e) { $("anBladB").textContent = e.message; }
};
const ocenaPrzyciski = (atr, ocena) => `<button class="btn ${ocena === "zaakceptowany" ? "on-ok" : ""}" ${atr} data-ocv="zaakceptowany" title="akceptuj">✔</button><button class="btn ${ocena === "odrzucony" ? "on-bad" : ""}" ${atr} data-ocv="odrzucony" title="odrzuć">✕</button>`;
async function anOdswiezWyniki() {
  if (!anPresety.length) { try { anPresety = (await api("/api/animacja/wyniki")).presety; anRysujPresety(); } catch {} }   // lista gotowych ruchów – zawsze, także bez outputu
  if (!output) { ["anRuchy", "anPostacie", "anRuchyWybor", "anWyniki"].forEach(id => $(id).innerHTML = `<div class="pusto">Wybierz folder output (górny pasek).</div>`); return; }
  const w = await api("/api/animacja/wyniki");
  if (!anPresety.length) { anPresety = w.presety; anRysujPresety(); }
  $("anRuchy").innerHTML = w.ruchy.length ? w.ruchy.map(r => {
    const [t, k] = STATUS[r.ocena] || ["do oceny", "new"];
    return `<div class="klip"><span>🎞️</span><span class="nz" title="${esc(r.prompt)}"><b>${esc(r.id)}</b> · ${r.sekundy.reduce((a, b) => a + b, 0)} s · ${esc(r.prompt)}</span>
      <span class="st ${k}" style="position:static;background:none;font-size:10.5px">${t}</span>
      <button class="btn" data-anpokaz="${esc(r.bvh)}">▶ podgląd</button>${ocenaPrzyciski(`data-krok="06_animacja/ruchy" data-id="${esc(r.id)}"`, r.ocena)}</div>`;
  }).join("") : `<div class="pusto">Biblioteka jest pusta.</div>`;
  const zaakc = w.ruchy.filter(r => r.ocena === "zaakceptowany");
  $("anRuchyIle").textContent = zaakc.length ? `${zaakc.length}` : "";
  const wyb = anRuchyWyb === null ? new Set(zaakc.map(r => r.id)) : new Set(anRuchyWyb);
  $("anRuchyWybor").innerHTML = zaakc.length ? zaakc.map(r => `<label class="${wyb.has(r.id) ? "on" : ""}"><input type="checkbox" data-anr="${esc(r.id)}" ${wyb.has(r.id) ? "checked" : ""}> ${esc(r.id)}</label>`).join("")
    : `<div class="pusto">Brak – zaakceptuj ruchy w bibliotece (✔).</div>`;
  document.querySelectorAll("[data-anr]").forEach(c => c.onchange = () => { anRuchyWyb = [...document.querySelectorAll("[data-anr]:checked")].map(x => x.dataset.anr); pamiec.set("an_ruchy_wyb", anRuchyWyb); c.closest("label").classList.toggle("on", c.checked); });
  const post = [...w.postacie.map(p => `<div class="th ${p.animowalna ? "sel" : "wyl"}"><input type="checkbox" class="cb" ${p.animowalna ? `checked data-anp="${esc(JSON.stringify({model: p.model, id: p.id}))}"` : "disabled"}>
      <div class="img"><img src="${plik(p.podglad)}" loading="lazy"></div><div class="nm" title="${esc(p.powod)}" ${p.animowalna ? "" : 'style="white-space:normal"'}>${esc(p.id)}${p.animowalna ? "" : `<br><span style="color:var(--warn)">${esc(p.powod)}</span>`}</div></div>`),
    ...anPostacieDysk.map(d => `<div class="th sel"><input type="checkbox" class="cb" checked data-anp="${esc(JSON.stringify({model: d.sciezka}))}"><div class="img">🧊</div><div class="nm">${esc(d.sciezka.split("/").pop())}</div></div>`)];
  $("anPostacie").innerHTML = post.length ? post.join("") : `<div class="pusto">Brak – zrób szkielet postaci z tekstury w karcie 5 (✔) albo wybierz z dysku.</div>`;
  $("anWyniki").innerHTML = w.wyniki.length ? w.wyniki.map(d => `<div class="k">
      <div class="info"><b>${esc(d.id)}</b> · ${d.klipy.length} klipów${d.w_miejscu ? " · w miejscu" : ""} · ${Object.entries(d.pliki || {}).map(([f, v]) => `${f.toUpperCase()} ${v.mb} MB`).join(" · ")}</div>
      <div class="klipy">${d.klipy.map(k => `<div class="klip"><span class="nz">${esc(k.nazwa)} · ${k.klatki} klatek</span>${ocenaPrzyciski(`data-klip="${esc(k.nazwa)}" data-postac="${esc(d.id)}"`, k.ocena)}</div>`).join("")}</div>
      <div class="akc"><button class="btn" data-anpostac="${esc(d.blend)}">🎬 Obejrzyj w Blenderze</button><button class="btn" data-folder="${esc(d.katalog)}">📂 Pokaż pliki</button></div></div>`).join("")
    : `<div class="pusto">Brak animowanych postaci.</div>`;
  document.querySelectorAll("[data-ocv][data-krok]").forEach(b => b.onclick = async () => {
    const nowa = b.classList.contains("on-ok") ? null : b.dataset.ocv;
    if (nowa === "odrzucony" && !confirm(`Odrzucić i usunąć ruch „${b.dataset.id}”? Plik ruchu zostanie skasowany.`)) return;
    await api("/api/ocena", {krok: b.dataset.krok, id: b.dataset.id, ocena: nowa}); odswiezWyniki();
  });
  document.querySelectorAll("[data-ocv][data-klip]").forEach(b => b.onclick = async () => {
    const nowa = b.classList.contains("on-ok") ? null : b.dataset.ocv;
    if (nowa === "odrzucony" && !confirm(`Usunąć klip „${b.dataset.klip}” z postaci „${b.dataset.postac}”? Plik postaci zostanie przebudowany bez niego.`)) return;
    await api("/api/animacja/ocena_klipu", {postac: b.dataset.postac, klip: b.dataset.klip, ocena: nowa}); odswiezStan(); odswiezWyniki();
  });
  document.querySelectorAll("[data-anpokaz]").forEach(b => b.onclick = () => api("/api/animacja/pokaz_ruch", {sciezka: b.dataset.anpokaz}));
  document.querySelectorAll("[data-anpostac]").forEach(b => b.onclick = () => api("/api/animacja/pokaz_postac", {sciezka: b.dataset.anpostac}));
  document.querySelectorAll("#anWyniki [data-folder]").forEach(b => b.onclick = () => api("/api/folder", {sciezka: b.dataset.folder}));
}

// ---------- karta 7: Eksport do silnika (Unreal) ----------
let ekOdznaczone = new Set(pamiec.get("ek_odznaczone", []));   // id odznaczone ręcznie (domyślnie zaznaczone są nowe, nie te już w indeksie)
$("ekManifestWybierz").onclick = async () => {
  const r = await api("/api/wybierz", {rodzaj: "manifest"});
  if (!r.sciezki.length) return;
  try { await api("/api/eksport/manifest", {sciezka: r.sciezki[0]}); ekOdswiezWyniki(); } catch (e) { $("ekBlad").textContent = e.message; }
};
$("ekManifestWyczysc").onclick = async () => { await api("/api/eksport/manifest", {sciezka: ""}); ekOdswiezWyniki(); };
$("ekFolder").onclick = () => output && api("/api/folder", {sciezka: output + "/07_eksport"});
$("ekTestFbx").onclick = async () => {
  $("ekBlad2").textContent = "";
  const ids = [...document.querySelectorAll("[data-ekidx]:checked")].map(c => c.dataset.ekidx);
  try { await api("/api/eksport/test_fbx", {ids}); odswiezStan(); } catch (e) { $("ekBlad2").textContent = e.message; }
};
$("ekUruchom").onclick = async () => {
  $("ekBlad").textContent = "";
  const el = [...document.querySelectorAll("[data-ek]:checked")].map(c => JSON.parse(c.dataset.ek));
  try { await api("/api/eksport/uruchom", {elementy: el}); odswiezStan(); } catch (e) { $("ekBlad").textContent = e.message; }
};
async function ekOdswiezWyniki() {
  if (!output) { ["ekGotowe", "ekIndeks"].forEach(id => $(id).innerHTML = `<div class="pusto">Wybierz folder output (górny pasek).</div>`); return; }
  const w = await api("/api/eksport/wyniki");
  const os = (w.konfig.UNREAL_OSIE || {});
  $("ekOsie").textContent = `${os.axis_forward || "?"} / ${os.axis_up || "?"}${os.potwierdzone ? ", potwierdzone w Unrealu" : ", NIEPOTWIERDZONE – test importu w Unrealu przed masowym eksportem"}`;
  $("ekUwaga").style.display = os.potwierdzone ? "none" : "block";
  $("ekUwaga").textContent = "Osie FBX nie są jeszcze potwierdzone testem w Unrealu (jedna postać + jeden moduł 4 m: kierunek przodu, 220 jednostek dla ściany 2,2 m, Root jako korzeń). Wynik wpisz do configs/eksport.json (UNREAL_OSIE).";
  $("ekGotoweIle").textContent = w.gotowe.length ? `${w.gotowe.length}` : "";
  $("ekGotowe").innerHTML = w.gotowe.length ? w.gotowe.map(g => {
    const zaz = !ekOdznaczone.has(g.id_eksportu) && !g.w_indeksie;
    const nazwa = (g.rodzaj === "szkielet" ? "SK_" : "SM_") + g.id_eksportu;
    return `<div class="th ${zaz ? "sel" : ""}"><input type="checkbox" class="cb" data-ek="${esc(JSON.stringify(g))}" data-ekid="${esc(g.id_eksportu)}" ${zaz ? "checked" : ""}>
      <div class="img"><img src="${plik(g.podglad)}" loading="lazy"></div><div class="nm" title="${esc(g.id)} → ${esc(nazwa)}${g.kategoria ? " · " + esc(g.kategoria) : ""}">${esc(nazwa)}</div>
      <div class="small dim" style="padding:0 6px 6px;font-size:10.5px">${g.rodzaj === "szkielet" ? `szkielet: ${esc(g.szkielet)}${g.root ? " · Root" : " · bez Root"}<br><label title="Wzrost w eksporcie: siatka i szkielet skalowane razem, stopy na z = 0. Tabela configs/wzrost_postaci.json > manifest (z:H) > 1,70 m dla człowieka; puste = bez skalowania (inne szkielety). Zmiana zapisuje się w tabeli; wyczyszczenie usuwa ręczny wpis.">wzrost <input type="number" step="0.01" min="0.2" max="5" class="ekWzrost" data-ekwz="${esc(g.id_eksportu)}" value="${g.wzrost ?? ""}" style="width:58px;font-size:10.5px;padding:1px 3px"> m${g.wzrost_z_tabeli ? "" : (g.wzrost ? " <span title=\"z manifestu albo domyślne 1,70 m\">*</span>" : "")}</label>` : "statyczny"}${g.kategoria ? ` · ${esc(g.kategoria)}` : ""}${g.w_indeksie ? `<br><span class="tag t">w indeksie ${esc(g.w_indeksie.slice(0, 16))}</span>` : ""}</div></div>`;
  }).join("") : `<div class="pusto">Brak – zaakceptuj modele w karcie 3 (statyczne) lub 4 (ze szkieletem).</div>`;
  document.querySelectorAll("[data-ekwz]").forEach(i => i.onchange = async () => {
    $("ekBlad").textContent = "";
    const v = i.value.trim() === "" ? null : parseFloat(i.value.replace(",", "."));
    try { await api("/api/eksport/wzrost", {id: i.dataset.ekwz, wzrost: v}); } catch (e) { $("ekBlad").textContent = e.message; }
    ekOdswiezWyniki();
  });
  document.querySelectorAll("[data-ek]").forEach(c => c.onchange = () => { c.checked ? ekOdznaczone.delete(c.dataset.ekid) : ekOdznaczone.add(c.dataset.ekid); pamiec.set("ek_odznaczone", [...ekOdznaczone]); c.closest(".th").classList.toggle("sel", c.checked); });
  const l = w.licznik || {};
  $("ekManifestSciezka").textContent = l.manifest || "— nie wybrano —";
  $("ekLicznik").innerHTML = !l.manifest ? `<div class="pusto">Wybierz manifest, żeby zobaczyć braki.</div>` : l.blad ? `<span class="blad">${esc(l.blad)}</span>`
    : `<b>${l.wyeksportowane} / ${l.w_manifescie}</b> ID z manifestu ma plik FBX w indeksie · <b style="color:${l.brakuje.length ? "var(--warn)" : "var(--ok)"}">brakuje: ${l.brakuje.length}</b>${l.spoza_manifestu.length ? ` · spoza manifestu: ${l.spoza_manifestu.length}` : ""}
       ${l.brakuje.length ? `<details style="margin-top:6px"><summary class="dim small" style="cursor:pointer">lista brakujących ID</summary><div class="small dim" style="word-break:break-all;margin-top:4px">${l.brakuje.map(esc).join(", ")}</div></details>` : ""}`;
  $("ekIndeksIle").textContent = w.indeks.length ? `${w.indeks.length} wpisów` : "";
  $("ekIndeks").innerHTML = w.indeks.length ? w.indeks.map(x => `<tr><td><input type="checkbox" data-ekidx="${esc(x.id)}" data-ekmodel="${esc(x.zrodlo_model || "")}"></td><td><b>${esc(x.id)}</b></td><td>${esc(x.category || "")}</td><td class="small">${esc(x.plik_fbx)}</td><td>${(x.tekstury || []).length}</td><td>${esc(x.szkielet)}${x.korzen ? ` <span class="dim">(${esc(x.korzen)})</span>` : ""}${x.wzrost ? `<br><span class="small dim" title="wzrost przed → po skalowaniu">wzrost ${x.wzrost.przed_m.toFixed(2)} → ${x.wzrost.po_m.toFixed(2)} m</span>` : ""}</td><td>${(x.trojkaty || 0).toLocaleString("pl")}</td><td>${(x.wymiary_m || []).map(v => v.toFixed(2)).join(" × ")}</td><td class="small">${esc(x.origin || "")}</td><td class="small dim">${esc(x.data || "")}</td><td class="small">${ekTestFbxOpis(x)}${ekTestOpis(x)}</td></tr>`).join("")
    : `<tr><td colspan="11" class="pusto">Indeks pusty – nic jeszcze nie wyeksportowano.</td></tr>`;
}

function ekTestFbxOpis(x) {
  const t = x.test_fbx;
  if (!t) return `<span class="dim">FBX: bez testu</span><br>`;
  const uw = (t.uwagi || []).length ? ` <span style="color:var(--warn)" title="${esc(t.uwagi.join("\n"))}">⚠ ${t.uwagi.length}</span>` : "";
  return (t.ok ? `<b style="color:var(--ok)" title="${esc(t.data || "")}">FBX OK</b>` : `<b style="color:var(--warn)" title="${esc((t.bledy || []).join("\n"))}">FBX BŁĄD: ${esc((t.bledy || []).join("; "))}</b>`) + uw + "<br>";
}

function ekTestOpis(x) {
  const t = x.test_ue;
  if (!t) return `<span class="dim">bez testu</span>`;
  const st = t.ok ? `<b style="color:var(--ok)">test OK</b>` : `<b style="color:var(--warn)" title="${esc((t.bledy || []).join("\n"))}">BŁĄD: ${esc((t.bledy || []).join("; "))}</b>`;
  const uw = (t.uwagi || []).length ? ` <span style="color:var(--warn)" title="${esc(t.uwagi.join("\n"))}">⚠ ${esc(t.uwagi.join("; "))}</span>` : "";
  return `${st}${uw}<br><span class="dim">${esc(t.kategoria_gry || "")}${x.w_grze ? " · w folderze gry" : ""}</span>`;
}
const ekZaznaczone = () => [...document.querySelectorAll("[data-ekidx]:checked")];
$("ekWszystkie").onchange = e => document.querySelectorAll("[data-ekidx]").forEach(c => c.checked = e.target.checked);
async function ekAkcja(url, cialo) {
  $("ekBlad2").textContent = "";
  try { await api(url, cialo); odswiezStan(); } catch (e) { $("ekBlad2").textContent = e.message; }
}
$("ekTest").onclick = () => ekAkcja("/api/unreal/test", {ids: ekZaznaczone().map(c => c.dataset.ekidx)});
$("ekDoGry").onclick = () => ekAkcja("/api/unreal/do_gry", {ids: ekZaznaczone().map(c => c.dataset.ekidx)});
$("ekImport").onclick = () => ekAkcja("/api/unreal/import", {});
$("ekBlender").onclick = () => ekAkcja("/api/podglad/paczka", {elementy: ekZaznaczone().filter(c => c.dataset.ekmodel).map(c => ({plik: c.dataset.ekmodel, etykieta: c.dataset.ekidx}))});

// ---------- karta 1: postać z opisu, manifest uzupełnień (proces 3.11.2026) ----------
async function grWczytaj(m) {
  if (!m) return;
  let p; try { p = (await api("/api/grafiki/postacie", {manifest: m})).postacie; } catch (e) { $("grBlad").textContent = e.message; return; }
  $("grManPostS").textContent = m;
  $("grLista").innerHTML = p.length ? p.map(x => `<tr><td><input type="checkbox" data-gr="${esc(x.id)}"></td><td><b>${esc(x.id)}</b></td><td class="small">${esc(x.opis.slice(0, 160))}${x.opis.length > 160 ? "…" : ""}</td><td class="small">${x.zatwierdzona ? "zatwierdzona" : ""}${x.wygenerowana ? " · nowa grafika" : ""}</td></tr>`).join("") : `<tr><td colspan="4" class="pusto">Brak postaci (category character / creature).</td></tr>`;
}
const grZaz = () => [...document.querySelectorAll("[data-gr]:checked")].map(c => c.dataset.gr);
async function grAkcja(url, cialo) { $("grBlad").textContent = ""; try { await api(url, cialo); odswiezStan(); grWczytaj($("grManPostS").textContent); } catch (e) { $("grBlad").textContent = e.message; } }
$("grManPost").onclick = async () => { const r = await api("/api/wybierz", {rodzaj: "manifest"}); if (r.sciezki.length) grWczytaj(r.sciezki[0]); };
$("grWsz").onchange = e => document.querySelectorAll("[data-gr]").forEach(c => c.checked = e.target.checked);
$("grGeneruj").onclick = () => grAkcja("/api/grafiki/postac_z_opisu", {manifest: $("grManPostS").textContent, ids: grZaz(), seed: +$("grSeed").value || 42, dodatek: $("grDodatek").value});
$("grAkceptuj").onclick = () => grAkcja("/api/grafiki/akceptuj", {manifest: $("grManPostS").textContent, ids: grZaz()});
async function grSzablon() {
  const r = await api("/api/grafiki/szablon"); const sz = r.szablon || {};
  $("grPoczatek").value = sz.poczatek || ""; $("grKoniec").value = sz.koniec || ""; $("grObetnij").value = sz.obetnij || ""; grSzept = r.z_pliku;
}
let grSzept = null;
$("grSzablonZapisz").onclick = () => grAkcja("/api/grafiki/szablon", {poczatek: $("grPoczatek").value, koniec: $("grKoniec").value, obetnij: $("grObetnij").value});
$("grSzablonSzept").onclick = () => { if (grSzept) { $("grPoczatek").value = grSzept.poczatek; $("grKoniec").value = grSzept.koniec; $("grObetnij").value = grSzept.obetnij; } };
$("grManUzup").onclick = async () => { const r = await api("/api/wybierz", {rodzaj: "manifest"}); if (r.sciezki.length) $("grManUzupS").textContent = r.sciezki[0]; };
$("grUzupGeneruj").onclick = () => grAkcja("/api/grafiki/manifest_uzupelnien", {manifest: $("grManUzupS").textContent});

// ---------- karta 3: przedmioty i moduły z manifestu (proces 3.11.2026) ----------
let prPoz = [];
async function prWczytaj(m) {
  if (!m) return;
  try { prPoz = (await api("/api/przygotowanie/pozycje", {manifest: m})).pozycje; } catch (e) { $("prBlad").textContent = e.message; return; }
  $("prManifestSciezka").textContent = m;
  $("prLista").innerHTML = prPoz.length ? prPoz.map(x => `<tr data-prid="${esc(x.id)}"><td><input type="checkbox" data-pr="${esc(x.id)}"></td><td><b>${esc(x.id)}</b></td><td class="small">${esc(x.nazwa || "")}</td><td class="small">${esc(x.grupa || "")}</td><td class="small">${esc(x.size_cm || "")}</td>
      <td><select data-prt><option value="jak_podglad" ${x.tryb === "jak_podglad" || !x.tryb ? "selected" : ""}>jak w podglądzie</option><option value="lezacy" ${x.tryb === "lezacy" ? "selected" : ""}>leżący</option><option value="dokladne" ${x.tryb === "dokladne" ? "selected" : ""}>dokładne</option></select></td>
      <td><select data-prp><option value="srodek">środek podstawy</option><option value="rog">dolny róg</option></select></td><td><input type="checkbox" data-prl></td><td><input type="checkbox" data-pro></td><td><input type="number" data-prw step="0.01" placeholder="–" style="width:60px"></td><td><input data-prs placeholder="np. 100 × 15 × 20" style="width:110px"></td>
      <td class="small">${x.przygotowany ? esc(x.przygotowany.map(v => Math.round(v)).join(" × ")) + " cm" + (x.ocena ? " · " + esc(x.ocena) : "") : `<span class="dim">–</span>`}</td></tr>`).join("") : `<tr><td colspan="12" class="pusto">Brak brył dla pozycji tego manifestu.</td></tr>`;
}
const prZaz = () => [...document.querySelectorAll("[data-pr]:checked")].map(c => c.closest("tr"));
$("prManifest").onclick = async () => { const r = await api("/api/wybierz", {rodzaj: "manifest"}); if (r.sciezki.length) prWczytaj(r.sciezki[0]); };
$("prWsz").onchange = e => document.querySelectorAll("[data-pr]").forEach(c => c.checked = e.target.checked);
$("prUruchom").onclick = async () => {
  $("prBlad").textContent = "";
  const el = prZaz().map(t => ({id: t.dataset.prid, tryb: t.querySelector("[data-prt]").value, piwot: t.querySelector("[data-prp]").value, polozyc: t.querySelector("[data-prl]").checked,
    obrot: t.querySelector("[data-pro]").checked ? 90 : 0, wyspy: t.querySelector("[data-prw]").value === "" ? null : +t.querySelector("[data-prw]").value, ...(t.querySelector("[data-prs]").value.trim() ? {size_cm: t.querySelector("[data-prs]").value.trim()} : {})}));
  try { await api("/api/przygotowanie/uruchom", {manifest: $("prManifestSciezka").textContent, elementy: el}); odswiezStan(); } catch (e) { $("prBlad").textContent = e.message; }
};
$("prPodglad").onclick = () => api("/api/podglad/paczka", {elementy: prZaz().map(t => prPoz.find(x => x.id === t.dataset.prid)).map(x => ({plik: x.mesh, etykieta: x.id + "\nmanifest " + x.size_cm, size_cm: (x.size_cm.match(/\d+(?:[.,]\d+)?/g) || []).slice(0, 3).map(v => +v.replace(",", "."))}))}).catch(e => $("prBlad").textContent = e.message);
$("prBlender").onclick = () => api("/api/podglad/paczka", {elementy: prZaz().map(t => prPoz.find(x => x.id === t.dataset.prid)).filter(x => x.glb).map(x => ({plik: x.glb, etykieta: x.id, pokaz_wymiary: true}))}).catch(e => $("prBlad").textContent = e.message);

// ---------- animacja: paczki z ruchem ----------
async function anPaczka() {
  try { const r = await api("/api/animacja/paczka", {od: +$("anOd").value || 0, ile: +$("anIle").value || 10, filtr: $("anFiltr").value.trim()});
    $("anPaczkaInfo").textContent = `${r.pokazane.join(", ")} (z ${r.wszystkich})`; } catch (e) { $("anPaczkaInfo").textContent = e.message; }
}
$("anPaczka").onclick = anPaczka;
$("anNastepna").onclick = () => { $("anOd").value = (+$("anOd").value || 0) + (+$("anIle").value || 10); anPaczka(); };

// ---------- tekstury postaci (proces 3.11.2026) ----------
const pcZaz = () => [...document.querySelectorAll("[data-pc]:checked")].map(c => c.dataset.pc);
async function pcAkcja(url, cialo) { $("pcBlad").textContent = ""; try { const r = await api(url, cialo); odswiezStan(); pcOdswiez(); return r; } catch (e) { $("pcBlad").textContent = e.message; } }
async function pcOdswiez() {
  if (!output) return;
  const p = (await api("/api/postacie/lista")).postacie, wyb = $("pcId").value, zaz = new Set(pcZaz());
  $("pcLista").innerHTML = p.length ? p.map(x => `<tr><td><input type="checkbox" data-pc="${esc(x.id)}" data-pcglb="${esc(x.tekstura || "")}" ${zaz.has(x.id) ? "checked" : ""}></td><td><b>${esc(x.id)}</b></td><td class="small">${esc(x.stan)}</td>
      <td class="small">${esc(x.profile.map(v => v.replace("profil_", "")).join(", "))}</td><td class="small">${esc(x.nowe_profile.map(v => v.replace("profil_", "")).join(", "))}</td><td class="small">${esc(x.kolory || "–")}</td><td class="small dim">${esc(x.tekstura_czas || "–")}</td></tr>`).join("")
    : `<tr><td colspan="7" class="pusto">Brak postaci w zaakceptowane/ i zatwierdzone/ folderu output: <code>${esc(output)}</code>. Wybierz w górnym pasku folder output projektu z postaciami.</td></tr>`;
  $("pcId").innerHTML = p.map(x => `<option ${x.id === wyb ? "selected" : ""}>${esc(x.id)}</option>`).join("");
  pcPodglad();
}
async function pcPodglad() {
  const id = $("pcId").value; if (!id) { $("pcProfPodglad").innerHTML = ""; return; }
  const r = await api(`/api/postacie/profile_podglad?id=${encodeURIComponent(id)}`);
  const ob = (p, opis) => p ? `<div style="text-align:center"><img class="obraz-klik" tabindex="0" role="button" data-opis="${esc(id + " – " + opis)}" src="${plik(p, Date.now())}" style="height:220px;max-width:100%;object-fit:contain;background:#fff;border-radius:6px"><div class="small dim">${esc(opis)}</div></div>`
                                : `<div style="text-align:center;height:220px;display:flex;align-items:center;justify-content:center" class="small dim">${esc(opis)}: brak</div>`;
  const wer = v => { const w = (r.weryfikacja || {})[v]; if (!w) return "";
    if (w.iou == null) return ` · <b style="color:var(--warn)">weryfikacja: ${esc(w.blad || "brak wyniku")}</b>`;
    return ` · <b style="color:${w.ok ? "var(--ok)" : "var(--warn)"}" title="dopasowanie do wzorca bryły po upscale (próg 98 %); poniżej progu druga próba seedem 7, zostaje lepsza">weryfikacja ${(w.iou * 100).toFixed(1)}% (seed ${w.seed})${w.ok ? "" : " – poniżej 98%"}</b>`; };
  const kier = v => { const k = (r.kierunek || {})[v]; if (!k) return "kontrola kierunku: –";
    return k.odrzucona ? `<b style="color:var(--warn)">odrzucony (pokrycie ${Math.round(k.iou * 100)}%)</b>` : `pokrycie ${Math.round((k.iou || 0) * 100)}% · ${k.operacja === "lustro" ? "odbity lustrzanie" : "bez zmian"}${k.watpliwe ? " · <b style='color:var(--warn)'>wątpliwy kierunek</b>" : ""}`; };
  $("pcProfPodglad").innerHTML = `<div class="small" style="margin:8px 0 4px"><b>${esc(id)}</b> – kliknij obraz, żeby powiększyć</div>
    <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;max-width:420px">${ob(r.przod, "przód")}${ob(r.tyl, "tył")}</div>` +
    ["profil_lewy", "profil_prawy"].map(v => { const w = r.widoki[v]; return `<div class="small" style="margin:8px 0 4px;display:flex;gap:8px;align-items:center"><b>${v === "profil_lewy" ? "Lewy" : "Prawy"} profil</b> – ${kier(v)}${wer(v)}${w.seed != null ? ` · <span class="dim">seed ${w.seed}</span>` : ""}
        <button class="btn" data-pcpowtorz="${v}" data-id="${esc(id)}" title="nowy profil z Qwena tylko dla tej strony tej postaci, z nowym losowym seedem; drugi profil bez zmian">🔁 Powtórz</button></div>
      <div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px">${ob(w.render, "render bryły")}${ob(w.qwen, "Qwen (surowy)")}${ob(w.wynik, "nowy z Qwena – do przyjęcia")}${ob(w.przyjety, "obecnie przyjęty")}</div>`; }).join("") +
    `<div class="small" style="margin:10px 0 4px"><b>Dopasowanie kolorów</b> – ${!r.kolor.podglad ? "nie liczone (przycisk „🎨 Dopasuj kolory”)" :
      r.kolor.przyjety === true ? `<b style="color:var(--ok)">przyjęte – tekstura użyje dopasowanych kolorów</b>` : r.kolor.przyjety === false ? "odrzucone – tekstura bez dopasowania" : `<b style="color:var(--warn)">do oceny</b>`}
      ${r.kolor.podglad ? `<button class="btn" data-pckolor="1" data-id="${esc(id)}">✔ Przyjmij kolory</button> <button class="btn" data-pckolor="0" data-id="${esc(id)}">✕ Bez dopasowania</button> <span class="dim">policzono ${esc(r.kolor.policzono || "")}</span>` : ""}</div>` +
    (r.kolor.podglad ? `<img class="obraz-klik" tabindex="0" role="button" data-opis="${esc(id + " – dopasowanie kolorów")}" src="${plik(r.kolor.podglad, Date.now())}" style="max-width:100%;max-height:420px;border-radius:6px">` : "") +
    (r.kolor_stary ? `<div class="small" style="margin:10px 0 4px"><b>Poprzedni przebieg – stara metoda (upscale + kolor_material)</b>, ${esc(r.kolor_stary.czas)} – tylko do obejrzenia: ${
      Object.entries(r.kolor_stary.wynik).map(([v, w]) => `${esc(v)}: ${esc(w.blad || w.bez_zmian || ("jasność ×" + w.jasnosc_x + ", barwa " + w.barwa_a + "/" + w.barwa_b))}`).join(" · ")}</div>
      <img class="obraz-klik" tabindex="0" role="button" data-opis="${esc(id + " – stara metoda kolor_material")}" src="${plik(r.kolor_stary.podglad, Date.now())}" style="max-width:100%;max-height:420px;border-radius:6px">` : "");
}
$("pcId").onchange = pcPodglad;
$("pcWsz").onchange = e => document.querySelectorAll("[data-pc]").forEach(c => c.checked = e.target.checked);
$("pcProfile").onclick = () => !$("pcLewy").checked && !$("pcPrawy").checked ? ($("pcBlad").textContent = "zaznacz co najmniej jeden profil do wygenerowania (lewy / prawy)") : pcAkcja("/api/postacie/profile", {ids: pcZaz(), seed: +$("pcSeed").value || 42, od_nowa: !$("pcDokoncz").checked, widoki: [$("pcLewy").checked && "profil_lewy", $("pcPrawy").checked && "profil_prawy"].filter(Boolean)});
$("pcTekstura").onclick = () => pcAkcja("/api/postacie/tekstura", {ids: pcZaz(), dociagniecie: $("pcDociag").value});
$("pcKolor").onclick = () => pcAkcja("/api/postacie/kolor", {ids: pcZaz(), metoda: $("pcMetoda").value, od: $("pcOd").value === "" ? null : +$("pcOd").value, do: $("pcDo").value === "" ? null : +$("pcDo").value});
$("pcProfPodglad").addEventListener("click", async e => {
  const p = e.target.closest("[data-pcpowtorz]");
  if (p) { const seed = Math.floor(Math.random() * 2147483647); $("pcBlad").textContent = "";
    try { await api("/api/postacie/profile", {ids: [p.dataset.id], widoki: [p.dataset.pcpowtorz], seed, od_nowa: true}); odswiezStan(); p.textContent = `⏳ w kolejce (seed ${seed})`; p.disabled = true; }
    catch (er) { $("pcBlad").textContent = er.message; } return; }
  const b = e.target.closest("[data-pckolor]"); if (!b) return;
  try { await api("/api/postacie/przyjmij_kolor", {id: b.dataset.id, tak: b.dataset.pckolor === "1"}); pcPodglad(); } catch (er) { $("pcBlad").textContent = er.message; }
});
$("pcTwarz").onclick = () => pcAkcja("/api/postacie/twarz", {ids: pcZaz()});
$("pcZatwierdz").onclick = () => pcAkcja("/api/postacie/zatwierdz", {ids: pcZaz()});
$("pcBlender").onclick = () => pcAkcja("/api/podglad/paczka", {elementy: [...document.querySelectorAll("[data-pc]:checked")].filter(c => c.dataset.pcglb).map(c => ({plik: c.dataset.pcglb, etykieta: c.dataset.pc}))});
$("pcPrzyjmij").onclick = () => pcAkcja("/api/postacie/przyjmij_profile", {id: $("pcId").value, lewy: $("pcWybL").value, prawy: $("pcWybP").value});
$("pcKorekta").onclick = async () => {
  const od = $("pcOd").value === "" ? null : +$("pcOd").value, d = $("pcDo").value === "" ? null : +$("pcDo").value;
  const r = await pcAkcja("/api/postacie/korekta", {id: $("pcId").value, od: od, do: d, metoda: $("pcMetoda").value});
  if (r && r.porownanie) $("pcPor").innerHTML = `<img src="${plik(r.porownanie)}?t=${Date.now()}" style="max-width:100%;margin-top:8px">`;
};
$("pcPrzyjmijK").onclick = () => pcAkcja("/api/postacie/przyjmij_korekte", {id: $("pcId").value, strony: [$("pcKL").checked && "lewy", $("pcKP").checked && "prawy"].filter(Boolean), lustro: $("pcLustro").value || null});

// ---------- ⚙ Ścieżki ----------
let scDane = [];
function scRysuj() {
  let gr = "";
  $("scLista").innerHTML = `<table>${scDane.map(x => {
    const g = x.grupa !== gr ? `<tr><td colspan="4" class="gr">${esc(gr = x.grupa)}</td></tr>` : "";
    return g + `<tr><td style="width:24px;font-size:15px" title="${x.istnieje ? "istnieje" : "nie ma takiego " + (x.rodzaj === "folder" ? "folderu" : "pliku")}">${x.istnieje ? "✔" : (x.pelna ? "✖" : "–")}</td>
      <td style="width:34%"><b>${esc(x.klucz)}</b><br><span class="small dim">${esc(x.opis)}</span></td>
      <td><input type="text" data-sc="${esc(x.klucz)}" value="${esc(x.wartosc)}" placeholder="${esc(x.domyslna || "(brak – ustaw)")}">
        <div class="small dim" style="margin-top:2px">${x.pelna && x.pelna !== x.wartosc ? "= " + esc(x.pelna) : ""}${x.zmieniona ? ` · domyślnie: ${esc(x.domyslna || "brak")}` : ""}</div></td>
      <td style="width:150px;white-space:nowrap"><button class="btn" data-scw="${esc(x.klucz)}" style="padding:2px 8px;font-size:11px">📂 wybierz</button>
        <button class="btn" data-scd="${esc(x.klucz)}" style="padding:2px 8px;font-size:11px" title="przywróć domyślną">↺</button></td></tr>`;
  }).join("")}</table>`;
  document.querySelectorAll("[data-scw]").forEach(b => b.onclick = async () => {
    const r = await api("/api/sciezki/wybierz", {klucz: b.dataset.scw});
    if (r.sciezka) document.querySelector(`[data-sc="${b.dataset.scw}"]`).value = r.sciezka;
  });
  document.querySelectorAll("[data-scd]").forEach(b => b.onclick = () => {
    const x = scDane.find(y => y.klucz === b.dataset.scd); document.querySelector(`[data-sc="${b.dataset.scd}"]`).value = x.domyslna;
  });
}
$("scOtworz").onclick = async () => {
  $("scBlad").textContent = ""; $("scInfo").textContent = "";
  const r = await api("/api/sciezki"); scDane = r.sciezki; $("scPlik").textContent = r.plik; scRysuj(); $("scDialog").showModal();
};
$("scZamknij").onclick = () => $("scDialog").close();
$("scZapisz").onclick = async () => {
  $("scBlad").textContent = "";
  const zmiany = {};
  document.querySelectorAll("[data-sc]").forEach(i => { const x = scDane.find(y => y.klucz === i.dataset.sc); if (i.value.trim() !== x.wartosc) zmiany[x.klucz] = i.value.trim() === "" ? null : i.value.trim(); });
  try { const r = await api("/api/sciezki", {zmiany}); scDane = r.sciezki; scRysuj();
    const brak = scDane.filter(x => x.pelna && !x.istnieje).length;
    $("scInfo").textContent = `zapisano (${Object.keys(zmiany).length} zmian)` + (brak ? ` · ${brak} ścieżek nie istnieje (✖)` : " · wszystkie istnieją");
  } catch (e) { $("scBlad").textContent = e.message; }
};

// ---------- karta 8: Tło 2D ----------
let tlFolder = pamiec.get("tl_folder", "");
function tlRysuj(w) {
  if (!w || w.anulowano) return;
  tlFolder = w.folder; pamiec.set("tl_folder", tlFolder);
  $("tlFolder").textContent = w.folder || "— nie wybrano —";
  $("tlIle").textContent = w.pozycje ? `${w.pozycje.length} grafik · bez tła: ${w.gotowe}` : "";
  $("tlLista").innerHTML = (w.pozycje || []).length ? w.pozycje.map(x => `<div class="th"><div style="display:flex">
      <div class="img" style="flex:1;height:150px"><img src="${plik(x.zrodlo)}" loading="lazy"></div>
      <div class="img szach" style="flex:1;height:150px">${x.wynik ? `<img src="${plik(x.wynik, Date.now())}" loading="lazy">` : `<span class="small dim">–</span>`}</div></div>
      <div class="nm" title="${esc(x.zrodlo)}">${esc(x.nazwa)}</div></div>`).join("") : `<div class="pusto">${esc(w.blad || "Brak grafik w folderze.")}</div>`;
}
async function tlOdswiez() {
  if (!tlFolder) return;
  try { tlRysuj(await api(`/api/tlo/wyniki?folder=${encodeURIComponent(tlFolder)}`)); $("tlBlad").textContent = ""; }
  catch (e) { $("tlBlad").textContent = e.message; }
}
$("tlWybierz").onclick = async () => { $("tlBlad").textContent = ""; try { tlRysuj(await api("/api/tlo/wybierz", {})); } catch (e) { $("tlBlad").textContent = e.message; } };
$("tlOdswiez").onclick = tlOdswiez;
$("tlPokaz").onclick = async () => { if (!tlFolder) return; try { await api("/api/tlo/pokaz", {folder: tlFolder}); } catch (e) { $("tlBlad").textContent = e.message; } };
$("tlUruchom").onclick = async () => {
  $("tlBlad").textContent = "";
  if (!tlFolder) { $("tlBlad").textContent = "najpierw wybierz folder"; return; }
  try { await api("/api/tlo/uruchom", {folder: tlFolder, nadpisz: $("tlNadpisz").checked}); odswiezStan(); } catch (e) { $("tlBlad").textContent = e.message; }
};

// ---------- start ----------
(async () => {
  const u = await api("/api/qwen/ustawienia");
  $("genRozd").innerHTML = u.rozdzielczosci.map(r => `<option>${r}</option>`).join("");
  $("edRozd").innerHTML = ["jak oryginał", ...u.rozdzielczosci].map(r => `<option>${r}</option>`).join("");
  $("edPrompt").value = pamiec.get("q_edPrompt", u.prompt_edit);
  $("edPromptTyl").value = pamiec.get("q_edPromptTyl", u.prompt_tyl);
  $("edPrompt").onchange = e => pamiec.set("q_edPrompt", e.target.value);
  $("edPromptTyl").onchange = e => pamiec.set("q_edPromptTyl", e.target.value);
  rysujDysk();
  const m = await api("/api/model3d/ustawienia");
  PRESETY = m.presety || {};
  $("m3Typ").innerHTML = m.typy.map(x => `<option ${x === "1536_cascade" ? "selected" : ""} value="${x}">${x}${x === "1536_cascade" ? " – domyślny (najwięcej detali)" : x === "512" ? " – szybki, mniej detali" : ""}</option>`).join("");
  $("m3Tris").innerHTML = [`<option value="auto" selected>auto – wg kategorii (postać 125 000)</option>`, ...[50000, 75000, 100000, 125000, 150000, 200000, 500000].map(x => `<option value="${x}">${x.toLocaleString("pl")}</option>`)].join("");
  $("m3Tex").innerHTML = [`<option value="auto" selected>auto – wg kategorii (2048 bez kategorii)</option>`, ...m.tekstury.map(x => `<option value="${x}">${x}</option>`)].join("");
  m3RysujDysk();
  const cu = await api("/api/clean/ustawienia");
  $("clTris").innerHTML = [`<option value="auto" selected>auto – bez decymacji (siatkę docelową robi karta 2)</option>`, ...cu.decymacja.map(x => `<option value="${x}">${x === 0 ? "bez – pełna siatka (Nanite / wysoka jakość)" : "do " + x.toLocaleString("pl") + " trójkątów"}</option>`)].join("");
  $("clTex").innerHTML = [`<option value="auto" selected>auto – wg kategorii (2048 bez kategorii)</option>`, ...cu.tekstury.map(x => `<option value="${x}">${x}${x === 4096 ? " – bez zmniejszania" : ""}</option>`)].join("");
  clRysujDysk(); skRysujDysk(); anRysujSek();
  await odswiezStan(); await odswiezWyniki(); pcOdswiez();
  if (output) api("/api/przygotowanie/manifest").then(r => prWczytaj(r.manifest));
  if (output) grSzablon();
  if (output) api("/api/grafiki/manifesty").then(r => { if (r.postaci) grWczytaj(r.postaci); if (r.uzupelnien) $("grManUzupS").textContent = r.uzupelnien; });
  setInterval(odswiezStan, 2000);
})();
