import { escapeHTML as e, formatNumber as num, parseSSE } from "./utils.mjs";
const $ = (s, root = document) => root.querySelector(s);
const paths = {
  grid: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  providers: "M12 3v4 M12 17v4 M3 12h4 M17 12h4 M8 8h8v8H8z",
  plus: "M12 5v14 M5 12h14",
  key: "M15 7a4 4 0 1 0 0 8 4 4 0 0 0 0-8z M11 13l-8 8 M4 17l3 3",
  play: "m8 5 12 7-12 7z",
  chart: "M4 20V10 M10 20V4 M16 20v-8 M22 20H2",
  book: "M12 5v16 M12 5C8 2 4 3 2 4v15c4-1 7-1 10 2 3-3 6-3 10-2V4c-4-1-7-2-10 1z",
  users:
    "M16 21v-3a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v3 M9 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8 M18 4a4 4 0 0 1 0 7 M22 21v-3a4 4 0 0 0-3-4",
  org: "M4 21V3h12v18 M16 10h5v11 M8 7h4 M8 11h4 M8 15h4 M2 21h21",
  settings:
    "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8 M12 2v3 M12 19v3 M2 12h3 M19 12h3 M5 5l2 2 M17 17l2 2 M5 19l2-2 M17 7l2-2",
  audit: "M6 3h12v18H6z M9 7h6 M9 11h6 M9 15h4",
  health: "M2 12h5l3-8 4 16 3-8h5",
  arrow: "M5 12h14 M14 7l5 5-5 5",
  logout: "M9 4H3v16h6 M10 12h11 M16 7l5 5-5 5",
  globe:
    "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M3 12h18 M12 3c5 5 5 13 0 18-5-5-5-13 0-18",
  clock: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18 M12 7v5l3 2",
  check: "m5 12 4 4L19 6",
  copy: "M8 8h12v13H8z M4 16H2V2h12v2",
  close: "m6 6 12 12 M6 18 18 6",
  menu: "M3 6h18 M3 12h18 M3 18h18",
  terminal: "m4 6 6 6-6 6 M12 18h8",
};
const icon = (n) =>
  `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[n] || paths.grid}"/></svg>`;
let user = null,
  csrf = "",
  route = "overview",
  dataCache = {},
  toastTimer;
const isAdmin = () => ["owner", "administrator"].includes(user?.role);
const canWrite = () => user?.role !== "viewer";
async function api(url, options = {}) {
  const headers = {
    "Content-Type": "application/json",
    "X-CSRF-Token": csrf,
    ...options.headers,
  };
  const response = await fetch(url, { ...options, headers });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error?.message || "Request failed.");
  return data;
}
const post = (url, data = {}) =>
  api(url, { method: "POST", body: JSON.stringify(data) });
