/* SuperAI Web App - website widgets (no libraries). Talks to api.php.
   <div data-app="form" data-c="contact"></div>   <div data-app="booking"></div>   <div data-app="shop"></div>
   <div data-app="list" data-c="post"></div>      <div data-app="jobs"></div>      <div data-app="track"></div>
   <div data-app="newsletter"></div> */
(function () {
  "use strict";
  var cfgEl = document.querySelector("[data-app-api]");
  var API = (cfgEl && cfgEl.getAttribute("data-app-api")) || "api.php";
  var META = null, metaWait = null;

  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function el(html) { var d = document.createElement("div"); d.innerHTML = html.trim(); return d.firstChild; }
  function para(t) { return esc(t).split(/\n{2,}/).map(function (p) { return "<p>" + p.replace(/\n/g, "<br>") + "</p>"; }).join(""); }
  function money(v) {
    var c = (META && META.currency) || "AED";
    try { return new Intl.NumberFormat(undefined, { style: "currency", currency: c, maximumFractionDigits: 2 }).format(+v || 0); }
    catch (e) { return (+v || 0).toFixed(2) + " " + c; }
  }
  function api(action, data, isGet) {
    var url = API + "?a=" + action, opt = { method: "POST", credentials: "same-origin", headers: { Accept: "application/json" } };
    if (isGet) {
      opt.method = "GET";
      Object.keys(data || {}).forEach(function (k) { url += "&" + encodeURIComponent(k) + "=" + encodeURIComponent(data[k]); });
    } else if (data instanceof FormData) { opt.body = data; }
    else { opt.body = JSON.stringify(data || {}); opt.headers["Content-Type"] = "application/json"; }
    return fetch(url, opt).then(function (r) {
      return r.json().catch(function () { return { ok: false, error: "The server did not answer correctly (is PHP enabled on the hosting?)" }; });
    }).then(function (j) { if (!j.ok) throw new Error(j.error || "Something went wrong"); return j; });
  }
  function meta() {
    if (META) return Promise.resolve(META);
    if (!metaWait) metaWait = api("meta", {}, true).then(function (m) { META = m; return m; });
    return metaWait;
  }
  function msg(box, text, bad) { box.innerHTML = '<div class="wa-msg' + (bad ? " bad" : "") + '">' + esc(text) + "</div>"; }
  function trackLink() {
    var t = document.querySelector('[data-app="track"]');
    var sec = t && t.closest("section");
    if (sec && sec.id) return "#" + sec.id;
    return document.querySelector('a[href="track.html"]') ? "track.html" : "";
  }
  function done(box, ref, text) {
    var tl = trackLink();
    box.innerHTML = '<div class="wa-done"><div class="wa-tick">&#10003;</div><h3>' + esc(text || "Thank you!") + "</h3>" +
      (ref && ref !== "OK" ? '<p>Your reference: <b class="wa-ref">' + esc(ref) + "</b></p>" +
        (tl ? '<p><a class="btn" href="' + esc(tl) + '">Track status</a></p>' : "<p>Keep it to check the status later.</p>") : "") + "</div>";
  }

  // ---------------------------------------------------------------- generic form from field list
  function fieldHtml(f, value) {
    var id = "wa_" + Math.random().toString(36).slice(2), req = f.req ? " required" : "", lab = esc(f.label || f.k) + (f.req ? " *" : "");
    var v = value == null ? "" : value, name = esc(f.k), h;
    switch (f.type) {
      case "textarea": h = '<textarea id="' + id + '" name="' + name + '" rows="4"' + req + ">" + esc(v) + "</textarea>"; break;
      case "select": h = '<select id="' + id + '" name="' + name + '"' + req + '><option value="">Choose...</option>' +
        (f.options || []).map(function (o) { return "<option" + (o == v ? " selected" : "") + ">" + esc(o) + "</option>"; }).join("") + "</select>"; break;
      case "file": case "image": h = '<input id="' + id + '" type="file" name="' + name + '"' + req + (f.type === "image" ? ' accept="image/*"' : ' accept=".pdf,.doc,.docx,.jpg,.jpeg,.png,.zip,.xlsx,.xls,.txt"') + ">"; break;
      case "bool": return '<label class="wa-check"><input type="checkbox" name="' + name + '" value="1"' + (v ? " checked" : "") + "> " + esc(f.label || f.k) + "</label>";
      case "hidden": return '<input type="hidden" name="' + name + '" value="' + esc(v) + '">';
      default: h = '<input id="' + id + '" name="' + name + '" type="' + ({ email: "email", tel: "tel", number: "number", date: "date" }[f.type] || "text") + '" value="' + esc(v) + '"' + req + ">";
    }
    return '<div class="wa-f"><label for="' + id + '">' + lab + "</label>" + h + "</div>";
  }
  function formHtml(fields, button, values) {
    values = values || {};
    return '<form class="wa-form" novalidate>' + fields.map(function (f) { return fieldHtml(f, values[f.k]); }).join("") +
      '<input class="wa-hp" name="website_url" tabindex="-1" autocomplete="off" aria-hidden="true">' +
      '<div class="wa-err" role="alert"></div><button class="btn p" type="submit">' + esc(button || "Send") + "</button></form>";
  }
  function bindForm(form, send) {
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var err = form.querySelector(".wa-err"), btn = form.querySelector("button[type=submit]");
      if (!form.checkValidity()) { err.textContent = "Please fill in the marked fields."; form.reportValidity && form.reportValidity(); return; }
      err.textContent = ""; btn.disabled = true; var old = btn.textContent; btn.textContent = "Sending...";
      send(new FormData(form)).catch(function (x) { err.textContent = x.message; }).then(function () { btn.disabled = false; btn.textContent = old; });
    });
  }

  function appForm(box) {
    var c = box.getAttribute("data-c") || "contact";
    meta().then(function (m) {
      var col = m.collections[c];
      if (!col) return msg(box, "This form is not set up.", 1);
      box.innerHTML = formHtml(col.fields, box.getAttribute("data-button") || "Send");
      bindForm(box.querySelector("form"), function (fd) {
        fd.append("c", c);
        return api("create", fd).then(function (r) { done(box, r.ref, r.message); });
      });
    }).catch(function (e) { msg(box, e.message, 1); });
  }

  // ---------------------------------------------------------------- booking
  function appBooking(box) {
    meta().then(function (m) {
      var b = m.booking, col = m.collections.booking, today = new Date(), max = new Date(Date.now() + (b.days_ahead || 30) * 864e5);
      function iso(d) { return d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2); }
      var services = b.services || [];
      box.innerHTML = '<div class="wa-book">' +
        (services.length > 1 ? '<div class="wa-f"><label>Service *</label><div class="wa-chips wa-svc">' + services.map(function (s, i) {
          return '<button type="button" class="wa-chip' + (i ? "" : " on") + '" data-s="' + esc(s.name) + '">' + esc(s.name) + (s.minutes ? " &middot; " + s.minutes + " min" : "") + (s.price ? " &middot; " + esc(s.price) : "") + "</button>";
        }).join("") + "</div></div>" : "") +
        '<div class="wa-f"><label>Date *</label><input type="date" class="wa-date" min="' + iso(today) + '" max="' + iso(max) + '"></div>' +
        '<div class="wa-f"><label>Time *</label><div class="wa-slots wa-chips"><span class="wa-muted">Choose a date first</span></div></div>' +
        '<div class="wa-details"></div></div>';
      var svc = services[0] ? services[0].name : "", date = "", time = "";
      var slotsBox = box.querySelector(".wa-slots"), det = box.querySelector(".wa-details");
      function loadSlots() {
        time = ""; det.innerHTML = "";
        if (!date) return;
        slotsBox.innerHTML = '<span class="wa-muted">Loading...</span>';
        api("slots", { date: date, service: svc }, true).then(function (r) {
          if (!r.slots.length) { slotsBox.innerHTML = '<span class="wa-muted">No free time on this day - please choose another date.</span>'; return; }
          slotsBox.innerHTML = r.slots.map(function (t) { return '<button type="button" class="wa-chip" data-t="' + t + '">' + t + "</button>"; }).join("");
        }).catch(function (e) { slotsBox.innerHTML = '<span class="wa-err">' + esc(e.message) + "</span>"; });
      }
      box.querySelectorAll(".wa-svc .wa-chip").forEach(function (b2) {
        b2.onclick = function () { box.querySelectorAll(".wa-svc .wa-chip").forEach(function (x) { x.classList.remove("on"); }); b2.classList.add("on"); svc = b2.getAttribute("data-s"); loadSlots(); };
      });
      box.querySelector(".wa-date").onchange = function () { date = this.value; loadSlots(); };
      slotsBox.onclick = function (e) {
        var t = e.target.closest("[data-t]"); if (!t) return;
        slotsBox.querySelectorAll(".wa-chip").forEach(function (x) { x.classList.remove("on"); }); t.classList.add("on");
        time = t.getAttribute("data-t");
        det.innerHTML = '<p class="wa-sum">' + esc(svc) + " &middot; " + esc(date) + " &middot; <b>" + esc(time) + "</b></p>" + formHtml(col.fields, "Confirm booking");
        bindForm(det.querySelector("form"), function (fd) {
          fd.append("date", date); fd.append("time", time); fd.append("service", svc);
          return api("book", fd).then(function (r) { done(box, r.ref, "Booked: " + r.service + ", " + r.date + " at " + r.time); })
            .catch(function (e) { if (/taken/.test(e.message)) loadSlots(); throw e; });
        });
        det.scrollIntoView({ behavior: "smooth", block: "nearest" });
      };
    }).catch(function (e) { msg(box, e.message, 1); });
  }

  // ---------------------------------------------------------------- shop + cart
  var CART_KEY = "wa_cart_" + location.host + location.pathname.replace(/[^\/]*$/, "");
  function cartGet() { try { return JSON.parse(localStorage.getItem(CART_KEY) || "[]"); } catch (e) { return []; } }
  function cartSet(c) { try { localStorage.setItem(CART_KEY, JSON.stringify(c)); } catch (e) { } renderCartBtn(); }
  var products = {};
  function renderCartBtn() {
    var n = cartGet().reduce(function (s, i) { return s + i.qty; }, 0), b = document.querySelector(".wa-cartbtn");
    if (!document.querySelector('[data-app="shop"]')) return;
    if (!b) { b = el('<button class="wa-cartbtn" aria-label="Cart">&#128722; <span></span></button>'); document.body.appendChild(b); b.onclick = openCart; }
    b.querySelector("span").textContent = n; b.style.display = n ? "" : "none";
  }
  function modal(html) {
    var m = el('<div class="wa-modal" role="dialog" aria-modal="true"><div class="wa-mbox"><button class="wa-x" aria-label="Close">&times;</button>' + html + "</div></div>");
    document.body.appendChild(m);
    m.onclick = function (e) { if (e.target === m || e.target.classList.contains("wa-x")) m.remove(); };
    document.addEventListener("keydown", function k(e) { if (e.key === "Escape") { m.remove(); document.removeEventListener("keydown", k); } });
    return m.querySelector(".wa-mbox");
  }
  function openCart() {
    meta().then(function (m) {
      var cart = cartGet().filter(function (i) { return products[i.id]; });
      var box = modal('<h3>Your cart</h3><div class="wa-cart"></div>');
      var c = box.querySelector(".wa-cart");
      function draw() {
        cart = cartGet().filter(function (i) { return products[i.id]; });
        if (!cart.length) { c.innerHTML = '<p class="wa-muted">Your cart is empty.</p>'; return; }
        var sub = 0;
        var rows = cart.map(function (i) {
          var p = products[i.id], s = (+p.price || 0) * i.qty; sub += s;
          return '<div class="wa-line"><span>' + esc(p.name) + '</span><span class="wa-qty"><button data-d="-1" data-i="' + i.id + '">&minus;</button>' + i.qty +
            '<button data-d="1" data-i="' + i.id + '">+</button></span><b>' + money(s) + "</b></div>";
        }).join("");
        var fee = +(m.shop.delivery_fee || 0);
        c.innerHTML = rows + (fee ? '<div class="wa-line"><span>Delivery</span><span></span><b>' + money(fee) + "</b></div>" : "") +
          '<div class="wa-line wa-total"><span>Total</span><span></span><b>' + money(sub + fee) + "</b></div>" +
          (m.shop.payment_note ? '<p class="wa-muted">' + esc(m.shop.payment_note) + "</p>" : "") +
          "<h4>Your details</h4>" + formHtml(m.collections.order.fields, "Place order");
        c.querySelectorAll("[data-d]").forEach(function (b2) {
          b2.onclick = function () {
            var id = +b2.getAttribute("data-i"), all = cartGet();
            all.forEach(function (x) { if (x.id === id) x.qty += +b2.getAttribute("data-d"); });
            cartSet(all.filter(function (x) { return x.qty > 0; })); draw();
          };
        });
        var f = c.querySelector("form");
        bindForm(f, function (fd) {
          var o = {}; fd.forEach(function (v, k) { o[k] = v; });
          o.items = cartGet().map(function (x) { return { id: x.id, qty: x.qty }; });
          return api("order", o).then(function (r) { cartSet([]); done(c, r.ref, "Order received - total " + money(r.total)); });
        });
      }
      draw();
    });
  }
  function appShop(box) {
    Promise.all([meta(), api("list", { c: "product", limit: 200 }, true)]).then(function (res) {
      var items = res[1].items;
      if (!items.length) return msg(box, "Products are coming soon.");
      items.forEach(function (p) { products[p.id] = p; });
      var cats = [];
      items.forEach(function (p) { if (p.category && cats.indexOf(p.category) < 0) cats.push(p.category); });
      box.innerHTML = (cats.length > 1 ? '<div class="wa-chips wa-cats"><button class="wa-chip on" data-cat="">All</button>' +
        cats.map(function (c) { return '<button class="wa-chip" data-cat="' + esc(c) + '">' + esc(c) + "</button>"; }).join("") + "</div>" : "") +
        '<div class="wa-grid">' + items.map(function (p) {
          var out = p.stock !== undefined && p.stock !== "" && +p.stock <= 0;
          return '<article class="wa-card" data-cat="' + esc(p.category || "") + '">' + (p.image ? '<img loading="lazy" src="' + esc(p.image) + '" alt="' + esc(p.name) + '">' : "") +
            '<div class="wa-cb"><h3>' + esc(p.name) + '</h3><p class="wa-muted">' + esc((p.description || "").slice(0, 140)) + '</p><div class="wa-row"><b class="wa-price">' + money(p.price) +
            '</b><button class="btn p" data-add="' + p.id + '"' + (out ? " disabled" : "") + ">" + (out ? "Sold out" : "Add to cart") + "</button></div></div></article>";
        }).join("") + "</div>";
      box.onclick = function (e) {
        var a = e.target.closest("[data-add]"), ct = e.target.closest("[data-cat]");
        if (a) {
          var id = +a.getAttribute("data-add"), c = cartGet(), f = c.filter(function (x) { return x.id === id; })[0];
          if (f) f.qty++; else c.push({ id: id, qty: 1 });
          cartSet(c); a.textContent = "Added ✓"; setTimeout(function () { a.textContent = "Add to cart"; }, 1200);
        } else if (ct && ct.classList.contains("wa-chip")) {
          var cat = ct.getAttribute("data-cat");
          box.querySelectorAll(".wa-cats .wa-chip").forEach(function (x) { x.classList.toggle("on", x === ct); });
          box.querySelectorAll(".wa-card").forEach(function (x) { x.style.display = !cat || x.getAttribute("data-cat") === cat ? "" : "none"; });
        }
      };
      renderCartBtn();
    }).catch(function (e) { msg(box, e.message, 1); });
  }

  // ---------------------------------------------------------------- content lists (blog, projects)
  function appList(box) {
    var c = box.getAttribute("data-c") || "post";
    api("list", { c: c, limit: +(box.getAttribute("data-limit") || 60) }, true).then(function (r) {
      if (!r.items.length) return msg(box, box.getAttribute("data-empty") || "Nothing published yet.");
      var byId = {};
      box.innerHTML = '<div class="wa-grid">' + r.items.map(function (p) {
        byId[p.id] = p;
        var title = p.title || p.name || "", sub = [p.date, p.client, p.location, p.year, p.status].filter(Boolean).join(" · ");
        return '<article class="wa-card wa-click" data-id="' + p.id + '">' + (p.image ? '<img loading="lazy" src="' + esc(p.image) + '" alt="">' : "") +
          '<div class="wa-cb">' + (sub ? '<p class="wa-meta">' + esc(sub) + "</p>" : "") + "<h3>" + esc(title) + '</h3><p class="wa-muted">' +
          esc((p.summary || p.description || p.body || "").slice(0, 160)) + '</p><span class="wa-more">Read more &rarr;</span></div></article>';
      }).join("") + "</div>";
      box.onclick = function (e) {
        var a = e.target.closest("[data-id]"); if (!a) return;
        var p = byId[a.getAttribute("data-id")];
        modal((p.image ? '<img class="wa-hero" src="' + esc(p.image) + '" alt="">' : "") + "<h2>" + esc(p.title || p.name) + "</h2>" +
          '<p class="wa-meta">' + esc([p.date, p.client, p.location, p.year, p.status].filter(Boolean).join(" · ")) + "</p>" +
          para(p.body || p.description || p.summary || ""));
      };
    }).catch(function (e) { msg(box, e.message, 1); });
  }

  // ---------------------------------------------------------------- jobs + apply
  function appJobs(box) {
    Promise.all([meta(), api("list", { c: "job" }, true)]).then(function (res) {
      var m = res[0], jobs = res[1].items, byId = {};
      if (!jobs.length) {
        box.innerHTML = '<p class="wa-muted">No open positions right now - you can still send us your CV.</p><button class="btn p wa-gen">Send CV</button>';
      } else {
        box.innerHTML = '<div class="wa-jobs">' + jobs.map(function (j) {
          byId[j.id] = j;
          return '<article class="wa-job"><div><h3>' + esc(j.title) + '</h3><p class="wa-meta">' + esc([j.location, j.type].filter(Boolean).join(" · ")) + "</p>" +
            para(j.description || "") + '</div><button class="btn p" data-apply="' + j.id + '">Apply</button></article>';
        }).join("") + "</div>";
      }
      box.onclick = function (e) {
        var a = e.target.closest("[data-apply], .wa-gen"); if (!a) return;
        var j = byId[a.getAttribute("data-apply")] || { title: "General application" };
        var mb = modal("<h3>Apply: " + esc(j.title) + "</h3><div></div>"), host = mb.querySelector("div");
        var fields = m.collections.application.fields.map(function (f) { return f.k === "job" ? { k: "job", type: "hidden" } : f; });
        host.innerHTML = formHtml(fields, "Send application", { job: j.title });
        bindForm(host.querySelector("form"), function (fd) { fd.append("c", "application"); return api("create", fd).then(function (r) { done(host, r.ref, "Application received"); }); });
      };
    }).catch(function (e) { msg(box, e.message, 1); });
  }

  // ---------------------------------------------------------------- tracking + newsletter
  function appTrack(box) {
    box.innerHTML = '<form class="wa-inline"><input name="ref" placeholder="Your reference, e.g. BK-7KQ2MX" required aria-label="Reference"><button class="btn p">Check status</button></form><div class="wa-res"></div>';
    var res = box.querySelector(".wa-res"), f = box.querySelector("form");
    var q = (location.hash.match(/ref=([A-Z0-9-]+)/i) || [])[1]; if (q) f.elements.ref.value = q;
    f.onsubmit = function (e) {
      e.preventDefault(); res.innerHTML = '<span class="wa-muted">Checking...</span>';
      api("track", { ref: f.elements.ref.value.trim() }, true).then(function (r) {
        var i = r.item;
        res.innerHTML = '<div class="wa-status"><p class="wa-meta">' + esc(i.type) + " &middot; " + esc(i.ref) + '</p><h3>Status: <span class="wa-badge">' + esc(i.status) + "</span></h3>" +
          (i.date ? "<p>" + esc((i.service ? i.service + ", " : "") + i.date + " " + (i.time || "")) + "</p>" : "") +
          (i.total ? "<p>Total: " + money(i.total) + "</p>" : "") + (i.note ? '<p class="wa-note">' + esc(i.note) + "</p>" : "") +
          '<p class="wa-muted">Last update: ' + new Date(i.updated * 1000).toLocaleString() + "</p></div>";
      }).catch(function (e2) { res.innerHTML = '<div class="wa-msg bad">' + esc(e2.message) + "</div>"; });
    };
  }
  function appNewsletter(box) {
    box.innerHTML = '<form class="wa-inline"><input type="email" name="email" placeholder="Your email" required aria-label="Email"><input class="wa-hp" name="website_url" tabindex="-1" autocomplete="off"><button class="btn p">Subscribe</button></form>';
    var f = box.querySelector("form");
    f.onsubmit = function (e) {
      e.preventDefault(); var fd = new FormData(f); fd.append("c", "subscriber");
      api("create", fd).then(function (r) { msg(box, r.message || "Thank you for subscribing!"); }).catch(function (x) { msg(box, x.message, 1); });
    };
  }

  var APPS = { form: appForm, booking: appBooking, shop: appShop, list: appList, jobs: appJobs, track: appTrack, newsletter: appNewsletter };
  function start() {
    document.querySelectorAll("[data-app]").forEach(function (box) {
      var f = APPS[box.getAttribute("data-app")];
      if (f && !box.getAttribute("data-ready")) { box.setAttribute("data-ready", "1"); f(box); }
    });
    // the normal contact form of the site -> stored in the admin panel too
    renderCartBtn();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
