// Przełącznik języka PL / EN (27.11.2026). Kod kart pisze po polsku; w trybie EN ten skrypt tłumaczy stronę słownikiem
// /static/i18n/en.json {"polski tekst": "English"}: całe teksty węzłów i atrybuty (title, placeholder, aria-label) – dokładnie,
// fragmenty z kodu kart i logów (wokół zmiennych) – jako frazy wewnątrz tekstu. Nowa treść (listy, wyniki, log) tłumaczona na bieżąco
// (MutationObserver). Pól wpisywanych przez użytkownika (input, textarea) i <code> nie rusza. Zmiana języka przeładowuje stronę.
(() => {
  const KLUCZ = "jezyk";
  let jezyk = "pl";
  try { jezyk = localStorage.getItem(KLUCZ) || "pl"; } catch { /* prywatne okno */ }
  const zAdresu = new URLSearchParams(location.search).get("lang");          // ?lang=en / ?lang=pl – też zapamiętuje
  if (zAdresu === "en" || zAdresu === "pl") { jezyk = zAdresu; try { localStorage.setItem(KLUCZ, jezyk); } catch { /* */ } }
  document.documentElement.lang = jezyk;

  const przelacznik = () => {
    const h = document.querySelector("header"); if (!h || document.getElementById("jezykPrzelacz")) return;
    const b = document.createElement("button"); b.id = "jezykPrzelacz"; b.className = "btn"; b.style.padding = "4px 10px";
    b.textContent = jezyk === "en" ? "PL" : "EN"; b.title = jezyk === "en" ? "Przełącz na polski" : "Switch to English";
    b.onclick = () => { try { localStorage.setItem(KLUCZ, jezyk === "en" ? "pl" : "en"); } catch { /* */ } location.reload(); };
    h.appendChild(b);
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", przelacznik); else przelacznik();
  if (jezyk !== "en") return;

  const LITERA = "A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż";
  let dokladne = new Map(), wzor = null, frazy = new Map();
  const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const POMIN = new Set(["SCRIPT", "STYLE", "CODE", "TEXTAREA", "INPUT"]);
  const gotowe = new WeakMap();       // węzeł -> tekst po tłumaczeniu (żeby obserwator nie tłumaczył drugi raz)

  function tlumacz(t) {
    const m = t.match(/^(\s*)([\s\S]*?)(\s*)$/); const rdzen = m[2].replace(/\s+/g, " ");
    if (!rdzen) return t;
    if (dokladne.has(rdzen)) return m[1] + dokladne.get(rdzen) + m[3];
    if (!wzor) return t;
    return t.replace(wzor, (c, przed, f) => przed + (frazy.get(f.replace(/\s+/g, " ")) ?? f));
  }
  function wezel(n) {
    if (n.nodeType === 3) {
      const p = n.parentNode; if (!p || POMIN.has(p.nodeName)) return;
      if (gotowe.get(n) === n.data) return;
      const w = tlumacz(n.data); if (w !== n.data) n.data = w; gotowe.set(n, n.data);
    } else if (n.nodeType === 1) {
      if (POMIN.has(n.nodeName) && n.nodeName !== "INPUT" && n.nodeName !== "TEXTAREA") return;
      for (const a of ["title", "placeholder", "aria-label"]) {
        const v = n.getAttribute && n.getAttribute(a); if (v) { const w = tlumacz(v); if (w !== v) n.setAttribute(a, w); }
      }
      if (n.nodeName === "INPUT" || n.nodeName === "TEXTAREA") return;
      for (const c of n.childNodes) wezel(c);
    }
  }
  fetch("/static/i18n/en.json").then(r => r.json()).then(d => {
    for (const [pl, en] of Object.entries(d)) {
      const k = pl.trim().replace(/\s+/g, " "), v = String(en).trim().replace(/\s+/g, " ");
      if (!k || k === v) continue;
      dokladne.set(k, v);
      // frazy wewnątrz dłuższego tekstu: tylko kilka słów albo jedno długie słowo – krótkie słówka („nie”, „do”, „bez”)
      // podmieniane w środku zdania dawały mieszankę pół po polsku, pół po angielsku
      if (new RegExp(`[${LITERA}]{2}`).test(k) && (k.includes(" ") ? k.length >= 6 : k.length >= 7)) frazy.set(k, v);
    }
    const klucze = [...frazy.keys()].sort((a, b) => b.length - a.length).map(esc);
    // fraza tylko jako całe słowa (nie wewnątrz innego słowa); polskie litery jako litery
    if (klucze.length) wzor = new RegExp(`(^|[^${LITERA}])(${klucze.join("|")})(?![${LITERA}])`, "g");
    wezel(document.body); document.title = tlumacz(document.title);
    new MutationObserver(zm => {
      for (const z of zm) {
        if (z.type === "characterData") wezel(z.target);
        else if (z.type === "attributes") wezel(z.target);
        else z.addedNodes.forEach(wezel);
      }
    }).observe(document.body, {childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["title", "placeholder", "aria-label"]});
  }).catch(e => console.warn("i18n: brak słownika en.json", e));
})();