function toast(text) {
  $("#toast").textContent = text;
  $("#toast").style.display = "block";
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("#toast").style.display = "none"), 4500);
}
function date(t) {
  return t
    ? new Date(t * 1000).toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "Never";
}
function badge(s) {
  return `<span class="badge ${e(s)}">${s === "connected" ? '<span class="status-dot"></span>' : ""}${e(s)}</span>`;
}
function empty(title, body, button = "") {
  return `<div class="empty">${icon("providers")}<strong>${e(title)}</strong><p>${e(body)}</p>${button}</div>`;
}
function head(title, subtitle, actions = "") {
  return `<div class="pagehead"><div><div class="eyebrow">Workspace / ${e(route.replaceAll("-", " "))}</div><h1>${e(title)}</h1><p>${e(subtitle)}</p></div><div class="actions">${actions}</div></div>`;
}
function panel(title, subtitle, body, action = "") {
  return `<section class="panel"><div class="panelhead"><div><h2>${title}</h2>${subtitle ? `<p>${subtitle}</p>` : ""}</div>${action}</div>${body}</section>`;
}
function table(columns, rows, none = "No records yet") {
  return rows.length
    ? `<div class="tablewrap"><table><thead><tr>${columns.map((c) => `<th>${c}</th>`).join("")}</tr></thead><tbody>${rows.map((row) => `<tr>${row.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`
    : empty(none, "Activity will appear here as you use your gateway.");
}
function modal(title, body) {
  $("#modal").innerHTML =
    `<div class="modalhead"><h2>${e(title)}</h2><button data-close aria-label="Close">${icon("close")}</button></div><div class="modalbody">${body}</div>`;
  $("#modal").showModal();
  $("[data-close]").onclick = () => $("#modal").close();
}
function field(label, name, type = "text", value = "", help = "") {
  return `<div class="field"><label for="${name}">${label}</label><input id="${name}" name="${name}" type="${type}" value="${e(value)}" ${type === "password" ? 'autocomplete="new-password"' : ""} required>${help ? `<small>${help}</small>` : ""}</div>`;
}
function submitForm(form, action) {
  form.onsubmit = async (ev) => {
    ev.preventDefault();
    const button = $("[type=submit]", form);
    button.disabled = true;
    $(".formerror", form)?.remove();
    try {
      await action(new FormData(form));
    } catch (err) {
      const el = document.createElement("div");
      el.className = "errorbox formerror";
      el.textContent = err.message;
      form.prepend(el);
    } finally {
      button.disabled = false;
    }
  };
}
function branding() {
  document.documentElement.style.setProperty(
    "--accent",
    user?.branding?.accent || "#b3ed88",
  );
  document.title = user?.branding?.app_name || "Universal AI Gateway";
}
function authPage(register = false) {
  $("#app").innerHTML =
    `<div class="authpage"><section class="authstory"><a class="brand" href="#login"><span class="brandmark">↗</span><div>Universal<small>AI GATEWAY</small></div></a><h1>Every model.<br>One endpoint.<br><span>Your infrastructure.</span></h1><p>The independent control plane for your AI stack. Connect providers, manage access, and keep every request in view.</p><div class="network-art"><span class="node">{ app }</span><span class="wire"></span><span class="node">↗ gateway</span><span class="wire"></span><span class="node">AI</span></div><div class="authfeatures"><span>✓ Self-hosted</span><span>✓ OpenAI-compatible</span><span>✓ Built for developers</span></div><div class="authfoot">YOUR MODELS. YOUR DATA. YOUR CONTROL.</div></section><section class="authform"><div class="authinner"><div class="eyebrow">Welcome to your control plane</div><h1>${register ? "Create your workspace" : "Welcome back"}</h1><p>${register ? "Start with a mock provider. Connect your AI stack when you’re ready." : "Sign in to manage your AI infrastructure."}</p><form id="authform">${register ? field("Your name", "name") + field("Organization name", "organization") : ""}${field("Work email", "email", "email")}${field("Password", "password", "password", "", register ? "Use at least 12 characters." : "")}<button type="submit" class="primary">${register ? "Create workspace" : "Sign in"} ${icon("arrow")}</button></form><p class="authswitch">${register ? 'Already have an account? <a href="#login">Sign in</a>' : 'New here? <a href="#register">Create a workspace</a>'}</p><p class="tiny muted">Password recovery is operator-assisted. Contact your deployment administrator for a single-use reset link.</p></div></section></div>`;
  submitForm($("#authform"), async (form) => {
    const data = await post(
      "/api/auth/" + (register ? "register" : "login"),
      Object.fromEntries(form),
    );
    csrf = data.csrf;
    user = await api("/api/auth/me");
    location.hash = "overview";
    await render();
  });
}
const nav = [
  [
    "WORKSPACE",
    [
      ["overview", "Overview", "grid"],
      ["providers", "AI Providers", "providers"],
      ["sessions", "Browser Sessions", "globe"],
      ["keys", "API Keys", "key"],
      ["playground", "API Playground", "terminal"],
      ["analytics", "Usage Analytics", "chart"],
    ],
  ],
  ["DEVELOPERS", [["docs", "API Documentation", "book"]]],
  [
    "ADMINISTRATION",
    [
      ["users", "Team Members", "users"],
      ["organizations", "Organizations", "org"],
      ["settings", "Settings", "settings"],
      ["audit", "Audit Logs", "audit"],
      ["health", "System Health", "health"],
    ],
  ],
];
function shell() {
  branding();
  $("#app").innerHTML =
    `<div class="shell"><aside class="sidebar"><a class="brand" href="#overview"><span class="brandmark">↗</span><div>${e(user.branding?.app_name || "Universal")}<small>AI GATEWAY</small></div></a><a class="workspace" href="#organizations"><span class="avatar">${e(user.organization.name.slice(0, 2).toUpperCase())}</span><div><strong style="font-size:12px">${e(user.organization.name)}</strong><div class="muted">Personal workspace⌄</div></div></a><nav>${nav
      .map(
        ([label, items]) =>
          `<div class="navgroup">${label}</div>${items
            .filter(([id]) => isAdmin() || !["audit", "settings"].includes(id))
            .map(
              ([id, label, i]) =>
                `<a class="nav ${route === id ? "active" : ""}" href="#${id}">${icon(i)}${label}</a>`,
            )
            .join("")}`,
      )
      .join(
        "",
      )}</nav><div class="sidebar-bottom"><div class="edition"><span class="tiny green">${icon("providers")} COMMUNITY EDITION</span><p>Self-hosted. Fully in your control.</p></div><div class="profile"><span class="avatar">${e(user.name[0].toUpperCase())}</span><div><strong style="font-size:12px">${e(user.name)}</strong><div class="muted tiny" style="margin-top:4px">${e(user.role)}</div></div><button id="logout" title="Sign out">${icon("logout")}</button></div></div></aside><main class="main"><header class="topbar"><div><button class="menu-toggle" aria-label="Toggle navigation">${icon("menu")}</button>Workspace <span style="margin:0 10px;color:#4a574d">/</span> <span style="color:#d4dfd6">${e(nav.flatMap((x) => x[1]).find((x) => x[0] === route)?.[1] || "Provider details")}</span></div><div class="right"><a href="#docs">${icon("book")} Documentation ↗</a><span class="live-label"><span class="status-dot"></span>Self-hosted gateway</span></div></header><div class="content" id="content"><div class="loading">Loading workspace…</div></div></main></div>`;
  $("#logout").onclick = async () => {
    try {
      await post("/api/auth/logout");
      user = null;
      csrf = "";
      location.hash = "login";
      authPage();
    } catch (err) {
      toast(err.message);
    }
  };
  $(".menu-toggle").onclick = () => $(".sidebar").classList.toggle("open");
}
let generation = 0;
async function render() {
  const current = ++generation;
  route = location.hash.slice(1) || "overview";
  if (!user) {
    authPage(route === "register");
    return;
  }
  if (["login", "register"].includes(route)) route = "overview";
  shell();
  try {
    const fn =
      pages[route] || (route.startsWith("provider/") ? providerDetail : null);
    if (!fn) throw new Error("Page not found.");
    const html = await fn();
    if (current !== generation) return;
    $("#content").innerHTML =
      html +
      `<footer class="footer"><span>Universal AI Gateway <span class="mono">v0.1.0</span></span><span>Built for an independent AI stack.</span></footer>`;
    bind();
  } catch (err) {
    if (current === generation)
      $("#content").innerHTML =
        `<div class="errorbox">${e(err.message)}</div><button id="retry">Try again</button>`;
    $("#retry")?.addEventListener("click", render);
  }
}
function chart(u) {
  const days = Array.from({ length: 14 }, (_, i) => {
    const d = new Date();
    d.setUTCDate(d.getUTCDate() - 13 + i);
    return d.toISOString().slice(0, 10);
  });
  const vals = days.map((d) => u.daily[d] || 0),
    max = Math.max(4, ...vals);
  return `<div class="chart"><div class="yaxis"><span>${num(max)}</span><span>${num(Math.round(max * 0.75))}</span><span>${num(Math.round(max * 0.5))}</span><span>${num(Math.round(max * 0.25))}</span><span>0</span></div><div class="plot"><div class="bars">${vals.map((v, i) => `<div class="bar" style="height:${Math.max(1, (v / max) * 100)}%" title="${days[i]}: ${v} requests"></div>`).join("")}</div><div class="xaxis">${[0, 3, 6, 9, 13].map((i) => `<span>${days[i].slice(5)}</span>`).join("")}</div></div></div><div class="legend"><span class="status-dot"></span> API requests · UTC · Last 14 days${u.total ? "" : " · No requests recorded"}</div>`;
}
function stats(u, p) {
  return `<div class="stats">${[
    ["Total requests", num(u.total), "Recorded completions", "chart"],
    [
      "Connected providers",
      `${p.filter((p) => p.status === "connected").length} <span style="font-size:15px;color:var(--muted)">/ ${p.length}</span>`,
      "Validated connections",
      "providers",
    ],
    [
      "Success rate",
      u.total ? ((u.successful / u.total) * 100).toFixed(1) + "%" : "—",
      u.total
        ? `${num(u.failed)} failed requests`
        : "Awaiting your first request",
      "check",
    ],
    [
      "Avg. response time",
      u.total
        ? `${num(u.average_latency_ms)} <span style="font-size:14px">ms</span>`
        : "—",
      "Includes full streaming duration",
      "clock",
    ],
  ]
    .map(
      ([label, value, foot, i]) =>
        `<div class="stat"><div class="stat-top">${label}${icon(i)}</div><div class="stat-value">${value}</div><div class="stat-foot">${foot}</div></div>`,
    )
    .join("")}</div>`;
}
function requestTable(u, limit = 100) {
  return table(
    ["Request / Model", "Provider", "Status", "Latency", "Time"],
    u.requests
      .slice(0, limit)
      .map((r) => [
        `${e(r.model.split("/").slice(1).join("/"))}<br><span class="mono tiny">${e(r.id.slice(0, 18))}…</span>`,
        e(
          dataCache.providers?.find((p) => p.id === r.provider_id)?.name ||
            r.provider_id.slice(0, 8),
        ),
        badge(r.status === 200 ? "success" : "error"),
        `${num(r.latency_ms)} ms`,
        date(r.created),
      ]),
    "No requests yet",
  );
}
const pages = {
  overview: async () => {
    const [u, p] = await Promise.all([
      api("/api/usage"),
      api("/api/providers"),
    ]);
    dataCache.providers = p;
    return (
      head(
        "Your AI infrastructure, at a glance.",
        "Monitor your gateway, manage connections, and build with any model.",
        `<button data-action="refresh">${icon("clock")} Refresh</button>${isAdmin() ? `<button class="primary" data-action="add-provider">${icon("plus")} Add provider</button>` : ""}`,
      ) +
      (!p.length
        ? `<div class="banner"><div><h2>One gateway. A world of possibilities.</h2><p>Connect your first provider to start routing requests through a single, unified API.</p></div><span class="banner-art">⌘ → ✳</span></div>`
        : "") +
      stats(u, p) +
      `<div class="grid">${panel("Request activity", "A live picture of your gateway traffic", chart(u), '<span class="badge">Last 14 days</span>')}${panel(
        "Your providers",
        `${p.length} configured integration${p.length === 1 ? "" : "s"}`,
        p.length
          ? p
              .slice(0, 4)
              .map(
                (p) =>
                  `<a class="provider-row" href="#provider/${p.id}"><span class="provider-logo">${p.kind === "mock" ? "⌘" : "✳"}</span><div class="provider-info"><strong>${e(p.name)}</strong><span>${e(p.kind)} · ${p.models.length} models</span></div>${badge(p.status)}</a>`,
              )
              .join("")
          : empty(
              "No providers connected",
              "Add an integration or use the mock provider to explore.",
            ),
        '<a class="tiny green" href="#providers">View all ↗</a>',
      )}</div>` +
      panel(
        "Recent requests",
        "Real traffic. No sampled or simulated metrics.",
        requestTable(u, 5) +
          `<div class="tablefooter"><span>Showing ${Math.min(5, u.total)} of ${num(u.total)} requests · last 30 days</span><a href="#analytics" class="green">View analytics →</a></div>`,
      ) +
      `<div class="bottomcards">${[
        [
          "playground",
          "terminal",
          "Test your gateway",
          "Send a request in the API Playground.",
        ],
        [
          "docs",
          "book",
          "Build something great",
          "Explore API endpoints and integration guides.",
        ],
        [
          "keys",
          "key",
          "Control your access",
          "Create scoped keys for your applications.",
        ],
      ]
        .map(
          ([href, i, title, sub]) =>
            `<a class="quicklink" href="#${href}">${icon(i)}<div><strong>${title} ↗</strong><p>${sub}</p></div></a>`,
        )
        .join("")}</div>`
    );
  },
  providers: async () => {
    const p = await api("/api/providers");
    dataCache.providers = p;
    return (
      head(
        "AI Providers",
        "Your models, connected through one consistent interface.",
        isAdmin()
          ? `<button class="primary" data-action="add-provider">${icon("plus")} Add provider</button>`
          : "",
      ) +
      (p.length
        ? `<div class="cardgrid">${p.map((p) => `<div class="panel provider-card"><div class="top"><span class="provider-logo">${p.kind === "mock" ? "⌘" : "✳"}</span>${badge(p.status)}</div><h2>${e(p.name)}</h2><p>${e(p.kind)}<br>${p.models.length} discovered models</p><div class="tiny muted">Last checked ${date(p.last_checked)}</div><div class="actions"><a class="small" href="#provider/${p.id}">View details →</a>${isAdmin() ? `<button class="small" data-validate="${p.id}">Validate connection</button>` : ""}</div></div>`).join("")}</div>`
        : panel(
            "Provider registry",
            "Only installed adapters can be connected.",
            empty(
              "Connect your first provider",
              "Choose the mock provider for local testing, OpenAI, or an allowlisted OpenAI-compatible endpoint.",
            ),
          )) +
      `<div class="notice">Supported adapters: Mock Echo, OpenAI official API, and OpenAI-compatible APIs. Arbitrary chat websites and browser automation are not supported.</div>`
    );
  },
  keys: async () => {
    const [keys, p] = await Promise.all([
      api("/api/keys"),
      api("/api/providers"),
    ]);
    dataCache.providers = p;
    return (
      head(
        "API Keys",
        "Secure, scoped access for every application.",
        canWrite()
          ? `<button class="primary" data-action="add-key">${icon("plus")} Create API key</button>`
          : "",
      ) +
      panel(
        "Access credentials",
        "Secrets are shown once. Only SHA-256 hashes are stored.",
        table(
          [
            "Name / Prefix",
            "Access",
            "Requests",
            "Last used",
            "Status",
            "Actions",
          ],
          keys.map((k) => [
            `${e(k.name)}<br><span class="mono">${e(k.prefix)}••••••</span>`,
            `${e(k.scopes)}<br><span class="tiny muted">${k.rpm}/min · ${k.provider_id ? "Provider-scoped" : "All providers"}</span>`,
            `${num(k.requests)} / ${num(k.request_limit)}`,
            date(k.last_used),
            badge(
              k.revoked
                ? "revoked"
                : k.expires * 1000 < Date.now()
                  ? "expired"
                  : "active",
            ),
            !k.revoked && canWrite()
              ? `<button class="small" data-rotate="${k.id}">Rotate</button> <button class="small danger" data-revoke="${k.id}">Revoke</button>`
              : "—",
          ]),
        ),
      )
    );
  },
  analytics: async () => {
    const days =
      new URLSearchParams(location.hash.split("?")[1]).get("days") || 30;
    const [u, p] = await Promise.all([
      api("/api/usage?days=" + days),
      api("/api/providers"),
    ]);
    dataCache.providers = p;
    dataCache.usage = u;
    return (
      head(
        "Usage Analytics",
        "Measured traffic and performance across your workspace.",
        `<select id="period" aria-label="Reporting period"><option value="7">Last 7 days</option><option value="30" selected>Last 30 days</option><option value="90">Last 90 days</option></select><button data-action="export">${icon("audit")} Export JSON</button>`,
      ) + `<div id="analytics-body">${analyticsBody(u, p)}</div>`
    );
  },
  playground: async () => {
    const p = (await api("/api/providers")).filter(
      (p) => p.status === "connected",
    );
    dataCache.providers = p;
    return (
      head(
        "API Playground",
        "Go from connected to your first completion. No SDK required.",
      ) +
      `<div class="playgrid">${panel("Request builder", "Requests use your API key and count toward its quota.", `<form id="playform" class="panelbody"><div class="field"><label for="model">Provider / Model</label><select id="model" name="model" required><option value="">Select a connected model</option>${p.flatMap((p) => p.models.map((m) => `<option value="${e(p.id + "/" + m)}">${e(p.name + " / " + m)}</option>`)).join("")}</select></div>${field("Gateway API key", "gatewaykey", "password", "", "Used only for this request. Never saved in browser storage.")}<div class="field"><label for="system">System message <span class="muted">(optional)</span></label><input id="system" name="system" placeholder="You are a helpful assistant."></div><div class="field"><label for="message">User message</label><textarea name="message" id="message" required placeholder="What would you like to ask?"></textarea></div><label class="check"><input type="checkbox" name="stream" checked>Stream response with SSE</label><div class="actions"><button type="button" data-action="copy-example">${icon("copy")} cURL</button><button type="submit" class="primary">${icon("play")} Send request</button></div></form>`)}${panel("Response", '<span id="response-meta">Ready when you are</span>', `<div class="panelbody"><div id="output" class="output muted">Your model’s response will appear here.</div><details><summary class="muted tiny">Inspect raw response</summary><pre class="code" id="raw-output">{}</pre></details></div>`)}</div>`
    );
  },
  docs: async () =>
    head(
      "Build with one API.",
      "A familiar interface. An independent infrastructure layer.",
      `<a href="/openapi.json" target="_blank" class="green">OpenAPI specification ↗</a>`,
    ) +
    panel(
      "Quickstart",
      "Use any HTTP client, or an OpenAI-compatible SDK.",
      `<div class="panelbody"><div class="docsection"><h2>01 · Connect and validate a provider</h2><p>Add a provider, then validate its credentials and discover its models. Mock Echo is local, free, and explicitly returns mock output. Real endpoints require operator allowlisting.</p><a class="green" href="#providers">Manage providers →</a></div><div class="docsection"><h2>02 · Create a scoped API key</h2><p>Generate a key with chat and models permissions. The secret is displayed only once. Use a Bearer authorization header; never put keys into URLs.</p><pre class="code">curl ${e(location.origin)}/v1/models \
  -H "Authorization: Bearer $UAG_API_KEY"</pre></div><div class="docsection"><h2>03 · Send a completion</h2><pre class="code">curl ${e(location.origin)}/v1/chat/completions \
  -H "Authorization: Bearer $UAG_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"PROVIDER_ID/MODEL_ID","messages":[{"role":"user","content":"Hello!"}],"stream":true}'</pre><p>Streaming returns SSE data frames and a final [DONE] marker. Mid-stream failures appear as an error frame. Token usage is included only if reported by the provider.</p></div><h2>Endpoint reference</h2>${table(
    ["Method", "Endpoint", "Permission"],
    [
      ["POST", "/v1/chat/completions", "chat"],
      ["GET", "/v1/models", "models"],
      ["GET", "/v1/providers", "providers"],
      ["GET", "/v1/usage", "usage (current key only)"],
      ["GET", "/v1/health", "Public readiness check"],
    ],
  )}<div class="notice">Text chat only: system, user, and assistant messages. No tool calls, image inputs, or embeddings are advertised. Model discovery does not imply every model supports chat or every tuning parameter. See repository documentation for capability details.</div><h2>Errors & limits</h2><p>400 invalid request/capability · 401 invalid credential · 403 insufficient scope · 409 disconnected provider · 429 quota/rate limit · 502 upstream error · 504 timeout. Every response includes an X-Request-ID header. Request bodies are limited to 256 KiB.</p></div>`,
    ),
  sessions: async () =>
    head(
      "Browser Sessions",
      "Authorized access, never access-control circumvention.",
    ) +
    panel(
      "Browser integration boundary",
      "No browser adapter is installed in this edition.",
      empty(
        "Browser sessions are not available",
        "This deployment supports API integrations only. No cookies, passwords, or browser sessions are collected.",
      ) +
        `<div class="panelbody"><div class="notice">A provider-specific adapter, documented permission to automate, and an isolated browser worker are required before this integration can be enabled. CAPTCHA bypass, anti-bot evasion, and arbitrary website scraping are not supported.</div><a href="#providers" class="green">Use an official API integration →</a></div>`,
    ),
  users: async () => {
    const m = await api("/api/members");
    return (
      head(
        "Team Members",
        "Organization-level roles and access controls.",
        user.role === "owner"
          ? `<button class="primary" data-action="add-member">${icon("plus")} Assign member</button>`
          : "",
      ) +
      panel(
        "Your team",
        "Owner · Administrator · Developer · Viewer",
        table(
          ["Member", "Email", "Role", "Actions"],
          m.map((m) => [
            e(m.name),
            e(m.email),
            badge(m.role),
            user.role === "owner" && m.role !== "owner"
              ? `<button class="small danger" data-remove-member="${m.id}">Remove</button>`
              : "—",
          ]),
        ),
      )
    );
  },
  organizations: async () => {
    const orgs = await api("/api/organizations");
    return (
      head("Organizations", "Switch between isolated workspaces.") +
      `<div class="cardgrid">${orgs.map((o) => `<div class="panel provider-card"><span class="provider-logo">${icon("org")}</span><h2 style="margin-top:20px">${e(o.name)}</h2><p>${e(o.role)}</p>${o.id === user.organization.id ? badge("current workspace") : `<button data-switch="${o.id}">Switch workspace ${icon("arrow")}</button>`}</div>`).join("")}</div><div class="notice">Registration creates an organization. Organization owners can add registered users from Team Members. Providers, keys, logs, and usage are isolated by organization.</div>`
    );
  },
  settings: async () => {
    if (!isAdmin()) throw new Error("Administrator access required.");
    return (
      head("Workspace Settings", "Make the control plane your own.") +
      panel(
        "Brand identity",
        "Applies to this organization’s dashboard.",
        `<form id="settingsform" class="panelbody" style="max-width:600px">${field("Application name", "app_name", "text", user.branding?.app_name || "Universal")}${field("Accent color", "accent", "color", user.branding?.accent || "#b3ed88")}<button class="primary" type="submit">Save branding</button></form>`,
      ) +
      `<div class="notice">This is the Community Edition. Commercial license activation, custom logos, email templates, and edition entitlements are not implemented. Operator settings—including domains, secrets, registration, and provider allowlists—are configured through the environment, not exposed in the dashboard.</div>`
    );
  },
  audit: async () => {
    const logs = await api("/api/audit");
    return (
      head("Audit Logs", "A record of security-sensitive workspace actions.") +
      panel(
        "Activity history",
        "Latest 200 events · prompts and credentials are never included.",
        table(
          ["Action", "Actor", "Resource", "Time"],
          logs.map((a) => [
            e(a.action),
            `<span class="mono">${e(a.actor.slice(0, 12))}…</span>`,
            `<span class="mono">${e(a.resource.slice(0, 18) || "—")}</span>`,
            date(a.created),
          ]),
        ),
      )
    );
  },
  health: async () => {
    const s = await api("/api/system");
    return (
      head(
        "System Health",
        "Current application readiness and installed capabilities.",
        `<button data-action="refresh">${icon("clock")} Run checks</button>`,
      ) +
      `<div class="stats">${[
        ["Gateway", s.gateway],
        ["Database", s.database],
        ["Installed adapters", s.adapters.length],
        ["Version", s.version],
      ]
        .map(
          ([k, v]) =>
            `<div class="stat"><div class="stat-top">${k}</div><div class="stat-value" style="font-size:23px">${e(v)}</div><div class="stat-foot">Checked ${new Date().toLocaleTimeString()}</div></div>`,
        )
        .join("")}</div>` +
      panel(
        "Integration capabilities",
        "Health is a live database check, not a provider uptime guarantee.",
        `<div class="panelbody"><dl class="detailgrid"><dt>API adapters</dt><dd>${e(s.adapters.join(", "))}</dd><dt>Browser worker</dt><dd>${e(s.browser.reason)}</dd><dt>Edition</dt><dd>Community</dd><dt>Commercial licensing</dt><dd>${e(s.licensing)}</dd></dl></div>`,
      )
    );
  },
};
function analyticsBody(u, p) {
  return (
    stats(u, p) +
    panel("Traffic trend", "UTC request counts", chart(u)) +
    `<div style="height:22px"></div>` +
    panel(
      "Request history",
      `Latest 100 completions · ${u.reported_tokens === null ? "Token usage not reported" : num(u.reported_tokens) + " provider-reported tokens"}${u.truncated ? " · Report capped at 10,000 records" : ""}`,
      requestTable(u),
    )
  );
}
async function providerDetail() {
  const p = (await api("/api/providers")).find(
    (p) => p.id === route.split("/")[1],
  );
  if (!p) throw new Error("Provider not found.");
  return (
    head(
      p.name,
      "Connection configuration and discovered model catalog.",
      isAdmin()
        ? `<button data-validate="${p.id}" class="primary">Validate connection</button><button class="danger" data-disable="${p.id}">Disable provider</button>`
        : "",
    ) +
    panel(
      "Connection details",
      "Credentials are encrypted at rest and never returned.",
      `<div class="panelbody"><dl class="detailgrid"><dt>Status</dt><dd>${badge(p.status)}</dd><dt>Integration</dt><dd>${e(p.kind)}</dd><dt>Provider ID</dt><dd class="mono">${e(p.id)}</dd><dt>Base URL</dt><dd>${e(p.base_url || "Local mock adapter (no network)")}</dd><dt>Last validation</dt><dd>${date(p.last_checked)}</dd><dt>Capabilities</dt><dd>${Object.entries(
        p.capabilities,
      )
        .map(([k, v]) => `${e(k)}: ${v ? "yes" : "no"}`)
        .join(" · ")}</dd></dl></div>`,
    ) +
    `<div style="height:22px"></div>` +
    panel(
      "Discovered models",
      "Use the full identifier in chat requests.",
      table(
        ["Model", "Gateway identifier"],
        p.models.map((m) => [e(m), `<code>${e(p.id + "/" + m)}</code>`]),
      ),
    )
  );
}
function addProvider() {
  modal(
    "Connect an AI provider",
    `<p>Choose an installed adapter. A new connection must be validated before it can receive traffic.</p><form id="providerform">${field("Display name", "name", "text", "", "For example: Production OpenAI")}<div class="field"><label for="kind">Integration type</label><select id="kind" name="kind"><option value="mock">Mock Echo · local, no credentials</option><option value="openai">OpenAI · official API</option><option value="openai-compatible">OpenAI-compatible · custom endpoint</option></select></div><div id="providercredentials" hidden><div class="field"><label for="base_url">Base URL</label><input id="base_url" name="base_url" placeholder="https://api.example.com/v1"><small>Operator must allowlist the hostname. HTTPS and public IPs only.</small></div><div class="field"><label for="api_key">Provider API credential</label><input id="api_key" name="api_key" type="password" autocomplete="new-password"><small>Encrypted at rest. Never included in API responses.</small></div></div><div class="actions"><button class="primary" type="submit">Create connection ${icon("arrow")}</button></div></form>`,
  );
  $("#kind").onchange = () => {
    $("#providercredentials").hidden = $("#kind").value === "mock";
    $("#base_url").value =
      $("#kind").value === "openai" ? "https://api.openai.com/v1" : "";
    $("#base_url").readOnly = $("#kind").value === "openai";
  };
  submitForm($("#providerform"), async (f) => {
    const p = await post("/api/providers", Object.fromEntries(f));
    $("#modal").close();
    toast("Provider created. Validate the connection to discover models.");
    location.hash = "provider/" + p.id;
  });
}
function showSecret(result) {
  modal(
    "Save your API key",
    `<div class="notice">This secret will not be shown again. Store it in your application’s secret manager.</div><pre class="code" id="secret">${e(result.key)}</pre><button class="primary" id="copy-secret">${icon("copy")} Copy key</button><p style="margin-top:20px">Expiration: ${date(result.expires)}. Rotation preserves the existing request budget.</p>`,
  );
  $("#copy-secret").onclick = () => copy(result.key);
}
async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast("Copied to clipboard.");
  } catch {
    toast("Clipboard unavailable. Select and copy the text manually.");
  }
}
function addKey() {
  modal(
    "Create an API key",
    `<form id="keyform">${field("Key name", "name", "text", "", "A descriptive application or environment name.")}<div class="field"><label for="provider_id">Provider access</label><select id="provider_id" name="provider_id"><option value="">All workspace providers</option>${(dataCache.providers || []).map((p) => `<option value="${p.id}">${e(p.name)}</option>`).join("")}</select></div><div class="field"><label>Permissions</label>${["chat", "models", "usage", "providers"].map((s) => `<label class="check"><input type="checkbox" name="scope" value="${s}" ${["chat", "models"].includes(s) ? "checked" : ""}>${s}</label>`).join("")}</div><div class="formrow">${field("Requests per minute", "rpm", "number", "60")}${field("Lifetime request limit", "request_limit", "number", "10000")}</div>${field("Expires in days (1–365)", "expires_days", "number", "90")}<button class="primary" type="submit">Generate key</button></form>`,
  );
  submitForm($("#keyform"), async (f) => {
    const result = await post("/api/keys", {
      name: f.get("name"),
      provider_id: f.get("provider_id") || null,
      scopes: f.getAll("scope"),
      rpm: Number(f.get("rpm")),
      request_limit: Number(f.get("request_limit")),
      expires_days: Number(f.get("expires_days")),
    });
    $("#modal").close();
    await render();
    showSecret(result);
  });
}
function bind() {
  document.querySelectorAll("[data-action]").forEach(
    (b) =>
      (b.onclick = async () => {
        const a = b.dataset.action;
        if (a === "add-provider") addProvider();
        if (a === "add-key") addKey();
        if (a === "refresh") render();
        if (a === "export") {
          const blob = new Blob([JSON.stringify(dataCache.usage, null, 2)], {
            type: "application/json",
          });
          const a = document.createElement("a");
          a.href = URL.createObjectURL(blob);
          a.download = "gateway-usage.json";
          a.click();
          setTimeout(() => URL.revokeObjectURL(a.href), 1000);
        }
        if (a === "copy-example") {
          const f = new FormData($("#playform"));
          copy(
            `curl ${location.origin}/v1/chat/completions -H 'Authorization: Bearer $UAG_API_KEY' -H 'Content-Type: application/json' -d '${JSON.stringify({ model: f.get("model") || "PROVIDER_ID/MODEL_ID", messages: [{ role: "user", content: f.get("message") || "Hello!" }], stream: f.has("stream") }).replaceAll("'", "'\\''")}'`,
          );
        }
        if (a === "add-member") {
          modal(
            "Assign a team member",
            `<p>The user must already be registered. Existing members’ roles will be updated.</p><form id="memberform">${field("Member email", "email", "email")}<div class="field"><label for="role">Role</label><select name="role" id="role"><option value="developer">Developer</option><option value="viewer">Viewer</option><option value="administrator">Administrator</option></select></div><button class="primary" type="submit">Save member</button></form>`,
          );
          submitForm($("#memberform"), async (f) => {
            await post("/api/members", Object.fromEntries(f));
            $("#modal").close();
            toast("Membership saved.");
            render();
          });
        }
      }),
  );
  for (const [attr, handler] of Object.entries({
    validate: async (id) => {
      await post(`/api/providers/${id}/validate`);
      toast("Connection validated. Models discovered.");
    },
    disable: async (id) => {
      if (
        !confirm(
          "Disable this provider, erase its credential, and revoke its scoped keys?",
        )
      )
        return;
      await api("/api/providers/" + id, { method: "DELETE" });
      toast("Provider disabled.");
    },
    revoke: async (id) => {
      if (!confirm("Revoke this key immediately?")) return;
      await api("/api/keys/" + id, { method: "DELETE" });
      toast("Key revoked.");
    },
    rotate: async (id) => {
      if (
        !confirm(
          "Rotate this key? The old secret will immediately stop working.",
        )
      )
        return;
      const k = await post("/api/keys/" + id + "/rotate");
      showSecret(k);
    },
    "remove-member": async (id) => {
      if (
        !confirm(
          "Remove member and revoke their keys and sessions in this organization?",
        )
      )
        return;
      await api("/api/members/" + id, { method: "DELETE" });
      toast("Member removed.");
    },
    switch: async (id) => {
      await post("/api/organizations/" + id + "/switch");
      user = await api("/api/auth/me");
      toast("Workspace switched.");
    },
  }))
    document.querySelectorAll("[data-" + attr + "]").forEach(
      (b) =>
        (b.onclick = async () => {
          b.disabled = true;
          try {
            await handler(b.getAttribute("data-" + attr));
            await render();
          } catch (err) {
            toast(err.message);
            b.disabled = false;
          }
        }),
    );
  if ($("#settingsform"))
    submitForm($("#settingsform"), async (f) => {
      await api("/api/settings", {
        method: "PUT",
        body: JSON.stringify(Object.fromEntries(f)),
      });
      user = await api("/api/auth/me");
      toast("Branding saved.");
      render();
    });
  if ($("#playform")) submitForm($("#playform"), sendChat);
  if ($("#period"))
    $("#period").onchange = async (ev) => {
      try {
        const u = await api("/api/usage?days=" + ev.target.value);
        dataCache.usage = u;
        $("#analytics-body").innerHTML = analyticsBody(u, dataCache.providers);
      } catch (err) {
        toast(err.message);
      }
    };
}
async function sendChat(f) {
  const output = $("#output"),
    raw = $("#raw-output"),
    meta = $("#response-meta");
  output.textContent = "";
  raw.textContent = "";
  meta.textContent = "Request in progress…";
  const start = performance.now();
  const messages = [];
  if (f.get("system"))
    messages.push({ role: "system", content: f.get("system") });
  messages.push({ role: "user", content: f.get("message") });
  const payload = { model: f.get("model"), messages, stream: f.has("stream") };
  try {
    const response = await fetch("/v1/chat/completions", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: "Bearer " + f.get("gatewaykey"),
      },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      const err = await response.json();
      throw new Error(err.error?.message || "Request failed.");
    }
    if (!payload.stream) {
      const result = await response.json();
      output.textContent = result.choices?.[0]?.message?.content || "";
      raw.textContent = JSON.stringify(result, null, 2);
    } else {
      const reader = response.body.getReader(),
        decoder = new TextDecoder();
      let buffer = "";
      let doneMarker = false;
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parsed = parseSSE(buffer);
        buffer = parsed.remainder;
        for (const event of parsed.events) {
          if (event === null) {
            doneMarker = true;
            continue;
          }
          if (event.error) {
            await reader.cancel();
            throw new Error(event.error.message);
          }
          output.textContent += event.choices?.[0]?.delta?.content || "";
          raw.textContent += JSON.stringify(event) + "\n";
        }
      }
      if (!doneMarker) throw new Error("Stream ended unexpectedly.");
    }
    meta.textContent = `Completed · ${Math.round(performance.now() - start)} ms · ${response.headers.get("x-request-id")?.slice(0, 13)}`;
  } catch (err) {
    meta.textContent = "Request failed";
    output.textContent = err.message;
    throw err;
  }
}
window.addEventListener("hashchange", render);
(async () => {
  try {
    user = await api("/api/auth/me");
    csrf = user.csrf;
  } catch {}
  await render();
})();
