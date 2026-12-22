"use strict";

(() => {
  if (window.top !== window) return;

  let timer = 0;
  let lastKey = "";

  function parseComputedColor(value) {
    const match = value && value.match(/^rgba?\((.+)\)$/i);
    if (!match) return null;
    const parts = match[1].replace(/\s*\/\s*/, ",").split(/[, ]+/).filter(Boolean);
    if (parts.length < 3) return null;
    const rgb = parts.slice(0, 3).map(Number);
    const alpha = parts.length > 3 ? Number(parts[3]) : 1;
    if (rgb.some(Number.isNaN) || Number.isNaN(alpha)) return null;
    return {
      r: Math.max(0, Math.min(255, rgb[0])),
      g: Math.max(0, Math.min(255, rgb[1])),
      b: Math.max(0, Math.min(255, rgb[2])),
      a: Math.max(0, Math.min(1, alpha))
    };
  }

  function parseCssColor(value) {
    if (!value || !window.CSS || !CSS.supports("color", value)) return null;
    const probe = document.createElement("span");
    probe.style.color = value;
    probe.style.display = "none";
    (document.documentElement || document).appendChild(probe);
    const parsed = parseComputedColor(getComputedStyle(probe).color);
    probe.remove();
    return parsed;
  }

  function composite(foreground, background) {
    const alpha = foreground.a + background.a * (1 - foreground.a);
    if (alpha <= 0) return { r: 255, g: 255, b: 255, a: 0 };
    return {
      r: (foreground.r * foreground.a + background.r * background.a * (1 - foreground.a)) / alpha,
      g: (foreground.g * foreground.a + background.g * background.a * (1 - foreground.a)) / alpha,
      b: (foreground.b * foreground.a + background.b * background.a * (1 - foreground.a)) / alpha,
      a: alpha
    };
  }

  function themeColor() {
    const metas = document.querySelectorAll('meta[name="theme-color" i]');
    for (const meta of metas) {
      const media = meta.getAttribute("media");
      if (media && !matchMedia(media).matches) continue;
      const color = parseCssColor(meta.getAttribute("content"));
      if (color && color.a > 0.98) return color;
    }
    return null;
  }

  function bottomBackground() {
    const x = Math.max(0, Math.min(window.innerWidth - 1, Math.floor(window.innerWidth / 2)));
    const y = Math.max(0, window.innerHeight - 1);
    const target = document.elementFromPoint(x, y) || document.body || document.documentElement;
    const chain = [];
    for (let node = target; node && node.nodeType === 1; node = node.parentElement) {
      chain.push(node);
    }

    let result = { r: 255, g: 255, b: 255, a: 1 };
    for (let index = chain.length - 1; index >= 0; index--) {
      const style = getComputedStyle(chain[index]);
      const background = parseComputedColor(style.backgroundColor);
      if (background && background.a > 0) result = composite(background, result);
    }
    return result;
  }

  function toHex(color) {
    const channel = value => Math.round(value).toString(16).padStart(2, "0");
    return "#" + channel(color.r) + channel(color.g) + channel(color.b);
  }

  function sample() {
    if (!document.documentElement || !document.body || document.visibilityState === "hidden") return;
    const color = themeColor() || bottomBackground();
    const url = location.href;
    const hex = toHex(color);
    const key = url + "|" + hex;
    if (key === lastKey) return;
    lastKey = key;
    browser.runtime.sendMessage({
      type: "ella-page-color",
      url,
      color: hex
    }).catch(() => {
      if (lastKey === key) lastKey = "";
    });
  }

  function schedule() {
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => {
      timer = 0;
      requestAnimationFrame(sample);
    }, 100);
  }

  function installObservers() {
    if (!document.documentElement) return;
    const observer = new MutationObserver(schedule);
    observer.observe(document.documentElement, {
      subtree: true,
      childList: true,
      attributes: true,
      attributeFilter: ["style", "class", "content", "media", "name", "hidden"]
    });
  }

  for (const method of ["pushState", "replaceState"]) {
    const original = history[method];
    history[method] = function () {
      const result = original.apply(this, arguments);
      schedule();
      return result;
    };
  }

  window.addEventListener("popstate", schedule);
  window.addEventListener("hashchange", schedule);
  window.addEventListener("pageshow", schedule);
  window.addEventListener("resize", schedule, { passive: true });
  window.addEventListener("scroll", schedule, { passive: true, capture: true });
  document.addEventListener("visibilitychange", schedule);
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", schedule);
  matchMedia("(prefers-color-scheme: light)").addEventListener("change", schedule);
  browser.runtime.onMessage.addListener(message => {
    if (message && message.type === "ella-refresh-page-color") schedule();
  });

  if (document.documentElement) installObservers();
  else document.addEventListener("DOMContentLoaded", installObservers, { once: true });
  document.addEventListener("DOMContentLoaded", schedule, { once: true });
  schedule();
  setTimeout(schedule, 500);
  setTimeout(schedule, 1500);
  setTimeout(schedule, 3000);
})();
