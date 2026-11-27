(function () {
  "use strict";

  if (typeof window === "undefined" || typeof document === "undefined") {
    return;
  }

  var ROOT_ID = "supportgpt-widget-root";
  if (document.getElementById(ROOT_ID)) {
    return;
  }

  function findScriptElement() {
    if (document.currentScript && document.currentScript.getAttribute("data-widget-id")) {
      return document.currentScript;
    }
    return document.querySelector("script[data-widget-id]");
  }

  var scriptEl = findScriptElement();
  if (!scriptEl) {
    return;
  }

  var widgetId = (scriptEl.getAttribute("data-widget-id") || "").trim();
  if (!widgetId) {
    return;
  }

  function sanitizeOrigin(rawUrl, fallbackOrigin) {
    try {
      var parsed = new URL((rawUrl || "").trim(), window.location.href);
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        return parsed.origin;
      }
    } catch (_) {
      // Ignore malformed origin overrides cleanly
    }
    return fallbackOrigin;
  }

  function sanitizeHexColor(rawColor, fallback) {
    if (typeof rawColor === "string" && /^#[0-9a-fA-F]{6}$/.test(rawColor.trim())) {
      return rawColor.trim();
    }
    return fallback;
  }

  var fallbackScriptOrigin = window.location.origin;
  if (scriptEl.src) {
    fallbackScriptOrigin = sanitizeOrigin(scriptEl.src, fallbackScriptOrigin);
  }
  var appOrigin = sanitizeOrigin(scriptEl.getAttribute("data-app-origin"), fallbackScriptOrigin);
  var apiBase = (
    sanitizeOrigin(scriptEl.getAttribute("data-api-base"), appOrigin) || appOrigin
  ).replace(/\/$/, "");
  var defaultPosition =
    scriptEl.getAttribute("data-position") === "bottom_left" ? "bottom_left" : "bottom_right";
  var defaultColor = sanitizeHexColor(scriptEl.getAttribute("data-primary-color"), "#1B5E4A");

  var state = {
    open: false,
    destroyed: false,
    position: defaultPosition,
    primaryColor: defaultColor,
    brandName: "Support",
    iframeLoaded: false,
  };

  function createShadowWidget(config) {
    if (state.destroyed) {
      return;
    }

    state.position = config.launcher_position === "bottom_left" ? "bottom_left" : "bottom_right";
    state.primaryColor = sanitizeHexColor(config.primary_color, defaultColor);
    state.brandName = config.brand_name || config.display_name || "Support";

    var host = document.createElement("div");
    host.id = ROOT_ID;
    host.setAttribute("data-supportgpt-widget", widgetId);
    document.body.appendChild(host);

    var shadow = host.attachShadow({ mode: "open" });

    var style = document.createElement("style");
    style.textContent =
      ":host { all: initial; font-family: system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }\n" +
      ".sg-container { position: fixed; bottom: 20px; z-index: 2147483000; display: flex; flex-direction: column; align-items: " +
      (state.position === "bottom_left" ? "flex-start" : "flex-end") +
      "; " +
      (state.position === "bottom_left" ? "left: 20px;" : "right: 20px;") +
      " }\n" +
      ".sg-frame-wrap { width: 392px; height: 610px; max-width: calc(100vw - 24px); max-height: calc(100vh - 96px); margin-bottom: 12px; border-radius: 16px; overflow: hidden; box-shadow: 0 22px 55px rgba(15, 23, 42, 0.24), 0 0 0 1px rgba(15, 23, 42, 0.08); background: #ffffff; display: none; transition: opacity 0.18s ease, transform 0.18s ease; }\n" +
      ".sg-frame-wrap.is-open { display: block; }\n" +
      ".sg-frame { width: 100%; height: 100%; border: 0; display: block; background: transparent; }\n" +
      ".sg-launcher { width: 56px; height: 56px; border-radius: 9999px; border: 0; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; color: #ffffff; box-shadow: 0 12px 30px rgba(15, 23, 42, 0.26); transition: transform 0.16s ease, box-shadow 0.16s ease; }\n" +
      ".sg-launcher:hover { transform: translateY(-2px); box-shadow: 0 16px 36px rgba(15, 23, 42, 0.32); }\n" +
      ".sg-launcher:focus-visible { outline: 3px solid #0f172a; outline-offset: 2px; }\n" +
      "@media (max-width: 640px) {\n" +
      "  .sg-container { right: 14px; left: auto; bottom: 14px; }\n" +
      (state.position === "bottom_left" ? "  .sg-container { left: 14px; right: auto; }\n" : "") +
      "  .sg-frame-wrap.is-open { position: fixed; inset: 0; width: 100vw; height: 100dvh; max-width: 100vw; max-height: 100dvh; margin: 0; border-radius: 0; z-index: 2147483001; }\n" +
      "}";

    var container = document.createElement("div");
    container.className = "sg-container";

    var frameWrap = document.createElement("div");
    frameWrap.className = "sg-frame-wrap";

    var iframe = document.createElement("iframe");
    iframe.className = "sg-frame";
    iframe.title = state.brandName + " Customer Support";
    iframe.setAttribute("allow", "clipboard-write");

    var launcher = document.createElement("button");
    launcher.type = "button";
    launcher.className = "sg-launcher";
    launcher.style.backgroundColor = state.primaryColor;
    launcher.setAttribute("aria-label", "Open " + state.brandName + " support chat");
    launcher.setAttribute("aria-expanded", "false");

    var chatSvg =
      '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path></svg>';
    var closeSvg =
      '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>';
    launcher.innerHTML = chatSvg;

    function buildIframeSrc() {
      var target = new URL("/widget", appOrigin);
      target.searchParams.set("widgetId", widgetId);
      target.searchParams.set("hostOrigin", window.location.origin);
      return target.toString();
    }

    function setOpen(nextOpen) {
      state.open = Boolean(nextOpen);
      if (state.open) {
        if (!state.iframeLoaded) {
          iframe.src = buildIframeSrc();
          state.iframeLoaded = true;
        }
        frameWrap.classList.add("is-open");
        launcher.innerHTML = closeSvg;
        launcher.setAttribute("aria-expanded", "true");
        launcher.setAttribute("aria-label", "Close " + state.brandName + " support chat");
      } else {
        frameWrap.classList.remove("is-open");
        launcher.innerHTML = chatSvg;
        launcher.setAttribute("aria-expanded", "false");
        launcher.setAttribute("aria-label", "Open " + state.brandName + " support chat");
      }
    }

    launcher.addEventListener("click", function () {
      setOpen(!state.open);
    });

    function onWindowMessage(event) {
      if (event.origin !== appOrigin || event.source !== iframe.contentWindow) {
        return;
      }
      var data = event.data;
      if (!data || typeof data !== "object") {
        return;
      }
      if (data.type === "supportgpt:close") {
        setOpen(false);
      } else if (data.type === "supportgpt:open") {
        setOpen(true);
      } else if (data.type === "supportgpt:resize" && typeof data.height === "number") {
        var clamped = Math.max(420, Math.min(680, data.height));
        if (window.innerWidth > 640) {
          frameWrap.style.height = clamped + "px";
        }
      }
    }

    window.addEventListener("message", onWindowMessage);

    frameWrap.appendChild(iframe);
    container.appendChild(frameWrap);
    container.appendChild(launcher);
    shadow.appendChild(style);
    shadow.appendChild(container);

    window.SupportGPTWidget = {
      open: function () {
        setOpen(true);
      },
      close: function () {
        setOpen(false);
      },
      toggle: function () {
        setOpen(!state.open);
      },
      destroy: function () {
        state.destroyed = true;
        window.removeEventListener("message", onWindowMessage);
        if (host.parentNode) {
          host.parentNode.removeChild(host);
        }
      },
    };
  }

  function bootstrap() {
    var hostOrigin = window.location.origin;
    if (!hostOrigin || hostOrigin === "null") {
      return;
    }
    var url =
      apiBase +
      "/api/v1/widget/bootstrap/" +
      encodeURIComponent(widgetId) +
      "?origin=" +
      encodeURIComponent(hostOrigin);

    fetch(url, { method: "GET", credentials: "omit", headers: { Accept: "application/json" } })
      .then(function (resp) {
        if (!resp.ok) {
          return null;
        }
        return resp.json();
      })
      .then(function (cfg) {
        if (!cfg || !cfg.enabled) {
          return;
        }
        createShadowWidget(cfg);
      })
      .catch(function () {
        // Silent failure protects host website stability when SupportGPT API is unreachable
      });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootstrap, { once: true });
  } else {
    bootstrap();
  }
})();
