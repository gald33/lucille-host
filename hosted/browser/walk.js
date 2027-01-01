// What the browser driver runs in a page, in an isolated world: the page's own script can neither
// see nor change it. It hands out a number for each thing that can be used, and says what using it
// would do. hosted/browser/lucille-browser calls it; decisions/0007 says why.
(() => {
  const S = { refs: [], typed: new Map(), asks: new WeakSet() };
  const clean = (s) => (s || "").replace(/\s+/g, " ").trim();
  const cut = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);
  const win = (e) => e.ownerDocument.defaultView || window;

  function visible(e) {
    const st = win(e).getComputedStyle(e);
    if (st.display === "none") return false;
    if (st.visibility !== "visible" || Number(st.opacity) === 0) return null; // children may be seen
    return true;
  }

  function label(e) {
    const by = e.getAttribute("aria-labelledby");
    const named = by && by.split(/\s+/).map((i) => e.getRootNode().getElementById?.(i)?.textContent);
    return clean(
      (named && named.join(" ")) || e.getAttribute("aria-label") ||
      (e.labels && e.labels[0] && e.labels[0].innerText) ||
      (/^(INPUT|TEXTAREA|SELECT)$/.test(e.tagName)
        ? e.getAttribute("placeholder") || (/^(submit|button|reset)$/.test(e.type) ? e.value : "") ||
          e.getAttribute("name")
        : e.innerText || e.textContent) ||
      e.getAttribute("title") || e.querySelector?.("img[alt]")?.alt || e.getAttribute("alt")
    );
  }

  const TEXTY = /^(text|search|email|tel|url|number|date|datetime-local|month|time|week|password)$/;
  function kind(e) {
    const role = (e.getAttribute("role") || "").toLowerCase();
    if (e.tagName === "A" && e.href) return "link";
    if (e.tagName === "BUTTON" || e.tagName === "SUMMARY") return "button";
    if (e.tagName === "SELECT") return "choice";
    if (e.tagName === "TEXTAREA" || e.isContentEditable) return "field";
    if (e.tagName === "INPUT") {
      if (e.type === "hidden") return null;
      if (TEXTY.test(e.type)) return "field";
      if (e.type === "checkbox" || e.type === "radio") return e.type;
      if (e.type === "file") return "file";
      return "button";
    }
    if (/^(button|tab|menuitem|option|switch|checkbox|radio|link|combobox|textbox)$/.test(role))
      return role === "textbox" ? "field" : /^(checkbox|radio|link)$/.test(role) ? role : "button";
    if (e.hasAttribute("onclick")) return "button";
    return null;
  }

  // A field whose content only the user may type: a password, a one-time code, a card.
  function secret(e) {
    if (e.type === "password") return true;
    const auto = (e.getAttribute("autocomplete") || "").toLowerCase();
    if (/(^|\s)(cc-|current-password|new-password|one-time-code)/.test(auto)) return true;
    const words = [e.name, e.id, label(e)].join(" ").toLowerCase();
    return /passw|passcode|\bpin\b|card.?(num|no)|\bcvv\b|\bcvc\b|\botp\b|security code|סיסמ|מספר כרטיס|קוד אימות/.test(words);
  }

  function describe(e, k) {
    const name = cut(label(e), 100);
    let extra = "";
    if (k === "field") {
      if (secret(e)) extra = " (secret: only the user types here)";
      else {
        const v = clean(e.isContentEditable ? e.innerText : e.value);
        if (v) extra = ` = ${JSON.stringify(cut(v, 80))}`;
      }
    } else if (k === "choice") {
      const options = [...e.options].slice(0, 30).map((o) => cut(clean(o.text), 40));
      extra = ` = ${JSON.stringify(clean(e.selectedOptions[0]?.text || ""))} of ${options.join(" | ")}`;
    } else if (k === "checkbox" || k === "radio") {
      extra = e.checked || e.getAttribute("aria-checked") === "true" ? " (on)" : " (off)";
    }
    if (e.disabled || e.getAttribute("aria-disabled") === "true") extra += " (disabled)";
    return { name, extra };
  }

  const BLOCK = /^(block|flex|grid|table|list-item|table-row|flow-root)$/;
  const SKIP = /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE|HEAD|SVG|CANVAS|OBJECT|EMBED)$/i;

  const MAIN = "\u0001"; // no page's text holds it: read() takes control characters out

  // The page as text, each usable thing written as [number:kind "name"] where it stands, and where
  // in it the page's main part starts (0 when the page does not say).
  function read() {
    S.refs = [];
    const out = [];
    let main = false;
    const emit = (e, k) => {
      const d = describe(e, k);
      if (k === "link" && !d.name) return;
      S.refs.push(e);
      out.push(` [${S.refs.length}:${k} ${JSON.stringify(d.name)}${d.extra}] `);
    };
    const walk = (n, shown) => {
      if (n.nodeType === 3) {
        if (shown) out.push(n.data.replace(/[\u0000-\u0008\u000e-\u001f]/g, "").replace(/\s+/g, " "));
        return;
      }
      if (n.nodeType === 11 || n.nodeType === 9) {
        for (const c of n.childNodes) walk(c, shown);
        return;
      }
      if (n.nodeType !== 1 || SKIP.test(n.tagName)) return;
      const v = visible(n);
      if (v === false) return;
      const k = v ? kind(n) : null;
      if (k) return emit(n, k);
      if (n.tagName === "BR") return void out.push("\n");
      if (n.tagName === "IMG") return void (v && clean(n.alt) && out.push(` (image: ${cut(clean(n.alt), 120)}) `));
      if (n.tagName === "IFRAME") {
        let inner = null;
        try { inner = n.contentDocument; } catch { /* another site's */ }
        if (inner && inner.documentElement) walk(inner.documentElement, true);
        else if (v) out.push("\n(a frame from another site, not read)\n");
        return;
      }
      if (!main && v && (n.tagName === "MAIN" || n.getAttribute("role") === "main")) {
        main = true;
        out.push("\n" + MAIN);
      }
      const block = BLOCK.test(win(n).getComputedStyle(n).display);
      const head = /^H[1-6]$/.test(n.tagName) ? "#".repeat(Number(n.tagName[1])) + " " : "";
      if (block) out.push("\n" + head);
      for (const c of n.shadowRoot ? n.shadowRoot.childNodes : n.childNodes) {
        if (c.nodeType === 1 && c.tagName === "SLOT") {
          for (const a of c.assignedNodes({ flatten: true })) walk(a, v === true);
        } else walk(c, v === true);
      }
      if (n.tagName === "TD" || n.tagName === "TH") out.push(" | ");
      if (block) out.push("\n");
    };
    if (document.body) walk(document.body, true);
    const tidy = (s) =>
      s.replace(/[ \t]+/g, " ").replace(/ ?\n ?/g, "\n").replace(/\n{3,}/g, "\n\n").trim();
    const [before, after] = out.join("").split(MAIN).map(tidy);
    if (after === undefined) return [before, 0];
    return [before ? before + "\n\n" + after : after, before ? before.length + 2 : 0];
  }

  const WORDS = {
    pay: /\b(pay|buy|purchase|checkout|check out|place (the |your )?order|order now|subscribe|donate|book now|reserve|upgrade|start (my |your )?(free )?trial)\b|לתשלום|שלם|תשלום|לרכוש|רכישה|קנה|קנייה|הזמן|בצע הזמנה|תרום|מנוי/i,
    delete: /\b(delete|remove|erase|deactivate|close (my |your )?account|unsubscribe|cancel (my |your |the )?(order|booking|subscription|plan|account))\b|מחק|מחיקה|הסר|בטל (הזמנה|מנוי|חשבון)/i,
    account: /\b(sign ?up|register|create (an |my |your )?account|join (now|free)|get started|sign ?in|log ?in|continue with|connect with|authori[sz]e|allow access|i agree)\b|הרשמה|הירשם|הרשם|צור חשבון|התחבר|כניסה|המשך עם|אשר גישה/i,
    send: /\b(send|submit|post|publish|share|reply|comment|tweet|message|contact|apply|request|confirm|invite|vote|upload|save)\b|שלח|שליחה|פרסם|שתף|הגב|אישור|אשר|שמור|העלה|הזמנה/i,
  };
  const searchy = (e) =>
    e.type === "search" || (e.getAttribute("role") || "") === "searchbox" ||
    !!e.closest?.('[role=search], form[action*="search" i]') ||
    /^(q|query|search|s|keyword|keywords)$/i.test(e.name || "") ||
    /search|חיפוש|חפש/i.test(label(e));

  // What the act would do that the user has to approve first, or null. Words alone would miss
  // every language they are not in, so what was typed and what kind of form it is count too.
  function consequence(e, action) {
    if (action === "scroll" || action === "type" || action === "select") return null;
    const k = kind(e);
    if (S.asks.has(e)) return "confirm"; // it asked "are you sure?" last time, and was told no
    const words = clean([label(e), e.value && k === "button" ? e.value : ""].join(" "));
    // A link that stays on this page (href="#") is a button drawn as a link.
    const here = location.href.split("#")[0];
    const plainLink =
      e.tagName === "A" && /^https?:/.test(e.href) &&
      !(e.href.includes("#") && e.href.split("#")[0] === here);
    if (action === "click") {
      if (k === "field" || k === "choice") return null;
      for (const [what, re] of Object.entries(WORDS)) {
        // A link that leads to a sign-up or a contact page only opens it.
        if (plainLink && what !== "delete" && what !== "pay") continue;
        if (re.test(words)) return what;
      }
      if (plainLink) return null;
    }
    const form = e.form || e.closest?.("form");
    if (form) {
      const fields = [...form.elements];
      const submits = action === "enter" || (/^(submit|image)$/.test(e.type) && e.tagName !== "A");
      if (submits && fields.some(secret)) return "account";
      if (submits && (form.getAttribute("method") || "get").toLowerCase() !== "get") return "send";
      if (submits && fields.some((f) => f.tagName === "TEXTAREA" || /^(email|tel|file)$/.test(f.type))) return "send";
    }
    // Something was typed here that is not a search: whatever this is, it may send it.
    if (k !== "checkbox" && k !== "radio")
      for (const t of S.typed.keys()) if (t.isConnected && !searchy(t)) return "send";
    return null;
  }

  // What the user is shown, and what must still be true when the approved act runs.
  function facts(ref, action) {
    const e = S.refs[ref - 1];
    const form = e.form || e.closest?.("form");
    const fields = new Set([...(form ? form.elements : []), ...[...S.typed.keys()].filter((t) => t.isConnected)]);
    const filled = [];
    for (const f of fields) {
      if (kind(f) === null || /^(submit|button|image|reset)$/.test(f.type || "") || f.tagName === "BUTTON") continue;
      if (secret(f)) { if (f.value) filled.push([cut(label(f), 60), "(hidden)"]); continue; }
      if (/^(checkbox|radio)$/.test(f.type)) { if (f.checked) filled.push([cut(label(f), 60), "on"]); continue; }
      const v = clean(f.tagName === "SELECT" ? f.selectedOptions[0]?.text : f.isContentEditable ? f.innerText : f.value);
      if (v) filled.push([cut(label(f), 60), v]);
    }
    return {
      action, url: location.href, host: location.host, kind: kind(e), name: cut(label(e), 200),
      target: form ? new URL(form.getAttribute("action") || location.href, location.href).host : null,
      fields: filled,
    };
  }

  function look(ref, action) {
    const e = S.refs[ref - 1];
    if (!e || !e.isConnected) return { error: "no_such_element" };
    const k = kind(e);
    if (e.disabled || e.getAttribute("aria-disabled") === "true") return { error: "disabled" };
    if (k === "file") return { error: "files_not_supported" };
    if (action === "type" && k !== "field") return { error: "not_a_field" };
    if (action === "select" && k !== "choice") return { error: "not_a_choice" };
    if (action === "type" && secret(e)) return { error: "secret_field" };
    if (action === "click" && k === "link" && e.tagName === "A" && !/^(https?:|javascript:)/.test(e.href))
      return { error: "link_not_web" };
    return { consequence: consequence(e, action), facts: facts(ref, action) };
  }

  // Where to click: the middle of the element, once it is in view, in the top page's coordinates.
  function point(ref) {
    const e = S.refs[ref - 1];
    e.scrollIntoView({ block: "center", inline: "center", behavior: "instant" });
    const r = [...e.getClientRects()].find((q) => q.width > 0 && q.height > 0);
    if (!r) return null;
    let x = r.left + r.width / 2, y = r.top + r.height / 2;
    const hit = e.getRootNode().elementFromPoint(x, y);
    const covered = !!hit && !(hit === e || e.contains(hit) || hit.contains(e) ||
      (e.labels && [...e.labels].some((l) => l.contains(hit))));
    for (let w = win(e); w !== window && w.frameElement; w = w.parent) {
      const f = w.frameElement.getBoundingClientRect();
      x += f.left + w.frameElement.clientLeft; y += f.top + w.frameElement.clientTop;
    }
    return { x, y, covered, by: covered ? cut(clean(hit.innerText || hit.tagName), 80) : "" };
  }

  function focusForTyping(ref) {
    const e = S.refs[ref - 1];
    e.scrollIntoView({ block: "center", behavior: "instant" });
    e.focus();
    if (e.select) e.select();
    else win(e).getSelection().selectAllChildren(e);
    S.typed.set(e, true);
    return e.getRootNode().activeElement === e;
  }

  function choose(ref, text) {
    const e = S.refs[ref - 1];
    const want = clean(text).toLowerCase();
    const o = [...e.options].find((q) => clean(q.text).toLowerCase() === want || q.value === text);
    if (!o) return false;
    e.value = o.value; // a choice from the page's own list says nothing of the user's: not "typed"
    e.dispatchEvent(new Event("input", { bubbles: true }));
    e.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  }

  globalThis.__lucille = { read, look, point, focusForTyping, choose, S,
    focus: (ref) => { S.refs[ref - 1].focus(); return true; } };
})();
