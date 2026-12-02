/* IBR publications list.
 *
 * Usage, anywhere on a web page:
 *   <div id="ibr-publications"></div>
 *   <script async src="https://dreedsyr.github.io/publications.ibrinc.org/embed.js"></script>
 *
 * Optional attributes on the div:
 *   data-tags="Fatigue,Sleep"   show only papers carrying one of these tags
 *   data-limit="10"             show only the newest N papers
 *   data-layout="sidebar"       topic list in a right-hand box instead of buttons
 *   data-base="https://..."     where publications.json lives, if not the default
 */
(function () {
  "use strict";
  var DEFAULT_BASE = "https://dreedsyr.github.io/publications.ibrinc.org/";
  var script = document.currentScript;

  var CSS = [
    ":host{all:initial;display:block}",
    ".ibrp{font-family:Inter,system-ui,-apple-system,'Segoe UI',Roboto,Arial,sans-serif;font-size:15px;line-height:1.45;color:#3d3d4e;text-align:left}",
    ".ibrp *{box-sizing:border-box}",
    ".ibrp-grid{display:grid;grid-template-columns:minmax(0,1fr);gap:28px}",
    ".ibrp--sidebar .ibrp-grid{grid-template-columns:minmax(0,1fr) 267px}",
    "@media (max-width:820px){.ibrp--sidebar .ibrp-grid{grid-template-columns:minmax(0,1fr)}.ibrp--sidebar .ibrp-side{order:-1}}",
    ".ibrp-search{position:relative;display:block;max-width:420px;margin:0 0 16px}",
    ".ibrp-search svg{position:absolute;left:16px;top:50%;width:16px;height:16px;margin-top:-8px;stroke:#331869;fill:none;stroke-width:2.2;stroke-linecap:round}",
    ".ibrp-search input{width:100%;font:inherit;color:#331869;background:#fff;border:1px solid #dfe4e6;border-radius:99px;padding:12px 16px 12px 44px;box-shadow:0 1px 2px rgba(0,0,0,.05);outline:none;-webkit-appearance:none;appearance:none}",
    ".ibrp-search input::placeholder{color:#8a8aa0}",
    ".ibrp-search input:focus-visible{border-color:#795bd7;box-shadow:0 0 0 3px rgba(121,91,215,.25)}",
    ".ibrp-tags{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 14px;padding:0}",
    ".ibrp-tag{font:inherit;font-size:14.25px;line-height:1;cursor:pointer;color:#331869;background:#f4f5f5;border:0;border-radius:4px;padding:10px 14px}",
    ".ibrp-tag:hover{background:#e9e6f7}",
    ".ibrp-tag[aria-pressed=true]{color:#fff;background:#795bd7}",
    ".ibrp-tag:focus-visible,.ibrp-sidelink:focus-visible,.ibrp-chip:focus-visible,.ibrp-title a:focus-visible{outline:2px solid #795bd7;outline-offset:2px}",
    ".ibrp-tag span,.ibrp-sidelink span{opacity:.65;font-size:.9em;margin-left:6px}",
    ".ibrp-count{margin:0;padding:0 0 14px;font-size:14.25px;color:rgba(0,0,0,.6);border-bottom:1px solid #dfe4e6}",
    ".ibrp-year{font-family:'Plus Jakarta Sans',Inter,system-ui,sans-serif;font-size:14px;font-weight:700;letter-spacing:.08em;color:#795bd7;margin:26px 0 0;padding:0}",
    ".ibrp-item{padding:18px 0;border-bottom:1px solid #dfe4e6}",
    ".ibrp-title{font-family:'Plus Jakarta Sans',Inter,system-ui,sans-serif;font-size:18px;font-weight:600;line-height:1.25;color:#331869;margin:0 0 6px;padding:0}",
    ".ibrp-title a{color:inherit;text-decoration:none}",
    ".ibrp-title a:hover{text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:3px}",
    ".ibrp-authors,.ibrp-venue{margin:0;font-size:14.25px;color:rgba(0,0,0,.7)}",
    ".ibrp-authors strong{font-weight:600;color:#3d3d4e}",
    ".ibrp-venue{margin-top:2px}",
    ".ibrp-chips{display:flex;flex-wrap:wrap;gap:6px;list-style:none;margin:10px 0 0;padding:0}",
    ".ibrp-chip{font:inherit;font-size:12.5px;line-height:1;cursor:pointer;color:#331869;background:#f8f8ff;border:1px solid #e3e0f5;border-radius:99px;padding:5px 10px}",
    ".ibrp-chip:hover{background:#e9e6f7}",
    ".ibrp-empty{padding:28px 0;color:rgba(0,0,0,.6)}",
    ".ibrp-foot{margin:18px 0 0;font-size:13px;color:rgba(0,0,0,.55)}",
    ".ibrp-foot a{color:inherit}",
    ".ibrp-box{background:#f4f5f5;border-radius:4px;padding:28px;margin:0 0 28px}",
    ".ibrp-box h3{font-family:'Plus Jakarta Sans',Inter,system-ui,sans-serif;font-size:17px;font-weight:600;line-height:1.3;color:#331869;margin:0 0 16px}",
    ".ibrp-box ul{list-style:none;margin:0;padding:0}",
    ".ibrp-box li{margin:0 0 9px}",
    ".ibrp-box p{margin:0;font-size:14.25px}",
    ".ibrp-sidelink{font:inherit;font-size:14.25px;text-align:left;cursor:pointer;color:#3d3d4e;background:none;border:0;padding:0}",
    ".ibrp-sidelink:hover{color:#795bd7}",
    ".ibrp-sidelink[aria-pressed=true]{color:#795bd7;font-weight:600}"
  ].join("\n");

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  function venueLine(p) {
    var frag = document.createDocumentFragment();
    var rest = "";
    if (p.volume) rest += ", " + p.volume + (p.issue ? "(" + p.issue + ")" : "");
    if (p.pages) rest += ", " + p.pages;
    if (p.venue) {
      frag.appendChild(el("em", null, p.venue));
    } else {
      rest = rest.replace(/^, /, "");
    }
    if (rest) frag.appendChild(document.createTextNode(rest));
    return frag;
  }

  function mount(host) {
    if (host.__ibrp) return;
    host.__ibrp = true;
    var base = host.getAttribute("data-base") ||
      (script && script.src ? script.src.replace(/[^/]*$/, "") : DEFAULT_BASE);
    var only = (host.getAttribute("data-tags") || "").split(",")
      .map(function (s) { return s.trim().toLowerCase(); }).filter(Boolean);
    var limit = parseInt(host.getAttribute("data-limit") || "0", 10) || 0;
    var sidebar = host.getAttribute("data-layout") === "sidebar";

    var root = host.attachShadow ? host.attachShadow({ mode: "open" }) : host;
    var style = el("style");
    style.textContent = CSS;
    root.appendChild(style);
    var wrap = el("div", "ibrp" + (sidebar ? " ibrp--sidebar" : ""));
    root.appendChild(wrap);
    wrap.appendChild(el("p", "ibrp-empty", "Loading publications…"));

    fetch(base + "data/publications.json", { cache: "no-cache" })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (data) { render(wrap, data, only, limit, sidebar); })
      .catch(function () {
        wrap.textContent = "";
        wrap.appendChild(el("p", "ibrp-empty", "The publications list could not be loaded. Please try again later."));
      });
  }

  function render(wrap, data, only, limit, sidebar) {
    var all = (data.items || []).filter(function (p) {
      if (!only.length) return true;
      return (p.tags || []).some(function (t) { return only.indexOf(t.toLowerCase()) > -1; });
    });
    if (limit) all = all.slice(0, limit);

    var counts = {};
    all.forEach(function (p) { (p.tags || []).forEach(function (t) { counts[t] = (counts[t] || 0) + 1; }); });
    var tags = (data.tags || []).filter(function (t) { return counts[t]; });
    Object.keys(counts).forEach(function (t) { if (tags.indexOf(t) < 0) tags.push(t); });

    var state = { tag: "", q: "" };
    wrap.textContent = "";
    var grid = el("div", "ibrp-grid");
    var main = el("div", "ibrp-main");
    grid.appendChild(main);
    wrap.appendChild(grid);

    var label = el("label", "ibrp-search");
    label.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.6-3.6"/></svg>';
    var input = el("input");
    input.type = "search";
    input.placeholder = "Search publications";
    input.setAttribute("aria-label", "Search publications by title, author or journal");
    label.appendChild(input);
    main.appendChild(label);

    var buttons = [];
    function tagButton(cls, name, n) {
      var b = el("button", cls, name || "All");
      b.type = "button";
      b.appendChild(el("span", null, String(n)));
      b.addEventListener("click", function () { state.tag = name; update(); });
      buttons.push([b, name]);
      return b;
    }

    if (tags.length && !sidebar) {
      var row = el("div", "ibrp-tags");
      row.setAttribute("role", "group");
      row.setAttribute("aria-label", "Filter by topic");
      row.appendChild(tagButton("ibrp-tag", "", all.length));
      tags.forEach(function (t) { row.appendChild(tagButton("ibrp-tag", t, counts[t])); });
      main.appendChild(row);
    }

    var count = el("p", "ibrp-count");
    count.setAttribute("aria-live", "polite");
    main.appendChild(count);
    var list = el("div", "ibrp-list");
    main.appendChild(list);

    var foot = el("p", "ibrp-foot");
    var when = data.generated ? new Date(data.generated + "T12:00:00") : null;
    foot.appendChild(document.createTextNode(
      (when && !isNaN(when) ? "Updated " + when.toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" }) + ". " : "") +
      "IBR authors appear in bold. Publication data from "));
    var oa = el("a", null, "OpenAlex");
    oa.href = "https://openalex.org/";
    oa.rel = "noopener";
    foot.appendChild(oa);
    foot.appendChild(document.createTextNode("."));
    main.appendChild(foot);

    if (sidebar) {
      var side = el("aside", "ibrp-side");
      if (tags.length) {
        var box = el("div", "ibrp-box");
        box.appendChild(el("h3", null, "Research Topics"));
        var ul = el("ul");
        [""].concat(tags).forEach(function (t) {
          var li = el("li");
          li.appendChild(tagButton("ibrp-sidelink", t, t ? counts[t] : all.length));
          ul.appendChild(li);
        });
        box.appendChild(ul);
        side.appendChild(box);
      }
      var about = el("div", "ibrp-box");
      about.appendChild(el("h3", null, "About This List"));
      about.appendChild(el("p", null, "Journal articles and book chapters by IBR scientists. The list refreshes automatically as new work is published."));
      side.appendChild(about);
      grid.appendChild(side);
    }

    function matches(p) {
      if (state.tag && (p.tags || []).indexOf(state.tag) < 0) return false;
      if (!state.q) return true;
      var hay = (p.title + " " + (p.venue || "") + " " + p.year + " " +
        (p.authors || []).map(function (a) { return a.name; }).join(" ")).toLowerCase();
      return state.q.split(/\s+/).every(function (w) { return hay.indexOf(w) > -1; });
    }

    function update() {
      buttons.forEach(function (b) { b[0].setAttribute("aria-pressed", String(b[1] === state.tag)); });
      var shown = all.filter(matches);
      count.textContent = shown.length + (shown.length === 1 ? " publication" : " publications") +
        (state.tag ? " tagged " + state.tag : "") + (state.q ? " matching “" + input.value.trim() + "”" : "");
      list.textContent = "";
      if (!shown.length) {
        list.appendChild(el("p", "ibrp-empty", "No publications match. Try a different search or topic."));
        return;
      }
      var year = null;
      shown.forEach(function (p) {
        if (p.year !== year) {
          year = p.year;
          list.appendChild(el("h2", "ibrp-year", year ? String(year) : "Undated"));
        }
        var item = el("article", "ibrp-item");
        var h = el("h3", "ibrp-title");
        if (p.url && /^https?:\/\//.test(p.url)) {
          var a = el("a", null, p.title);
          a.href = p.url;
          a.target = "_blank";
          a.rel = "noopener";
          h.appendChild(a);
        } else {
          h.textContent = p.title;
        }
        item.appendChild(h);

        if (p.authors && p.authors.length) {
          var au = el("p", "ibrp-authors");
          p.authors.forEach(function (x, i) {
            if (i) au.appendChild(document.createTextNode(", "));
            au.appendChild(x.ibr ? el("strong", null, x.name) : document.createTextNode(x.name));
          });
          item.appendChild(au);
        }
        if (p.venue || p.volume || p.pages) {
          var v = el("p", "ibrp-venue");
          v.appendChild(venueLine(p));
          item.appendChild(v);
        }
        if (p.tags && p.tags.length) {
          var chips = el("ul", "ibrp-chips");
          p.tags.forEach(function (t) {
            var li = el("li");
            var c = el("button", "ibrp-chip", t);
            c.type = "button";
            c.title = "Show all publications tagged " + t;
            c.addEventListener("click", function () {
              state.tag = t;
              update();
              wrap.scrollIntoView({ behavior: "smooth", block: "start" });
            });
            li.appendChild(c);
            chips.appendChild(li);
          });
          item.appendChild(chips);
        }
        list.appendChild(item);
      });
    }

    var timer;
    input.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(function () { state.q = input.value.trim().toLowerCase(); update(); }, 120);
    });
    update();
  }

  function start() {
    var hosts = document.querySelectorAll("#ibr-publications, [data-ibr-publications]");
    for (var i = 0; i < hosts.length; i++) mount(hosts[i]);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
