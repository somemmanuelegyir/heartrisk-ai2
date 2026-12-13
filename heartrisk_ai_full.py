#!/usr/bin/env python3
"""HeartRisk AI 0.1: the whole project in ONE file.

  1) pip install starlette uvicorn pydantic PyJWT
  2) python heartrisk_ai_full.py
  3) open http://localhost:8000

Running it creates a folder called heartrisk-ai next to where you run it, writes every file
into it (existing files are never overwritten), and starts the server.
Use --extract to write the files without starting. All source code is readable below.
The long block at the very end is only the pre-built web app, so Node is not required.

Educational use only. Content has NOT been reviewed by a medical professional.
"""
import base64, io, os, pathlib, subprocess, sys, zipfile

FILES = {}

# ==========================================================================================
# FILE: .env.example
# ==========================================================================================
FILES['.env.example'] = r'''# Set these as environment variables (this file is not loaded automatically).
HEARTRISK_SECRET=        # long random string; auto-generated in data/ if empty
ANTHROPIC_API_KEY=       # optional; without it the tutor returns lesson excerpts
HEARTRISK_LLM_MODEL=claude-haiku-5-5
HEARTRISK_DB=            # default data/heartrisk.db
HOST=127.0.0.1
PORT=8000
'''

# ==========================================================================================
# FILE: .gitignore
# ==========================================================================================
FILES['.gitignore'] = r'''data/
node_modules/
__pycache__/
.pytest_cache/
.env
'''

# ==========================================================================================
# FILE: apps/web/build.mjs
# ==========================================================================================
FILES['apps/web/build.mjs'] = r'''import { build } from "esbuild";
import { cpSync, mkdirSync } from "node:fs";
mkdirSync("dist", { recursive: true });
cpSync("public", "dist", { recursive: true });
await build({ entryPoints: ["src/main.tsx"], bundle: true, minify: true, outfile: "dist/app.js", jsx: "automatic",
  define: { "process.env.NODE_ENV": '"production"' }, logLevel: "info" });
await build({ entryPoints: ["src/styles.css"], outfile: "dist/app.css", minify: true });
'''

# ==========================================================================================
# FILE: apps/web/package.json
# ==========================================================================================
FILES['apps/web/package.json'] = r'''{ "name": "heartrisk-web", "private": true, "type": "module",
  "scripts": { "build": "node build.mjs" },
  "dependencies": { "react": "19.2.8", "react-dom": "19.2.8" },
  "devDependencies": { "esbuild": "0.28.2" } }
'''

# ==========================================================================================
# FILE: apps/web/public/icon.svg
# ==========================================================================================
FILES['apps/web/public/icon.svg'] = r'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" rx="20" fill="#0a1b3d"/><path d="M50 80C10 54 18 22 36 22c7 0 12 4 14 9 2-5 7-9 14-9 18 0 26 32-14 58z" fill="#22d3ee"/></svg>
'''

# ==========================================================================================
# FILE: apps/web/public/index.html
# ==========================================================================================
FILES['apps/web/public/index.html'] = r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>HeartRisk AI</title>
<meta name="description" content="Cardiovascular health education for students.">
<meta name="theme-color" content="#0a1b3d">
<link rel="manifest" href="/manifest.webmanifest"><link rel="icon" href="/icon.svg">
<link rel="stylesheet" href="/app.css">
</head>
<body><div id="root"></div><noscript>HeartRisk AI needs JavaScript.</noscript><script src="/app.js"></script></body>
</html>
'''

# ==========================================================================================
# FILE: apps/web/public/manifest.webmanifest
# ==========================================================================================
FILES['apps/web/public/manifest.webmanifest'] = r'''{"name":"HeartRisk AI","short_name":"HeartRisk","start_url":"/","display":"standalone","background_color":"#0a1b3d","theme_color":"#0a1b3d",
"icons":[{"src":"/icon-192.png","sizes":"192x192","type":"image/png"},{"src":"/icon-512.png","sizes":"512x512","type":"image/png"}]}
'''

# ==========================================================================================
# FILE: apps/web/public/sw.js
# ==========================================================================================
FILES['apps/web/public/sw.js'] = r'''// Offline reading: network first, fall back to cache. Only the app shell and public content are cached.
const CACHE = "hr-v1";
const SHELL = ["/", "/app.js", "/app.css", "/manifest.webmanifest", "/icon.svg"];
const PUBLIC = ["/api/v1/lessons", "/api/v1/diseases", "/api/v1/risks", "/api/v1/glossary"];
self.addEventListener("install", (e) => e.waitUntil(caches.open(CACHE).then((c) => c.addAll([...SHELL, ...PUBLIC])).then(() => self.skipWaiting())));
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  if (url.pathname.startsWith("/api/") && !PUBLIC.includes(url.pathname)) return;
  e.respondWith(fetch(e.request).then((r) => {
    if (r.ok) { const copy = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); }
    return r;
  }).catch(() => caches.match(e.request)));
});
'''

# ==========================================================================================
# FILE: apps/web/src/api.ts
# ==========================================================================================
FILES['apps/web/src/api.ts'] = r'''import { useEffect, useState } from "react";

export type Level = "beginner" | "intermediate" | "advanced";
export type User = { id: number; email: string; name: string; level: Level };

export const token = {
  get: () => { try { return localStorage.getItem("hr_token"); } catch { return null; } },
  set: (t: string | null) => { try { t ? localStorage.setItem("hr_token", t) : localStorage.removeItem("hr_token"); } catch { /* private mode */ } },
};

export const savedUser = {
  get: (): User | null => { try { return JSON.parse(localStorage.getItem("hr_user") || "null"); } catch { return null; } },
  set: (u: User | null) => { try { u ? localStorage.setItem("hr_user", JSON.stringify(u)) : localStorage.removeItem("hr_user"); } catch { /* ignore */ } },
};

export async function api<T = any>(path: string, method = "GET", body?: unknown): Promise<T> {
  const headers: Record<string, string> = { "content-type": "application/json" };
  const t = token.get();
  if (t) headers.authorization = `Bearer ${t}`;
  let res: Response;
  try {
    res = await fetch(`/api/v1${path}`, { method, headers, body: body ? JSON.stringify(body) : undefined });
  } catch {
    throw new Error("You appear to be offline.");
  }
  const json = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && t) { token.set(null); location.hash = "#/login"; location.reload(); }
    throw new Error(json.error || `Request failed (${res.status})`);
  }
  return json.data as T;
}

export function useApi<T = any>(path: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [n, setN] = useState(0);
  useEffect(() => {
    let live = true;
    setError("");
    api<T>(path).then((d) => live && setData(d), (e) => live && setError(e.message));
    return () => { live = false; };
  }, [path, n]);
  return { data, error, reload: () => setN((x) => x + 1) };
}
'''

# ==========================================================================================
# FILE: apps/web/src/heart3d.tsx
# ==========================================================================================
FILES['apps/web/src/heart3d.tsx'] = r'''// A small software 3D renderer on a 2D canvas (no external 3D library).
// The geometry is a SIMPLIFIED educational model, not an anatomically exact heart.
import React, { useEffect, useRef, useState } from "react";

type V = [number, number, number];
type Layer = "chambers" | "vessels" | "valves" | "coronaries";
type Part = { id: string; name: string; layer: Layer; color: string; info: string; faces: V[][]; centre: V };

const RED = "#c2384a", BLUE = "#2f5fb3", GOLD = "#e0a431", PALE = "#d9e4ef";
const add = (a: V, b: V): V => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const sub = (a: V, b: V): V => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const mul = (a: V, s: number): V => [a[0] * s, a[1] * s, a[2] * s];
const cross = (a: V, b: V): V => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a: V): V => mul(a, 1 / (Math.hypot(...a) || 1));

function ellipsoid(c: V, r: V, n = 12): V[][] {
  const p = (i: number, j: number): V => {
    const t = (i / n) * Math.PI, f = (j / (n * 1.5)) * Math.PI * 2;
    return add(c, [r[0] * Math.sin(t) * Math.cos(f), r[1] * Math.cos(t), r[2] * Math.sin(t) * Math.sin(f)]);
  };
  const out: V[][] = [];
  for (let i = 0; i < n; i++) for (let j = 0; j < n * 1.5; j++) out.push([p(i, j), p(i + 1, j), p(i + 1, j + 1), p(i, j + 1)]);
  return out;
}

export function spline(pts: V[], t: number): V {
  const s = Math.min(t, 0.9999) * (pts.length - 1), i = Math.floor(s), u = s - i;
  const p0 = pts[Math.max(i - 1, 0)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(i + 2, pts.length - 1)];
  return [0, 1, 2].map((k) => 0.5 * (2 * p1[k] + (p2[k] - p0[k]) * u + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * u * u
    + (3 * p1[k] - p0[k] - 3 * p2[k] + p3[k]) * u ** 3)) as V;
}

function tube(pts: V[], radius: number, seg = 18, sides = 8): V[][] {
  const rings: V[][] = [];
  for (let i = 0; i <= seg; i++) {
    const t = i / seg, p = spline(pts, t);
    const d = norm(sub(spline(pts, Math.min(t + 0.02, 1)), spline(pts, Math.max(t - 0.02, 0))));
    const u = norm(cross(d, Math.abs(d[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0])), w = cross(d, u);
    rings.push(Array.from({ length: sides }, (_, j) => {
      const a = (j / sides) * Math.PI * 2;
      return add(p, add(mul(u, radius * Math.cos(a)), mul(w, radius * Math.sin(a))));
    }));
  }
  const out: V[][] = [];
  for (let i = 0; i < seg; i++) for (let j = 0; j < sides; j++)
    out.push([rings[i][j], rings[i + 1][j], rings[i + 1][(j + 1) % sides], rings[i][(j + 1) % sides]]);
  return out;
}

function part(id: string, name: string, layer: Layer, color: string, info: string, faces: V[][]): Part {
  const all = faces.flat();
  return { id, name, layer, color, info, faces, centre: mul(all.reduce(add, [0, 0, 0] as V), 1 / all.length) };
}

// Viewer's left is the heart's right side (anatomical view from the front). y is up.
const PARTS: Part[] = [
  part("ra", "Right atrium", "chambers", BLUE, "Receives oxygen-poor blood from the venae cavae.", ellipsoid([-0.65, 0.35, 0], [0.45, 0.5, 0.45])),
  part("rv", "Right ventricle", "chambers", "#3d74cc", "Pumps blood to the lungs.", ellipsoid([-0.3, -0.45, 0.25], [0.52, 0.72, 0.42])),
  part("la", "Left atrium", "chambers", "#d85a68", "Receives oxygen-rich blood from the pulmonary veins. It sits towards the back.", ellipsoid([0.4, 0.4, -0.35], [0.46, 0.4, 0.42])),
  part("lv", "Left ventricle", "chambers", RED, "Thick-walled chamber that pumps blood to the body. It forms the apex.", ellipsoid([0.36, -0.52, -0.05], [0.55, 0.88, 0.5])),
  part("aorta", "Aorta", "vessels", RED, "Carries oxygen-rich blood from the left ventricle to the body.", tube([[0.1, 0.05, -0.05], [-0.05, 0.9, 0], [0.15, 1.45, -0.1], [0.65, 1.3, -0.45], [0.65, 0.4, -0.75], [0.6, -0.9, -0.8]], 0.17, 30)),
  part("pa", "Pulmonary arteries", "vessels", BLUE, "Carry oxygen-poor blood from the right ventricle to the lungs.", [...tube([[-0.15, -0.05, 0.45], [0.05, 0.6, 0.45], [0.2, 0.95, 0.15]], 0.17), ...tube([[0.2, 0.95, 0.15], [0.75, 1.0, -0.1], [1.25, 0.95, -0.3]], 0.11), ...tube([[0.2, 0.95, 0.15], [-0.3, 0.85, -0.4], [-1.2, 0.85, -0.45]], 0.11)]),
  part("pv", "Pulmonary veins", "vessels", "#e2707c", "Return oxygen-rich blood from the lungs to the left atrium.", [...tube([[1.35, 0.6, -0.5], [0.95, 0.5, -0.45], [0.6, 0.45, -0.4]], 0.09), ...tube([[1.35, 0.2, -0.5], [0.95, 0.25, -0.45], [0.6, 0.35, -0.4]], 0.09), ...tube([[-0.45, 0.5, -0.9], [0, 0.45, -0.75], [0.35, 0.4, -0.5]], 0.09)]),
  part("svc", "Superior vena cava", "vessels", BLUE, "Drains blood from the head and arms.", tube([[-0.75, 1.55, -0.05], [-0.72, 1.0, -0.05], [-0.65, 0.5, 0]], 0.15)),
  part("ivc", "Inferior vena cava", "vessels", BLUE, "Drains blood from the lower body.", tube([[-0.78, -1.4, -0.3], [-0.75, -0.5, -0.2], [-0.65, 0.2, 0]], 0.15)),
  part("tri", "Tricuspid valve", "valves", PALE, "Between the right atrium and right ventricle.", tube([[-0.55, -0.02, 0.2], [-0.45, -0.14, 0.23]], 0.24, 3, 14)),
  part("mit", "Mitral valve", "valves", PALE, "Between the left atrium and left ventricle.", tube([[0.42, 0.06, -0.24], [0.4, -0.06, -0.2]], 0.23, 3, 14)),
  part("pul", "Pulmonary valve", "valves", PALE, "Exit of the right ventricle into the pulmonary trunk.", tube([[-0.09, 0.12, 0.47], [-0.04, 0.24, 0.47]], 0.2, 3, 12)),
  part("aov", "Aortic valve", "valves", PALE, "Exit of the left ventricle into the aorta.", tube([[0.07, 0.18, -0.04], [0.03, 0.32, -0.03]], 0.2, 3, 12)),
  part("rca", "Right coronary artery", "coronaries", GOLD, "Supplies much of the right heart.", tube([[0.02, 0.35, 0.2], [-0.5, 0.05, 0.6], [-0.72, -0.4, 0.55], [-0.5, -0.9, 0.45]], 0.045, 24, 6)),
  part("lad", "Left anterior descending artery", "coronaries", GOLD, "Runs down the front between the ventricles; a branch of the left coronary artery.", tube([[0.12, 0.3, 0.2], [0.2, 0, 0.62], [0.24, -0.55, 0.56], [0.36, -1.3, 0.25]], 0.045, 24, 6)),
  part("lcx", "Circumflex artery", "coronaries", GOLD, "Branch of the left coronary artery that wraps to the back.", tube([[0.12, 0.3, 0.2], [0.65, 0.1, 0.28], [0.93, -0.1, -0.1], [0.65, -0.3, -0.5]], 0.045, 24, 6)),
];

const FLOW: { color: string; path: V[] }[] = [
  { color: "#7fb0ff", path: [[-0.75, 1.55, -0.05], [-0.65, 0.4, 0], [-0.4, -0.5, 0.25], [-0.15, -0.05, 0.45], [0.2, 0.95, 0.15], [1.25, 0.95, -0.3]] },
  { color: "#ff8d98", path: [[1.35, 0.4, -0.5], [0.4, 0.4, -0.35], [0.36, -0.6, -0.05], [0.1, 0.05, -0.05], [0.15, 1.45, -0.1], [0.65, 0.4, -0.75], [0.6, -0.9, -0.8]] },
];

const LAYERS: Layer[] = ["chambers", "vessels", "valves", "coronaries"];

export function HeartExplorer() {
  const ref = useRef<HTMLCanvasElement>(null);
  const [sel, setSel] = useState<string>("lv");
  const [layers, setLayers] = useState<Record<Layer, boolean>>({ chambers: true, vessels: true, valves: true, coronaries: true });
  const [see, setSee] = useState(false);
  const [flow, setFlow] = useState(false);
  const [labels, setLabels] = useState(false);
  const [supported, setSupported] = useState(true);
  const view = useRef({ yaw: 0, pitch: 0, zoom: 1, x: 0, y: 0 });
  const hits = useRef<{ id: string; pts: number[][] }[]>([]);
  const opts = useRef({ sel, layers, see, flow, labels });
  opts.current = { sel, layers, see, flow, labels };

  useEffect(() => {
    const canvas = ref.current!, ctx = canvas.getContext("2d");
    if (!ctx) { setSupported(false); return; }
    let raf = 0, last = "";
    const draw = (time: number) => {
      raf = requestAnimationFrame(draw);
      const o = opts.current, v = view.current, W = canvas.clientWidth, H = canvas.clientHeight;
      const key = JSON.stringify([o, v, W, H]);
      if (key === last && !o.flow) return; // idle: save battery
      last = key;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      if (canvas.width !== W * dpr || canvas.height !== H * dpr) { canvas.width = W * dpr; canvas.height = H * dpr; }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, W, H);
      const cy = Math.cos(v.yaw), sy = Math.sin(v.yaw), cp = Math.cos(v.pitch), sp = Math.sin(v.pitch);
      const rot = ([x, y, z]: V): V => { const x1 = x * cy + z * sy, z1 = -x * sy + z * cy; return [x1, y * cp - z1 * sp, y * sp + z1 * cp]; };
      const scale = (Math.min(W, H) / 3.6) * v.zoom;
      const proj = (p: V) => { const k = 6 / (6 - p[2]); return [W / 2 + v.x + p[0] * scale * k, H / 2 + v.y - p[1] * scale * k]; };
      const polys: { z: number; pts: number[][]; fill: string; alpha: number; id: string }[] = [];
      for (const part of PARTS) {
        if (!o.layers[part.layer]) continue;
        for (const f of part.faces) {
          const r = f.map(rot);
          const n = norm(cross(sub(r[2], r[0]), sub(r[3], r[1])));
          const light = 0.45 + 0.55 * Math.abs(n[0] * 0.35 + n[1] * 0.45 + n[2] * 0.82);
          const rgb = [1, 3, 5].map((i) => parseInt(part.color.slice(i, i + 2), 16) * light + (part.id === o.sel ? 70 : 0));
          polys.push({ z: (r[0][2] + r[1][2] + r[2][2] + r[3][2]) / 4, pts: r.map(proj), id: part.id,
            fill: `rgb(${rgb.map((c) => Math.min(255, Math.round(c))).join(",")})`,
            alpha: o.see && part.layer === "chambers" && part.id !== o.sel ? 0.22 : 1 });
        }
      }
      polys.sort((a, b) => a.z - b.z);
      for (const p of polys) {
        ctx.globalAlpha = p.alpha;
        ctx.beginPath();
        p.pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
        ctx.closePath();
        ctx.fillStyle = ctx.strokeStyle = p.fill;
        ctx.fill();
        if (p.alpha === 1) ctx.stroke();
      }
      ctx.globalAlpha = 1;
      hits.current = polys;
      if (o.flow) for (const fl of FLOW) for (let i = 0; i < 10; i++) {
        const [x, y] = proj(rot(spline(fl.path, (time / 6000 + i / 10) % 1)));
        ctx.beginPath(); ctx.arc(x, y, 5, 0, 7); ctx.fillStyle = fl.color; ctx.fill();
        ctx.strokeStyle = "#fff"; ctx.stroke();
      }
      ctx.font = "12px system-ui, sans-serif";
      for (const part of PARTS) {
        if (!o.layers[part.layer] || !(o.labels || part.id === o.sel)) continue;
        const [x, y] = proj(rot(part.centre)), w = ctx.measureText(part.name).width;
        ctx.fillStyle = "rgba(6,20,45,.88)"; ctx.fillRect(x - w / 2 - 5, y - 10, w + 10, 19);
        ctx.fillStyle = part.id === o.sel ? "#22d3ee" : "#fff"; ctx.fillText(part.name, x - w / 2, y + 4);
      }
    };
    raf = requestAnimationFrame(draw);

    const pointers = new Map<number, PointerEvent>();
    let moved = 0;
    const down = (e: PointerEvent) => { canvas.setPointerCapture(e.pointerId); pointers.set(e.pointerId, e); if (pointers.size === 1) moved = 0; };
    const move = (e: PointerEvent) => {
      const prev = pointers.get(e.pointerId);
      if (!prev) return;
      const v = view.current, dx = e.clientX - prev.clientX, dy = e.clientY - prev.clientY;
      moved += Math.abs(dx) + Math.abs(dy);
      if (pointers.size === 2) { // pinch to zoom, two fingers to pan
        const other = [...pointers.values()].find((p) => p.pointerId !== e.pointerId)!;
        const before = Math.hypot(prev.clientX - other.clientX, prev.clientY - other.clientY);
        const after = Math.hypot(e.clientX - other.clientX, e.clientY - other.clientY);
        v.zoom = Math.min(3, Math.max(0.5, v.zoom * (after / (before || 1))));
        v.x += dx / 2; v.y += dy / 2; moved += 10;
      } else if (e.shiftKey) { v.x += dx; v.y += dy; }
      else { v.yaw += dx * 0.01; v.pitch = Math.max(-1.4, Math.min(1.4, v.pitch + dy * 0.01)); }
      pointers.set(e.pointerId, e);
    };
    const inside = (x: number, y: number, pts: number[][]) => pts.reduce((c, [xi, yi], i) => {
      const [xj, yj] = pts[(i + pts.length - 1) % pts.length];
      return yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi ? !c : c;
    }, false);
    const up = (e: PointerEvent) => {
      pointers.delete(e.pointerId);
      if (moved > 6 || pointers.size) return;
      const b = canvas.getBoundingClientRect();
      for (let i = hits.current.length - 1; i >= 0; i--)
        if (inside(e.clientX - b.left, e.clientY - b.top, hits.current[i].pts)) { setSel(hits.current[i].id); return; }
    };
    const cancel = (e: PointerEvent) => pointers.delete(e.pointerId);
    const wheel = (e: WheelEvent) => { e.preventDefault(); view.current.zoom = Math.min(3, Math.max(0.5, view.current.zoom * Math.exp(-e.deltaY * 0.001))); };
    canvas.addEventListener("pointerdown", down); canvas.addEventListener("pointermove", move);
    canvas.addEventListener("pointerup", up); canvas.addEventListener("pointercancel", cancel);
    canvas.addEventListener("wheel", wheel, { passive: false });
    return () => {
      cancelAnimationFrame(raf);
      canvas.removeEventListener("pointerdown", down); canvas.removeEventListener("pointermove", move);
      canvas.removeEventListener("pointerup", up); canvas.removeEventListener("pointercancel", cancel);
      canvas.removeEventListener("wheel", wheel);
    };
  }, []);

  const cur = PARTS.find((p) => p.id === sel)!;
  const step = (d: number) => setSel(PARTS[(PARTS.indexOf(cur) + d + PARTS.length) % PARTS.length].id);
  const turn = (dyaw: number, zoom = 1) => { view.current.yaw += dyaw; view.current.zoom = Math.min(3, Math.max(0.5, view.current.zoom * zoom)); };
  return (
    <div>
      <p className="notice">Simplified educational model, not an exact anatomical reproduction. Drag to rotate, pinch or scroll to zoom, two fingers or Shift+drag to pan, tap a structure to select it.</p>
      {supported
        ? <canvas ref={ref} className="heart" tabIndex={0} aria-label={`3D heart model. Selected: ${cur.name}. Arrow keys rotate.`}
            onKeyDown={(e) => { const k = e.key; if (k === "ArrowLeft") turn(-0.2); if (k === "ArrowRight") turn(0.2); if (k === "+" || k === "=") turn(0, 1.15); if (k === "-") turn(0, 0.87); }} />
        : <p className="error">3D drawing is not available on this device. Use the structure list below.</p>}
      <div className="row">
        <button onClick={() => turn(-0.4)}>Rotate left</button><button onClick={() => turn(0.4)}>Rotate right</button>
        <button onClick={() => turn(0, 1.2)}>Zoom in</button><button onClick={() => turn(0, 0.83)}>Zoom out</button>
        <button onClick={() => Object.assign(view.current, { yaw: 0, pitch: 0, zoom: 1, x: 0, y: 0 })}>Reset</button>
      </div>
      <div className="row">
        {LAYERS.map((l) => <label key={l} className="inline"><input type="checkbox" checked={layers[l]} onChange={() => setLayers({ ...layers, [l]: !layers[l] })} /> {l}</label>)}
        <label className="inline"><input type="checkbox" checked={see} onChange={() => setSee(!see)} /> see inside</label>
        <label className="inline"><input type="checkbox" checked={flow} onChange={() => setFlow(!flow)} /> blood flow</label>
        <label className="inline"><input type="checkbox" checked={labels} onChange={() => setLabels(!labels)} /> all labels</label>
      </div>
      <div className="card" aria-live="polite">
        <h3>{cur.name}</h3><p>{cur.info}</p>
        <div className="row"><button onClick={() => step(-1)}>Previous</button><span>Guided tour {PARTS.indexOf(cur) + 1} / {PARTS.length}</span><button onClick={() => step(1)}>Next</button></div>
      </div>
      <label>Jump to structure <select value={sel} onChange={(e) => setSel(e.target.value)}>{PARTS.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
    </div>
  );
}
'''

# ==========================================================================================
# FILE: apps/web/src/lab.tsx
# ==========================================================================================
FILES['apps/web/src/lab.tsx'] = r'''import React, { useEffect, useState } from "react";
import { api, useApi } from "./api";
import { Card, ErrorBox, Notice } from "./ui";
import { Quiz } from "./quiz";
import { HeartExplorer } from "./heart3d";

const Slider = ({ label, value, min, max, unit, onChange }: { label: string; value: number; min: number; max: number; unit: string; onChange: (n: number) => void }) =>
  <label className="slider">{label}: <b>{value} {unit}</b><input type="range" min={min} max={max} value={value} onChange={(e) => onChange(Number(e.target.value))} /></label>;

function useClock(running: boolean) {
  const [t, setT] = useState(0);
  useEffect(() => {
    if (!running) return;
    let id = 0, last = performance.now();
    const tick = (now: number) => { const dt = Math.max(0, now - last) / 1000; last = Math.max(last, now); setT((x) => x + dt); id = requestAnimationFrame(tick); };
    id = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(id);
  }, [running]);
  return [t, () => setT(0)] as const;
}

const STEPS = [
  ["Venae cavae", "Oxygen-poor blood returns from the body.", 40, 40], ["Right atrium", "It collects in the right atrium, then passes the tricuspid valve.", 130, 105],
  ["Right ventricle", "The right ventricle pumps it through the pulmonary valve.", 130, 185], ["Lungs", "In lung capillaries it gains oxygen and loses carbon dioxide.", 210, 40],
  ["Left atrium", "Oxygen-rich blood returns by the pulmonary veins.", 290, 105], ["Left ventricle", "It passes the mitral valve; the left ventricle pumps through the aortic valve.", 290, 185],
  ["Body", "Systemic capillaries deliver oxygen to tissues.", 210, 260],
] as const;

export function Circulation() {
  const [play, setPlay] = useState(true);
  const [t, reset] = useClock(play);
  const [offset, setOffset] = useState(0);
  const pos = (t / 2 + offset) % STEPS.length;
  const cur = STEPS[Math.floor(pos)];
  const path = [...STEPS.slice(1), STEPS[0]];
  const move = (d: number) => { setPlay(false); reset(); setOffset((Math.floor(pos) + d + STEPS.length) % STEPS.length); };
  return (
    <div>
      <svg viewBox="0 0 420 300" role="img" aria-label="Circulation loop diagram (schematic)">
        {STEPS.map((s, i) => <line key={i} x1={s[2]} y1={s[3]} x2={path[i][2]} y2={path[i][3]} stroke={i >= 3 && i < 6 ? "#c2384a" : "#2f5fb3"} strokeWidth="9" />)}
        {STEPS.map((s, i) => <g key={s[0]}><rect x={s[2] - 52} y={s[3] - 16} width="104" height="32" rx="8" className={s === cur ? "node active" : "node"} />
          <text x={s[2]} y={s[3] + 4} textAnchor="middle" fontSize="12">{i + 1}. {s[0]}</text></g>)}
        {[0, 1, 2, 3, 4, 5].map((k) => {
          const p = (pos + (k * STEPS.length) / 6) % STEPS.length, i = Math.floor(p), u = p - i;
          return <circle key={k} r="7" stroke="#fff" strokeWidth="2" fill={i >= 3 && i < 6 ? "#e2485c" : "#3d74cc"}
            cx={STEPS[i][2] + (path[i][2] - STEPS[i][2]) * u} cy={STEPS[i][3] + (path[i][3] - STEPS[i][3]) * u} />;
        })}
      </svg>
      <p>Blue: oxygen-poor. Red: oxygen-rich. Steps 3 to 5 are the pulmonary circuit; 6 to 1 the systemic circuit.</p>
      <div className="row">
        <button onClick={() => setPlay(!play)}>{play ? "Pause" : "Play"}</button><button onClick={() => move(-1)}>Back</button>
        <button onClick={() => move(1)}>Step</button><button onClick={() => { reset(); setOffset(0); setPlay(true); }}>Restart</button>
      </div>
      <Card><h3>{cur[0]}</h3><p>{cur[1]}</p></Card>
    </div>
  );
}

type Rhythm = "normal" | "slow" | "fast" | "irregular";
const RHYTHMS: Record<Rhythm, { name: string; note: string }> = {
  normal: { name: "Normal sinus rhythm", note: "Regular, a P wave before every QRS, 60 to 100 bpm." },
  slow: { name: "Sinus bradycardia", note: "Normal shape and regular, but below 60 bpm." },
  fast: { name: "Sinus tachycardia", note: "Normal shape and regular, but above 100 bpm." },
  irregular: { name: "Atrial fibrillation (example)", note: "Irregularly irregular beats with no distinct P waves and a wavy baseline." },
};
const bump = (x: number, c: number, w: number, h: number) => h * Math.exp(-(((x - c) / w) ** 2));
export function ecgSamples(bpm: number, irregular: boolean, seconds = 6): number[] {
  const beats: number[] = [];
  const gaps = [1, 0.7, 1.35, 0.85, 1.2, 0.65, 1.1, 0.95];
  for (let t = 0.3, i = 0; t < seconds + 1; i++) { beats.push(t); t += (60 / bpm) * (irregular ? gaps[i % gaps.length] : 1); }
  return Array.from({ length: seconds * 200 }, (_, i) => {
    const t = i / 200;
    let y = irregular ? 0.035 * Math.sin(t * 41) + 0.025 * Math.sin(t * 67) : 0;
    const s = Math.min(1, Math.sqrt(60 / bpm)); // T wave moves closer at faster rates
    for (const b of beats) {
      const x = t - b;
      if (!irregular) y += bump(x, -0.16 * s, 0.025, 0.15);
      y += bump(x, -0.025, 0.01, -0.1) + bump(x, 0, 0.012, 1) + bump(x, 0.028, 0.01, -0.2) + bump(x, 0.27 * s, 0.05 * s, 0.3);
    }
    return y;
  });
}

function Trace({ bpm, irregular, marks }: { bpm: number; irregular: boolean; marks: boolean }) {
  const d = ecgSamples(bpm, irregular).map((y, i) => `${i ? "L" : "M"}${(i / 2).toFixed(1)} ${(110 - y * 80).toFixed(1)}`).join("");
  const s = Math.min(1, Math.sqrt(60 / bpm));
  return (
    <div className="scroll"><svg viewBox="0 0 600 150" className="ecg" role="img" aria-label="Simulated ECG trace">
      {Array.from({ length: 31 }, (_, i) => <line key={i} x1={i * 20} x2={i * 20} y1="0" y2="150" />)}
      {Array.from({ length: 8 }, (_, i) => <line key={"h" + i} y1={i * 20} y2={i * 20} x1="0" x2="600" />)}
      <path d={d} />
      {marks && !irregular && <g fontSize="12">
        <text x={(0.3 - 0.16 * s) * 100 - 3} y="85">P</text><text x="26" y="18">QRS</text><text x={(0.3 + 0.27 * s) * 100 - 3} y="72">T</text></g>}
    </svg></div>
  );
}

export function Ecg() {
  const [rhythm, setRhythm] = useState<Rhythm>("normal");
  const [bpm, setBpm] = useState(75);
  const [marks, setMarks] = useState(true);
  const [mystery, setMystery] = useState<Rhythm | null>(null);
  const [guess, setGuess] = useState<Rhythm | null>(null);
  const RATE: Record<Rhythm, number> = { normal: 75, slow: 45, fast: 130, irregular: 95 };
  const pick = (r: Rhythm) => { setRhythm(r); setBpm(RATE[r]); };
  const challenge = () => { const k = Object.keys(RHYTHMS) as Rhythm[]; setMystery(k[Math.floor(Math.random() * k.length)]); setGuess(null); };
  const actual: Rhythm = rhythm === "irregular" ? "irregular" : bpm < 60 ? "slow" : bpm > 100 ? "fast" : "normal";
  return (
    <div>
      <div className="row"><button onClick={() => setMystery(null)} aria-pressed={!mystery}>Guided</button><button onClick={challenge} aria-pressed={!!mystery}>New challenge</button></div>
      {mystery ? (
        <>
          <Trace bpm={RATE[mystery]} irregular={mystery === "irregular"} marks={false} />
          <p>The strip shows 6 seconds. Which rhythm is it?</p>
          <div className="row">{(Object.keys(RHYTHMS) as Rhythm[]).map((k) => <button key={k} disabled={!!guess} onClick={() => setGuess(k)}>{RHYTHMS[k].name}</button>)}</div>
          {guess && <Card className={guess === mystery ? "right" : "wrong"}><p>{guess === mystery ? "Correct." : "Not quite."} This is {RHYTHMS[mystery].name}. {RHYTHMS[mystery].note}</p></Card>}
        </>
      ) : (
        <>
          <Trace bpm={bpm} irregular={rhythm === "irregular"} marks={marks} />
          <label>Rhythm example <select value={rhythm} onChange={(e) => pick(e.target.value as Rhythm)}>{Object.entries(RHYTHMS).map(([k, v]) => <option key={k} value={k}>{v.name}</option>)}</select></label>
          <Slider label="Simulated heart rate" value={bpm} min={35} max={180} unit="bpm" onChange={setBpm} />
          <label className="inline"><input type="checkbox" checked={marks} onChange={() => setMarks(!marks)} /> show wave labels</label>
          <Card><h3>{RHYTHMS[actual].name}</h3><p>{RHYTHMS[actual].note}</p><p>P: atria depolarise. QRS: ventricles depolarise. T: ventricles repolarise.</p></Card>
        </>
      )}
    </div>
  );
}

export function BloodPressure() {
  const [sys, setSys] = useState(120);
  const [dia, setDia] = useState(80);
  const [t] = useClock(true);
  const s = Math.max(sys, dia + 10);
  const phase = (t * 1.2) % 1;
  const wave = phase < 0.35 ? Math.sin((phase / 0.35) * Math.PI / 2) : Math.exp(-(phase - 0.35) * 3);
  const pressure = dia + (s - dia) * wave;
  return (
    <div>
      <Slider label="Simulated systolic" value={s} min={90} max={200} unit="mmHg" onChange={(n) => setSys(Math.max(n, dia + 10))} />
      <Slider label="Simulated diastolic" value={dia} min={50} max={120} unit="mmHg" onChange={(n) => { setDia(n); setSys(Math.max(s, n + 10)); }} />
      <svg viewBox="0 0 300 120" role="img" aria-label="Artery stretching with each simulated pulse">
        <rect x="10" y={60 - (18 + pressure / 8)} width="280" height={2 * (18 + pressure / 8)} rx="14" fill="#f3c7cc" stroke="#c2384a" strokeWidth="6" />
        <text x="150" y="65" textAnchor="middle">{Math.round(pressure)} mmHg</text>
      </svg>
      <Card>
        <h3>{s}/{dia} mmHg (simulated)</h3>
        <p>Pulse pressure: {s - dia} mmHg. Estimated mean arterial pressure: {Math.round(dia + (s - dia) / 3)} mmHg.</p>
        <p>{s >= 140 || dia >= 90 ? "These simulated numbers are in the range that clinics commonly treat as raised when it is repeated over several visits. Sustained high pressure makes the left ventricle work harder."
          : "These simulated numbers are below the common 140/90 clinic threshold. Thresholds differ between guidelines, and some call lower values raised."}</p>
        <p className="muted">One reading never makes a diagnosis.</p>
      </Card>
    </div>
  );
}

export function Plaque() {
  const [p, setP] = useState(20);
  const r = 1 - p / 100;
  return (
    <div>
      <Slider label="Simulated narrowing of radius" value={p} min={0} max={80} unit="%" onChange={setP} />
      <div className="grid two">
        {[0, p].map((v, i) => <figure key={i}>
          <svg viewBox="0 0 120 120" role="img" aria-label={i ? "Artery with plaque" : "Healthy artery"}>
            <circle cx="60" cy="60" r="56" fill="#c2384a" /><circle cx="60" cy="60" r="46" fill={v ? "#e8c45a" : "#f7d5d9"} />
            <circle cx="60" cy="60" r={46 * (1 - v / 100)} fill="#8f1d2f" />
          </svg><figcaption>{i ? "With simulated plaque" : "Healthy reference"}</figcaption></figure>)}
      </div>
      <Card><p>Open area: {Math.round(r * r * 100)}% of healthy. Flow at the same pressure: about {(r ** 4 * 100).toFixed(1)}%.</p>
        <p className="muted">Uses Poiseuille's law for an ideal rigid tube. Real arteries differ: short narrowings, vessel remodelling and compensation all matter.</p>
        <p>Mechanism: the lining is injured, LDL enters the wall, immune cells engulf it and form foam cells, and a fibrous cap covers a fatty core. A ruptured cap can trigger a clot.</p></Card>
    </div>
  );
}

export function HeartRate() {
  const [x, setX] = useState(0);
  const rest = 70, max = 200;
  const hr = Math.round(rest + (max - rest) * (x / 100));
  const sv = Math.round(70 + 45 * Math.min(1, x / 50));
  const [t] = useClock(true);
  return (
    <div>
      <Slider label="Exercise intensity" value={x} min={0} max={100} unit="%" onChange={setX} />
      <div className="pulse" style={{ transform: `scale(${1 + 0.18 * Math.max(0, Math.sin(t * Math.PI * 2 * (hr / 60))) ** 4})` }} aria-hidden>♥</div>
      <Card><h3>{hr} bpm (simulated)</h3><p>Stroke volume about {sv} mL. Cardiac output about {((hr * sv) / 1000).toFixed(1)} L/min.</p>
        <p>Muscles need more oxygen, so sympathetic activity raises heart rate and contraction strength. Stroke volume levels off at moderate effort, so further increases come mostly from rate.</p>
        <p className="muted">Illustrative values for a fictional young adult, not a training target.</p></Card>
    </div>
  );
}

const EXPERIMENTS = [
  { id: "circulation", name: "Blood circulation", C: Circulation, goal: "Trace blood through both circuits.", how: "Play, then use Step to follow one loop." },
  { id: "ecg", name: "ECG", C: Ecg, goal: "Identify P, QRS and T and compare rhythms.", how: "Change the rate and rhythm, then try a challenge." },
  { id: "bp", name: "Blood pressure", C: BloodPressure, goal: "Explain systolic and diastolic pressure.", how: "Move both sliders and watch the artery." },
  { id: "plaque", name: "Atherosclerosis", C: Plaque, goal: "Relate narrowing to flow.", how: "Increase narrowing and compare the numbers." },
  { id: "heartrate", name: "Heart rate", C: HeartRate, goal: "Describe the response to exercise.", how: "Raise intensity gradually and note the changes." },
];

function Experiment({ e, done, onDone }: { e: (typeof EXPERIMENTS)[number]; done: boolean; onDone: () => void }) {
  const [obs, setObs] = useState("");
  const [msg, setMsg] = useState("");
  const save = async () => {
    try { await api(`/laboratory/${e.id}`, "POST", { observation: obs }); setMsg("Experiment recorded."); onDone(); }
    catch (x: any) { setMsg(x.message); }
  };
  return (
    <>
      <h2>{e.name} {done && <span className="tag">completed</span>}</h2>
      <p><b>Objective:</b> {e.goal}<br /><b>Instructions:</b> {e.how}</p>
      <Notice>Simulated educational data. Not measurements from any person.</Notice>
      <e.C />
      <h3>Knowledge questions</h3><Quiz topic={`lab-${e.id}`} allowTimed={false} />
      <h3>Your observation</h3>
      <textarea aria-label="Your observation" value={obs} onChange={(x) => setObs(x.target.value)} placeholder="What did you notice? (at least 10 characters)" />
      <button onClick={save}>Complete experiment</button><ErrorBox msg={msg} />
    </>
  );
}

export function Laboratory({ id }: { id?: string }) {
  const { data, reload } = useApi("/progress");
  const e = EXPERIMENTS.find((x) => x.id === id);
  return (
    <>
      <h1>Heart Laboratory</h1>
      <nav className="tabs">
        <a href="#/lab" aria-current={!id ? "page" : undefined}>3D heart</a>
        {EXPERIMENTS.map((x) => <a key={x.id} href={`#/lab/${x.id}`} aria-current={id === x.id ? "page" : undefined}>{x.name}</a>)}
      </nav>
      {e ? <Experiment key={e.id} e={e} done={!!data?.labs_completed.includes(e.id)} onDone={reload} /> : <HeartExplorer />}
    </>
  );
}
'''

# ==========================================================================================
# FILE: apps/web/src/main.tsx
# ==========================================================================================
FILES['apps/web/src/main.tsx'] = r'''import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, savedUser, token, User } from "./api";
import { Loading } from "./ui";
import { Academy, Assess, Auth, Dashboard, Diseases, Flashcards, Glossary, Landing, Prevention, Profile, Tutor } from "./pages";
import { Laboratory } from "./lab";

const NAV = [["home", "Dashboard"], ["academy", "Academy"], ["diseases", "Diseases"], ["prevention", "Prevention"], ["lab", "Laboratory"],
  ["tutor", "AI Tutor"], ["assess", "Assessments"], ["flashcards", "Flashcards"], ["glossary", "Dictionary"], ["profile", "Profile"]];

function App() {
  const [hash, setHash] = useState(location.hash);
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(!token.get());
  const [online, setOnline] = useState(navigator.onLine);
  useEffect(() => {
    const h = () => { setHash(location.hash); scrollTo(0, 0); }, n = () => setOnline(navigator.onLine);
    addEventListener("hashchange", h); addEventListener("online", n); addEventListener("offline", n);
    if (token.get()) api<User>("/users/me").then(setUser, () => token.get() && setUser(savedUser.get())).finally(() => setReady(true));
    return () => { removeEventListener("hashchange", h); removeEventListener("online", n); removeEventListener("offline", n); };
  }, []);
  useEffect(() => { if (ready) savedUser.set(user); }, [user, ready]);
  if (!ready) return <main><Loading /></main>;
  const [page = "", id] = hash.replace(/^#\//, "").split("/");
  let view: React.ReactNode;
  if (page === "login" || page === "register") view = <Auth key={page} mode={page} onUser={setUser} />;
  else if (!user) view = page ? <Auth mode="login" onUser={setUser} /> : <Landing />;
  else {
    const views: Record<string, React.ReactNode> = {
      academy: <Academy id={id} user={user} />, diseases: <Diseases id={id} />, prevention: <Prevention />, lab: <Laboratory id={id} />,
      tutor: <Tutor />, assess: <Assess />, flashcards: <Flashcards />, glossary: <Glossary />, profile: <Profile user={user} onUser={setUser} />,
    };
    view = views[page] ?? <Dashboard user={user} />;
  }
  return (
    <>
      <a className="skip" href="#content" onClick={(e) => { e.preventDefault(); document.getElementById("content")?.focus(); }}>Skip to content</a>
      <header><a href={user ? "#/home" : "#/"} className="brand">♥ HeartRisk AI</a>
        {user && <nav aria-label="Main">{NAV.map(([k, label]) => <a key={k} href={`#/${k}`} aria-current={page === k ? "page" : undefined}>{label}</a>)}</nav>}</header>
      {!online && <p className="offline" role="status">Offline: saved pages are readable, but progress cannot be saved until you reconnect.</p>}
      <main id="content" tabIndex={-1}>{view}</main>
      <footer>Educational use only. Not medical advice. Content is a draft awaiting medical review.</footer>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
'''

# ==========================================================================================
# FILE: apps/web/src/pages.tsx
# ==========================================================================================
FILES['apps/web/src/pages.tsx'] = r'''import React, { useEffect, useRef, useState } from "react";
import { api, token, useApi, User, Level } from "./api";
import { Bar, Card, ErrorBox, Loading, Notice, Refs } from "./ui";
import { Quiz } from "./quiz";

const nice = (s: string) => s.replace("lab-", "lab: ").replace(/^./, (c) => c.toUpperCase());

export function Landing() {
  return (
    <div className="hero">
      <h1>HeartRisk AI</h1><p className="tag-line">Learn. Understand. Protect.</p>
      <p>Cardiovascular science for students: lessons at three levels, a 3D heart, virtual experiments, quizzes and a study tutor.</p>
      <div className="row"><a className="btn" href="#/register">Create free account</a><a className="btn ghost" href="#/login">Sign in</a></div>
      <div className="grid">
        {[["Heart Academy", "Anatomy and physiology from beginner to advanced."], ["Heart Laboratory", "Simulate ECG, blood pressure, plaque and exercise."], ["AI Heart Tutor", "Ask questions and get answers linked to lessons."]].map(([h, p]) =>
          <Card key={h}><h3>{h}</h3><p>{p}</p></Card>)}
      </div>
      <Notice>Education only. This is not medical advice and does not diagnose anyone.</Notice>
      <p className="muted">Knowledge. Skill. Faith.</p>
    </div>
  );
}

export function Auth({ mode, onUser }: { mode: "login" | "register"; onUser: (u: User) => void }) {
  const [f, setF] = useState({ name: "", email: "", password: "", level: "beginner", consent: false });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const reg = mode === "register";
  const set = (k: string) => (e: any) => setF({ ...f, [k]: k === "consent" ? e.target.checked : e.target.value });
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setError("");
    try {
      const r = await api(`/auth/${mode}`, "POST", reg ? f : { email: f.email, password: f.password });
      token.set(r.token); onUser(r.user); location.hash = "#/home";
    } catch (x: any) { setError(x.message); }
    setBusy(false);
  };
  return (
    <form className="card narrow" onSubmit={submit}>
      <h1>{reg ? "Create your account" : "Sign in"}</h1>
      {reg && <label>Name<input required value={f.name} onChange={set("name")} autoComplete="name" /></label>}
      <label>Email<input type="email" required value={f.email} onChange={set("email")} autoComplete="email" /></label>
      <label>Password<input type="password" required minLength={reg ? 8 : 1} value={f.password} onChange={set("password")} autoComplete={reg ? "new-password" : "current-password"} /></label>
      {reg && <>
        <label>Level<select value={f.level} onChange={set("level")}><option>beginner</option><option>intermediate</option><option>advanced</option></select></label>
        <label className="inline"><input type="checkbox" required checked={f.consent} onChange={set("consent")} /> I agree that my name, email and learning activity are stored to run my account. If I am under 18, a parent, guardian or teacher has agreed.</label>
      </>}
      <button disabled={busy}>{busy ? "Please wait…" : reg ? "Register" : "Sign in"}</button>
      <ErrorBox msg={error} />
      <a href={reg ? "#/login" : "#/register"}>{reg ? "Already have an account?" : "Create an account"}</a>
    </form>
  );
}

export function Dashboard({ user }: { user: User }) {
  const { data: p, error } = useApi("/progress");
  if (!p) return <Loading error={error} />;
  return (
    <>
      <h1>Welcome, {user.name}</h1>
      <div className="grid">
        {[["XP", p.xp], ["Level", p.level_number], ["Day streak", p.streak], ["Cards reviewed", p.cards_reviewed]].map(([k, v]) =>
          <Card key={k as string} className="stat"><b>{v}</b><span>{k}</span></Card>)}
      </div>
      <Card>
        <h2>Progress</h2>
        <Bar label="Lessons" value={(100 * p.lessons_completed.length) / p.lessons_total} />
        <Bar label="Experiments" value={(100 * p.labs_completed.length) / p.labs_total} />
        {p.next_lesson && <p><a className="btn" href={`#/academy/${p.next_lesson.id}`}>Next lesson: {p.next_lesson.title}</a></p>}
      </Card>
      <Card><h2>Topic mastery</h2>
        {Object.keys(p.mastery).length ? Object.entries(p.mastery).map(([k, v]) => <Bar key={k} label={nice(k)} value={v as number} />)
          : <p>No quiz results yet. <a href="#/assess">Take your first quiz</a>.</p>}
        {p.weak_topics.length > 0 && <p><b>Revise:</b> {p.weak_topics.map(nice).join(", ")}</p>}
      </Card>
      <Card><h2>Badges</h2>{p.badges.length ? p.badges.map((b: string) => <span key={b} className="tag">{b}</span>) : <p>Complete a lesson to earn your first badge.</p>}</Card>
      {p.attempts.length > 0 && <Card><h2>Recent quizzes</h2>
        <ul>{p.attempts.slice(0, 8).map((a: any, i: number) => <li key={i}>{nice(a.topic)}: {a.score}/{a.total} <span className="muted">({a.submitted_at.slice(0, 10)})</span></li>)}</ul></Card>}
    </>
  );
}

function Diagram() {
  const box = (x: number, y: number, label: string, c: string) => <g><rect x={x} y={y} width="110" height="54" rx="10" fill={c} /><text x={x + 55} y={y + 31} textAnchor="middle" fill="#fff" fontSize="12">{label}</text></g>;
  return <figure><svg viewBox="0 0 250 150" role="img" aria-label="Schematic of the four chambers">
    {box(10, 20, "Right atrium", "#2f5fb3")}{box(130, 20, "Left atrium", "#c2384a")}{box(10, 86, "Right ventricle", "#2f5fb3")}{box(130, 86, "Left ventricle", "#c2384a")}
    <path d="M65 74v10M185 74v10" stroke="currentColor" strokeWidth="4" /></svg>
    <figcaption>Simplified schematic, viewed from the front.</figcaption></figure>;
}

export function Academy({ id, user }: { id?: string; user: User }) {
  const { data, error } = useApi<any[]>("/lessons");
  const prog = useApi("/progress");
  const [err, setErr] = useState("");
  if (!data) return <Loading error={error} />;
  const done: string[] = prog.data?.lessons_completed ?? [];
  const l = data.find((x) => x.id === id);
  if (!l) return (
    <>
      <h1>Heart Academy</h1>
      {[...new Set(data.map((x) => x.module))].map((m) => <section key={m}><h2>{m}</h2><div className="grid">
        {data.filter((x) => x.module === m).map((x) => <a key={x.id} className="card link" href={`#/academy/${x.id}`}>
          <h3>{x.title}</h3><p className="muted">{done.includes(x.id) ? "✓ Completed" : "Not yet completed"}</p></a>)}
      </div></section>)}
    </>
  );
  const related = data.filter((x) => x.module === l.module && x.id !== l.id).slice(0, 3);
  return (
    <article>
      <a href="#/academy">← All lessons</a>
      <h1>{l.title}</h1><p className="muted">{l.module} · {user.level} level</p>
      <h3>Learning objectives</h3><ul>{l.objectives.map((o: string) => <li key={o}>{o}</li>)}</ul>
      <p className="lead">{l.body[user.level]}</p>
      {l.module === "Heart Anatomy" && <Diagram />}
      <p><a href="#/lab">Explore this in the 3D heart</a></p>
      <h3>Key terms</h3><p>{l.terms.map((t: string) => <span key={t} className="tag">{t}</span>)}</p>
      <h3>Important facts</h3><ul>{l.facts.map((t: string) => <li key={t}>{t}</li>)}</ul>
      <h3>Knowledge check</h3>
      <Quiz key={l.id} topic={l.module === "Heart Anatomy" ? "anatomy" : "physiology"} count={3} allowTimed={false} />
      <Refs refs={l.references} />
      <h3>Related lessons</h3><ul>{related.map((r) => <li key={r.id}><a href={`#/academy/${r.id}`}>{r.title}</a></li>)}</ul>
      <button disabled={done.includes(l.id)} onClick={() => api(`/progress/lessons/${l.id}`, "POST").then(prog.reload, (e) => setErr(e.message))}>
        {done.includes(l.id) ? "✓ Completed" : "Mark lesson complete"}</button>
      <ErrorBox msg={err} />
    </article>
  );
}

export function Diseases({ id }: { id?: string }) {
  const { data, error } = useApi<any[]>("/diseases");
  if (!data) return <Loading error={error} />;
  const d = data.find((x) => x.id === id);
  if (!d) return (<><h1>Cardiovascular Diseases</h1><div className="grid">{data.map((x) =>
    <a key={x.id} className="card link" href={`#/diseases/${x.id}`}><h3>{x.title}</h3><p>{x.definition}</p></a>)}</div></>);
  const rows = [["Definition", d.definition], ["Causes", d.causes], ["Biological mechanism", d.mechanism], ["Risk factors", d.risk_factors],
    ["Effects", d.effects], ["Symptoms and warning signs", d.symptoms], ["Prevention", d.prevention], ["Treatment overview", d.treatment]];
  return (
    <article><a href="#/diseases">← All conditions</a><h1>{d.title}</h1>
      <Notice>Educational description, not personal medical advice. {d.warning}</Notice>
      {rows.map(([h, v]) => <section key={h}><h3>{h}</h3><p>{v}</p></section>)}
      <h3>Terminology</h3><p>{d.terms.map((t: string) => <span key={t} className="tag">{t}</span>)}</p>
      <h3>Assessment</h3><Quiz key={d.id} topic="diseases" count={4} allowTimed={false} />
      <Refs refs={d.references} />
    </article>
  );
}

export function Prevention() {
  const { data, error } = useApi<any[]>("/risks");
  const [picked, setPicked] = useState<Record<string, number>>({});
  if (!data) return <Loading error={error} />;
  return (
    <><h1>Risk Factors and Prevention</h1>
      <Notice>These scenarios are fictional and are not a prediction of anyone's risk.</Notice>
      <div className="grid">{data.map((r) => <Card key={r.id}>
        <h3>{r.title}</h3><p>{r.how}</p><p><b>What helps:</b> {r.action}</p>
        <p>{r.scenario.question}</p>
        <div className="row">{r.scenario.options.map((o: string, i: number) =>
          <button key={o} className="ghost" aria-pressed={picked[r.id] === i} onClick={() => setPicked({ ...picked, [r.id]: i })}>{o}</button>)}</div>
        {r.id in picked && <p role="status">{picked[r.id] === r.scenario.answer ? "✓ " : "✗ "}{r.scenario.why}</p>}
      </Card>)}</div>
      {data[0] && <Refs refs={data[0].references} />}
    </>
  );
}

export function Assess() {
  const [topic, setTopic] = useState("anatomy");
  return (<><h1>Assessments</h1>
    <label>Topic <select value={topic} onChange={(e) => setTopic(e.target.value)}>
      {["anatomy", "physiology", "diseases", "prevention"].map((t) => <option key={t} value={t}>{nice(t)}</option>)}</select></label>
    <Quiz key={topic} topic={topic} count={10} />
    <p><a href="#/flashcards">Revise with flashcards →</a></p></>);
}

export function Flashcards() {
  const [deck, setDeck] = useState("");
  const { data, error, reload } = useApi(`/flashcards/due${deck ? `?deck=${encodeURIComponent(deck)}` : ""}`);
  const [flipped, setFlipped] = useState(false);
  const [err, setErr] = useState("");
  if (!data) return <Loading error={error} />;
  const card = data.cards[0];
  const rate = async (quality: number) => {
    try { await api("/flashcards/reviews", "POST", { card_id: card.id, quality }); setFlipped(false); reload(); }
    catch (e: any) { setErr(e.message); }
  };
  return (<><h1>Flashcards</h1>
    <label>Deck <select value={deck} onChange={(e) => { setDeck(e.target.value); setFlipped(false); }}><option value="">All decks</option>{data.decks.map((d: string) => <option key={d}>{d}</option>)}</select></label>
    <p className="muted">{data.due_count} card(s) due</p>
    {!card ? <Card><p>All caught up. Cards return on their scheduled date.</p></Card> : <>
      <button className="flash" onClick={() => setFlipped(!flipped)}><small>{flipped ? "Answer" : "Question"}</small>{flipped ? card.back : card.front}<small>Tap to flip</small></button>
      {flipped && <div className="row"><button onClick={() => rate(1)}>Forgot</button><button onClick={() => rate(3)}>Hard</button><button onClick={() => rate(4)}>Good</button><button onClick={() => rate(5)}>Easy</button></div>}
    </>}
    <ErrorBox msg={err} /></>);
}

export function Glossary() {
  const { data, error } = useApi<any[]>("/glossary");
  const [q, setQ] = useState("");
  if (!data) return <Loading error={error} />;
  const list = data.filter((g) => (g.term + g.simple + g.advanced).toLowerCase().includes(q.toLowerCase())).sort((a, b) => a.term.localeCompare(b.term));
  const say = (t: string) => { speechSynthesis.cancel(); speechSynthesis.speak(new SpeechSynthesisUtterance(t)); };
  return (<><h1>Medical Dictionary</h1>
    <label>Search<input value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. valve" /></label>
    {list.length === 0 && <p>No matching terms.</p>}
    <div className="grid">{list.map((g) => <Card key={g.term}><h3>{g.term} {"speechSynthesis" in window && <button className="ghost small" onClick={() => say(g.term)} aria-label={`Pronounce ${g.term}`}>🔊</button>}</h3>
      <p>{g.simple}</p><p className="muted">{g.advanced}</p></Card>)}</div></>);
}

export function Tutor() {
  const { data, error, reload } = useApi<any[]>("/tutor");
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [data]);
  const ask = async (e: React.FormEvent) => {
    e.preventDefault(); if (q.trim().length < 2) return;
    setBusy(true); setErr("");
    try { await api("/tutor", "POST", { question: q }); setQ(""); reload(); } catch (x: any) { setErr(x.message); }
    setBusy(false);
  };
  const listen = () => { const r = new SR(); r.lang = "en-GH"; r.onresult = (e: any) => setQ(e.results[0][0].transcript); r.onerror = () => setErr("Voice input failed."); r.start(); };
  const speak = (t: string) => { speechSynthesis.cancel(); speechSynthesis.speak(new SpeechSynthesisUtterance(t)); };
  const MODE: Record<string, string> = { ai: "AI answer grounded in lessons", "lesson-search": "Lesson excerpts (no AI model connected)", safety: "Safety notice", "no-match": "No match" };
  return (<><h1>AI Heart Tutor</h1>
    <Notice>The tutor explains science. It is not a healthcare professional. In an emergency call 112.</Notice>
    {!data ? <Loading error={error} /> : <div aria-live="polite">{data.map((m, i) => <Card key={i} className={m.role === "user" ? "me" : ""}>
      {m.role === "assistant" && <small className="muted">{MODE[m.mode]}</small>}
      <p className="pre">{m.content}</p>
      {m.sources.length > 0 && <p>Sources: {m.sources.map((s: any) => <a key={s.title} className="tag" href={s.link}>{s.title}</a>)}</p>}
      {m.role === "assistant" && "speechSynthesis" in window && <button className="ghost small" onClick={() => speak(m.content)}>Read aloud</button>}
    </Card>)}<div ref={end} /></div>}
    <form onSubmit={ask} className="row">
      <input aria-label="Your question" value={q} onChange={(e) => setQ(e.target.value)} placeholder="How does the heart get its own blood?" maxLength={800} />
      {SR && <button type="button" className="ghost" onClick={listen}>🎤 Speak</button>}
      <button disabled={busy}>{busy ? "Thinking…" : "Ask"}</button>
    </form>
    <button className="ghost small" onClick={() => api("/tutor", "DELETE").then(reload)}>Clear history</button>
    <ErrorBox msg={err} /></>);
}

export function Profile({ user, onUser }: { user: User; onUser: (u: User | null) => void }) {
  const [msg, setMsg] = useState("");
  const change = (level: Level) => api<User>("/users/me", "PATCH", { level }).then((u) => { onUser(u); setMsg("Level saved."); }, (e) => setMsg(e.message));
  const leave = () => { token.set(null); onUser(null); location.hash = "#/"; };
  return (<div className="card narrow"><h1>Profile and Settings</h1><p>{user.name}<br />{user.email}</p>
    <label>Learning level<select value={user.level} onChange={(e) => change(e.target.value as Level)}><option>beginner</option><option>intermediate</option><option>advanced</option></select></label>
    <p role="status">{msg}</p>
    <button onClick={() => api("/auth/logout", "POST").then(leave, leave)}>Sign out (all devices)</button>
    <button className="danger" onClick={() => confirm("Delete your account and all your data? This cannot be undone.") && api("/users/me", "DELETE").then(leave, (e) => setMsg(e.message))}>Delete account</button></div>);
}
'''

# ==========================================================================================
# FILE: apps/web/src/quiz.tsx
# ==========================================================================================
FILES['apps/web/src/quiz.tsx'] = r'''import React, { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { Card, ErrorBox } from "./ui";

export function Quiz({ topic, count = 5, allowTimed = true, onDone }: { topic: string; count?: number; allowTimed?: boolean; onDone?: () => void }) {
  const [quiz, setQuiz] = useState<any>(null);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [result, setResult] = useState<any>(null);
  const [timed, setTimed] = useState(false);
  const [left, setLeft] = useState(0);
  const [error, setError] = useState("");
  const latest = useRef(answers);
  latest.current = answers;

  const start = async () => {
    try {
      setError(""); setResult(null); setAnswers({});
      const q = await api("/quizzes/attempts", "POST", { topic, count, timed });
      setQuiz(q); setLeft(q.time_limit ?? 0);
    } catch (e: any) { setError(e.message); }
  };
  const submit = async () => {
    try {
      setResult(await api(`/quizzes/attempts/${quiz.attempt_id}`, "POST", { answers: latest.current }));
      onDone?.();
    } catch (e: any) { setError(e.message); }
  };
  useEffect(() => {
    if (!quiz?.time_limit || result) return;
    const end = Date.now() + quiz.time_limit * 1000;
    const id = setInterval(() => {
      const s = Math.max(0, Math.ceil((end - Date.now()) / 1000));
      setLeft(s);
      if (s === 0) { clearInterval(id); submit(); }
    }, 500);
    return () => clearInterval(id);
  }, [quiz, result]);

  if (!quiz) return (
    <div>
      {allowTimed && <label className="inline"><input type="checkbox" checked={timed} onChange={(e) => setTimed(e.target.checked)} /> Timed (30 s per question)</label>}
      <button onClick={start}>Start questions</button><ErrorBox msg={error} />
    </div>
  );
  if (result) return (
    <div>
      <h3>Score: {result.score} / {result.total}</h3>
      {result.late && <p className="error">Time ran out, so the answers were not counted.</p>}
      {result.results.map((r: any) => (
        <Card key={r.id} className={r.correct ? "right" : "wrong"}>
          <p><b>{r.correct ? "Correct" : "Incorrect"}:</b> {r.prompt}</p>
          {!r.correct && <p>Your answer: {r.given || "(none)"}. Correct answer: {r.answer}</p>}
          <p className="muted">{r.explanation}</p>
        </Card>
      ))}
      <button onClick={start}>Try again</button>
    </div>
  );
  return (
    <form onSubmit={(e) => { e.preventDefault(); submit(); }}>
      {quiz.time_limit && <p className="timer" role="timer">Time left: {left}s</p>}
      {quiz.questions.map((q: any, i: number) => (
        <fieldset key={q.id}>
          <legend>{i + 1}. {q.prompt}</legend>
          {q.type === "fill"
            ? <input aria-label="Your answer" value={answers[q.id] ?? ""} onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })} />
            : q.options.map((o: string) => (
              <label key={o} className="option">
                <input type="radio" name={`q${q.id}`} checked={answers[q.id] === o} onChange={() => setAnswers({ ...answers, [q.id]: o })} /> {o}
              </label>))}
        </fieldset>
      ))}
      <button type="submit">Submit answers</button><ErrorBox msg={error} />
    </form>
  );
}
'''

# ==========================================================================================
# FILE: apps/web/src/styles.css
# ==========================================================================================
FILES['apps/web/src/styles.css'] = r''':root{--navy:#0a1b3d;--blue:#1668b3;--cyan:#22d3ee;--bg:#f3f5f8;--card:#fff;--text:#101828;--muted:#5a6578;--line:#d8dee8}
@media (prefers-color-scheme:dark){:root{--bg:#07111f;--card:#0f1d33;--text:#eaf1fb;--muted:#a5b4ca;--line:#233552;--blue:#2b7fd0}}
*{box-sizing:border-box}
body{margin:0;font:16px/1.6 Inter,system-ui,sans-serif;background:var(--bg);color:var(--text)}
header{background:var(--navy);color:#fff;padding:10px 16px;position:sticky;top:0;z-index:2;display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.brand{font-weight:700;color:#fff;text-decoration:none;margin-right:12px}
header nav{display:flex;gap:4px;overflow-x:auto;max-width:100%}
header nav a{color:#cfe0f5;text-decoration:none;padding:6px 10px;border-radius:8px;white-space:nowrap}
header nav a[aria-current]{background:var(--cyan);color:var(--navy);font-weight:600}
main{max-width:960px;margin:0 auto;padding:16px;outline:none}
footer{text-align:center;color:var(--muted);padding:24px 16px;font-size:13px}
a{color:var(--blue)}
.card{display:block;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;margin:12px 0;color:var(--text)}
a.card{text-decoration:none}a.card:hover{border-color:var(--cyan)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px}.grid .card{margin:0}
.two{grid-template-columns:1fr 1fr}
.stat{text-align:center}.stat b{display:block;font-size:30px;color:var(--blue)}
.hero{text-align:center;padding:32px 0}.hero h1{font-size:44px;margin:0}.tag-line{color:var(--blue);font-size:20px;font-weight:600}.hero .row{justify-content:center}
button,.btn{font:inherit;background:var(--blue);color:#fff;border:1px solid var(--blue);border-radius:10px;padding:8px 14px;cursor:pointer;text-decoration:none;display:inline-block;margin:4px 0}
button:disabled{opacity:.55;cursor:default}
.ghost{background:transparent;color:var(--blue)}.ghost[aria-pressed=true]{background:var(--blue);color:#fff}
.small{padding:3px 9px;font-size:13px}.danger{background:#b42318;border-color:#b42318}
input,select,textarea{font:inherit;width:100%;padding:9px;border-radius:10px;border:1px solid var(--line);background:var(--card);color:var(--text)}
textarea{min-height:90px}
input[type=checkbox],input[type=radio]{width:auto}
label{display:block;margin:10px 0}.inline,.option{display:inline-flex;gap:8px;align-items:baseline;margin:6px 12px 6px 0}.option{display:flex}
fieldset{border:1px solid var(--line);border-radius:12px;margin:12px 0;background:var(--card)}
:focus-visible{outline:3px solid var(--cyan);outline-offset:2px}
.row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}.row input{flex:1;min-width:200px}.row input[type=checkbox]{flex:none;min-width:0}
.narrow{max-width:440px;margin:24px auto}
.muted{color:var(--muted)}.lead{font-size:18px}.pre{white-space:pre-wrap}
.error{color:#d92d20}.notice{border-left:4px solid var(--cyan);background:var(--card);padding:10px 12px;border-radius:6px;font-size:14px;text-align:left}
.offline{background:#b54708;color:#fff;margin:0;padding:6px 16px}
.right{border-left:5px solid #12805c}.wrong{border-left:5px solid #d92d20}
.tag{display:inline-block;border:1px solid var(--line);border-radius:99px;padding:2px 10px;margin:2px;font-size:13px}
.barrow{display:grid;grid-template-columns:110px 1fr 46px;gap:8px;align-items:center}progress{width:100%;accent-color:var(--cyan)}
.tabs{display:flex;gap:6px;overflow-x:auto}.tabs a{padding:6px 12px;border:1px solid var(--line);border-radius:99px;white-space:nowrap;text-decoration:none}.tabs a[aria-current]{background:var(--blue);color:#fff}
.heart{width:100%;height:min(68vh,520px);touch-action:none;background:radial-gradient(circle,#17335f,#06142d);border-radius:16px;cursor:grab}
svg{width:100%;max-height:360px;fill:var(--text)}figure{margin:8px 0;text-align:center}figcaption{color:var(--muted);font-size:13px}
.node{fill:var(--card);stroke:var(--line)}.node.active{stroke:var(--cyan);stroke-width:4}
.scroll{overflow-x:auto}.ecg{min-width:520px;background:#06142d;border-radius:12px;fill:#fff}.ecg line{stroke:#1c3b68}.ecg path{fill:none;stroke:#22d3ee;stroke-width:2}
.slider input{padding:0}
.pulse{font-size:90px;color:#c2384a;text-align:center;line-height:1.2}
.flash{width:100%;min-height:200px;display:flex;flex-direction:column;justify-content:center;gap:16px;font-size:20px;background:var(--card);color:var(--text);border-color:var(--line)}
.me{margin-left:10%;border-color:var(--blue)}
.timer{position:sticky;top:60px;background:var(--card);padding:6px;font-weight:700}
.skip{position:absolute;left:-999px}.skip:focus{left:8px;top:8px;z-index:5;background:#fff;padding:8px}
@media (prefers-reduced-motion:reduce){*{animation:none!important}}
'''

# ==========================================================================================
# FILE: apps/web/src/ui.tsx
# ==========================================================================================
FILES['apps/web/src/ui.tsx'] = r'''import React from "react";

export const Card = ({ children, className = "" }: { children: React.ReactNode; className?: string }) =>
  <div className={`card ${className}`}>{children}</div>;
export const ErrorBox = ({ msg }: { msg: string }) => msg ? <p className="error" role="alert">{msg}</p> : null;
export const Loading = ({ error }: { error?: string }) => error ? <ErrorBox msg={error} /> : <p className="muted" role="status">Loading…</p>;
export const Bar = ({ value, label }: { value: number; label: string }) => (
  <div className="barrow"><span>{label}</span>
    <progress max={100} value={value} aria-label={label} /><span>{Math.round(value)}%</span></div>
);
export const Notice = ({ children }: { children: React.ReactNode }) => <p className="notice">{children}</p>;
export const Refs = ({ refs }: { refs: { title: string; url: string }[] }) => (
  <>
    <h3>References and further reading</h3>
    <ul>{refs.map((r) => <li key={r.url}><a href={r.url} target="_blank" rel="noreferrer">{r.title}</a></li>)}</ul>
  </>
);
'''

# ==========================================================================================
# FILE: backend/__init__.py
# ==========================================================================================
FILES['backend/__init__.py'] = r''''''

# ==========================================================================================
# FILE: backend/app/__init__.py
# ==========================================================================================
FILES['backend/app/__init__.py'] = r''''''

# ==========================================================================================
# FILE: backend/app/content.py
# ==========================================================================================
FILES['backend/app/content.py'] = r'''import json
from .db import ROOT

def _load(name):
    return json.loads((ROOT / "content" / f"{name}.json").read_text())

LESSONS, DISEASES, RISKS = _load("lessons"), _load("diseases"), _load("risks")
GLOSSARY, QUESTIONS, CARDS = _load("glossary"), _load("questions"), _load("cards")
QUESTION_BY_ID = {q["id"]: q for q in QUESTIONS}
EXPERIMENTS = ["circulation", "ecg", "bp", "plaque", "heartrate"]
'''

# ==========================================================================================
# FILE: backend/app/db.py
# ==========================================================================================
FILES['backend/app/db.py'] = r'''import os, pathlib, sqlite3
from contextlib import contextmanager

ROOT = pathlib.Path(__file__).resolve().parents[2]

def db_path() -> pathlib.Path:
    return pathlib.Path(os.environ.get("HEARTRISK_DB", ROOT / "data" / "heartrisk.db"))

@contextmanager
def connect():
    conn = sqlite3.connect(db_path(), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()

def migrate() -> None:
    db_path().parent.mkdir(parents=True, exist_ok=True)
    with connect() as c:
        c.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY)")
        done = {r[0] for r in c.execute("SELECT name FROM schema_migrations")}
        for f in sorted((ROOT / "backend" / "migrations").glob("*.sql")):
            if f.name not in done:
                c.executescript(f.read_text())
                c.execute("INSERT INTO schema_migrations VALUES (?)", (f.name,))
'''

# ==========================================================================================
# FILE: backend/app/main.py
# ==========================================================================================
FILES['backend/app/main.py'] = r'''"""HeartRisk AI API (Starlette + Pydantic + SQLite). Run: uvicorn backend.app.main:app"""
import datetime as dt, json, random, sqlite3, time
from typing import Literal
from pydantic import BaseModel, Field, ValidationError
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse, FileResponse
from starlette.routing import Route, Mount
from starlette.staticfiles import StaticFiles
from . import content, security, tutor
from .db import connect, migrate, ROOT

Level = Literal["beginner", "intermediate", "advanced"]

class Register(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    name: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=8, max_length=128)
    level: Level = "beginner"
    consent: Literal[True]
class Login(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=128)
class LevelIn(BaseModel):
    level: Level
class QuizStart(BaseModel):
    topic: str
    count: int = Field(5, ge=1, le=20)
    timed: bool = False
class QuizSubmit(BaseModel):
    answers: dict[int, str]
class Review(BaseModel):
    card_id: str
    quality: int = Field(ge=0, le=5)
class Experiment(BaseModel):
    observation: str = Field(min_length=10, max_length=2000)
class Ask(BaseModel):
    question: str = Field(min_length=2, max_length=800)

def ok(data, status=200):
    return JSONResponse({"data": data}, status_code=status)

async def body(request: Request, model):
    try:
        return model.model_validate_json(await request.body())
    except ValidationError as e:
        err = e.errors()[0]
        raise HTTPException(422, f"{'.'.join(map(str, err['loc'])) or 'body'}: {err['msg']}")

def current_user(request: Request) -> dict:
    try:
        claims = security.read_token(request.headers["authorization"].removeprefix("Bearer "))
    except Exception:
        raise HTTPException(401, "Please sign in")
    with connect() as c:
        row = c.execute("SELECT * FROM users WHERE id=?", (int(claims["sub"]),)).fetchone()
    if not row or row["token_version"] != claims["v"]:
        raise HTTPException(401, "Please sign in")
    return dict(row)

def public(u):
    return {k: u[k] for k in ("id", "email", "name", "level")}

def today() -> str:
    return dt.datetime.now(dt.timezone.utc).date().isoformat()

def touch(c, uid):
    c.execute("INSERT OR IGNORE INTO activity VALUES (?,?)", (uid, today()))

def limit(request, bucket, n):
    ip = request.client.host if request.client else "?"
    if not security.allow(f"{bucket}:{ip}", n):
        raise HTTPException(429, "Too many requests. Wait a minute and try again.")

# ---- auth ----
async def register(request):
    limit(request, "auth", 15)
    d = await body(request, Register)
    try:
        with connect() as c:
            uid = c.execute("INSERT INTO users(email,name,password_hash,level) VALUES (?,?,?,?)",
                            (d.email.lower(), d.name.strip(), security.hash_password(d.password), d.level)).lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(409, "An account with this email already exists")
    return ok({"token": security.make_token(uid, 0), "user": {"id": uid, "email": d.email.lower(), "name": d.name.strip(), "level": d.level}}, 201)

async def login(request):
    limit(request, "auth", 15)
    d = await body(request, Login)
    with connect() as c:
        u = c.execute("SELECT * FROM users WHERE email=?", (d.email.lower(),)).fetchone()
    if not u or not security.verify_password(d.password, u["password_hash"]):
        raise HTTPException(401, "Wrong email or password")
    return ok({"token": security.make_token(u["id"], u["token_version"]), "user": public(u)})

async def me(request):
    u = current_user(request)
    if request.method == "DELETE":
        with connect() as c:
            c.execute("DELETE FROM users WHERE id=?", (u["id"],))
        return ok({"deleted": True})
    if request.method == "PATCH":
        u["level"] = (await body(request, LevelIn)).level
        with connect() as c:
            c.execute("UPDATE users SET level=? WHERE id=?", (u["level"], u["id"]))
    return ok(public(u))

async def logout(request):
    u = current_user(request)
    with connect() as c:
        c.execute("UPDATE users SET token_version=token_version+1 WHERE id=?", (u["id"],))
    return ok({"signed_out": True})

# ---- content ----
def static_list(items):
    async def handler(request):
        return ok(items)
    return handler

async def complete_lesson(request):
    u = current_user(request)
    lid = request.path_params["lesson_id"]
    if lid not in {l["id"] for l in content.LESSONS}:
        raise HTTPException(404, "No such lesson")
    with connect() as c:
        c.execute("INSERT OR IGNORE INTO student_progress(user_id,lesson_id) VALUES (?,?)", (u["id"], lid))
        touch(c, u["id"])
    return ok({"completed": lid})

# ---- quizzes: answers never leave the server before submission ----
async def quiz_start(request):
    u = current_user(request)
    d = await body(request, QuizStart)
    pool = [q for q in content.QUESTIONS if q["topic"] == d.topic]
    if not pool:
        raise HTTPException(404, "No questions for that topic")
    order = ["beginner", "intermediate", "advanced"]
    allowed = order[: order.index(u["level"]) + 1]
    # labs keep all their questions; other topics follow the learner's level
    if not d.topic.startswith("lab-"):
        pool = [q for q in pool if q["level"] in allowed]
    chosen = random.sample(pool, min(d.count, len(pool)))
    seconds = 30 * len(chosen) if d.timed else None
    with connect() as c:
        aid = c.execute("INSERT INTO quiz_attempts(user_id,topic,question_ids,time_limit,started_at,total) VALUES (?,?,?,?,?,?)",
                        (u["id"], d.topic, json.dumps([q["id"] for q in chosen]), seconds, time.time(), len(chosen))).lastrowid
    qs = [{"id": q["id"], "type": q["type"], "prompt": q["prompt"], "options": random.sample(q["options"], len(q["options"]))} for q in chosen]
    return ok({"attempt_id": aid, "time_limit": seconds, "questions": qs}, 201)

async def quiz_submit(request):
    u = current_user(request)
    d = await body(request, QuizSubmit)
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        a = c.execute("SELECT * FROM quiz_attempts WHERE id=? AND user_id=?", (request.path_params["attempt_id"], u["id"])).fetchone()
        if not a:
            raise HTTPException(404, "No such attempt")
        if a["submitted_at"]:
            raise HTTPException(409, "Already submitted")
        late = a["time_limit"] is not None and time.time() - a["started_at"] > a["time_limit"] + 5
        results, score = [], 0
        for qid in json.loads(a["question_ids"]):
            q = content.QUESTION_BY_ID[qid]
            given = "" if late else d.answers.get(qid, "").strip()[:200]
            right = given.lower() == q["answer"].lower()
            score += right
            c.execute("INSERT INTO student_answers VALUES (?,?,?,?)", (a["id"], qid, given, int(right)))
            results.append({"id": qid, "prompt": q["prompt"], "given": given, "answer": q["answer"], "correct": right, "explanation": q["explanation"]})
        c.execute("UPDATE quiz_attempts SET score=?, submitted_at=CURRENT_TIMESTAMP WHERE id=?", (score, a["id"]))
        touch(c, u["id"])
    return ok({"score": score, "total": a["total"], "late": late, "results": results})

# ---- flashcards (SM-2) ----
def sm2(reps, interval, ease, quality):
    if quality < 3:
        reps, interval = 0, 1
    else:
        interval = 1 if reps == 0 else 6 if reps == 1 else round(interval * ease)
        reps += 1
    ease = max(1.3, ease + 0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    return reps, interval, ease

async def cards_due(request):
    u = current_user(request)
    with connect() as c:
        seen = {r["card_id"]: r["due_date"] for r in c.execute("SELECT card_id,due_date FROM flashcard_reviews WHERE user_id=?", (u["id"],))}
    deck = request.query_params.get("deck")
    due = [x for x in content.CARDS if (not deck or x["deck"] == deck) and seen.get(x["id"], "") <= today()]
    due.sort(key=lambda x: x["id"] not in seen)
    return ok({"decks": sorted({x["deck"] for x in content.CARDS}), "due_count": len(due), "cards": due[:20]})

async def card_review(request):
    u = current_user(request)
    d = await body(request, Review)
    if d.card_id not in {x["id"] for x in content.CARDS}:
        raise HTTPException(404, "No such card")
    with connect() as c:
        r = c.execute("SELECT * FROM flashcard_reviews WHERE user_id=? AND card_id=?", (u["id"], d.card_id)).fetchone()
        reps, interval, ease = sm2(*((r["repetitions"], r["interval_days"], r["ease"]) if r else (0, 0, 2.5)), d.quality)
        due = (dt.date.fromisoformat(today()) + dt.timedelta(days=interval)).isoformat()
        c.execute("INSERT OR REPLACE INTO flashcard_reviews VALUES (?,?,?,?,?,?)", (u["id"], d.card_id, reps, interval, ease, due))
        touch(c, u["id"])
    return ok({"interval_days": interval, "due_date": due})

# ---- laboratory ----
async def experiment(request):
    u = current_user(request)
    eid = request.path_params["experiment_id"]
    if eid not in content.EXPERIMENTS:
        raise HTTPException(404, "No such experiment")
    d = await body(request, Experiment)
    with connect() as c:
        if not c.execute("SELECT 1 FROM quiz_attempts WHERE user_id=? AND topic=? AND submitted_at IS NOT NULL", (u["id"], f"lab-{eid}")).fetchone():
            raise HTTPException(409, "Answer the knowledge questions first")
        c.execute("INSERT OR REPLACE INTO experiment_attempts(user_id,experiment_id,observation) VALUES (?,?,?)", (u["id"], eid, d.observation))
        touch(c, u["id"])
    return ok({"completed": eid})

# ---- progress, computed only from recorded activity ----
async def progress(request):
    u = current_user(request)
    uid = u["id"]
    with connect() as c:
        lessons = [r[0] for r in c.execute("SELECT lesson_id FROM student_progress WHERE user_id=?", (uid,))]
        labs = [r[0] for r in c.execute("SELECT experiment_id FROM experiment_attempts WHERE user_id=?", (uid,))]
        attempts = [dict(r) for r in c.execute("SELECT topic,score,total,submitted_at FROM quiz_attempts WHERE user_id=? AND submitted_at IS NOT NULL ORDER BY id DESC", (uid,))]
        days = {r[0] for r in c.execute("SELECT day FROM activity WHERE user_id=?", (uid,))}
        reviewed = c.execute("SELECT COUNT(*) FROM flashcard_reviews WHERE user_id=?", (uid,)).fetchone()[0]
        mastered = c.execute("SELECT COUNT(DISTINCT question_id) FROM student_answers s JOIN quiz_attempts a ON a.id=s.attempt_id WHERE a.user_id=? AND correct=1", (uid,)).fetchone()[0]
    day, streak = dt.date.fromisoformat(today()), 0
    if day.isoformat() not in days:
        day -= dt.timedelta(days=1)
    while day.isoformat() in days:
        streak, day = streak + 1, day - dt.timedelta(days=1)
    topics = {}
    for a in attempts:
        t = topics.setdefault(a["topic"], [0, 0])
        t[0] += a["score"]; t[1] += a["total"]
    mastery = {k: round(100 * s / n) for k, (s, n) in topics.items()}
    # XP only for first-time achievements, so repeating easy work earns nothing extra
    xp = 20 * len(lessons) + 30 * len(labs) + 10 * mastered
    badges = [name for name, earned in [
        ("First lesson", lessons), ("Heart explorer: 6 lessons", len(lessons) >= 6),
        ("All lessons complete", len(lessons) == len(content.LESSONS)), ("Lab scientist: all experiments", len(labs) == len(content.EXPERIMENTS)),
        ("Perfect quiz", any(a["score"] == a["total"] and a["total"] >= 3 for a in attempts)), ("3-day streak", streak >= 3)] if earned]
    weak = sorted((k for k, v in mastery.items() if v < 70), key=mastery.get)
    nxt = next((l for l in content.LESSONS if l["id"] not in lessons), None)
    return ok({"lessons_completed": lessons, "lessons_total": len(content.LESSONS), "labs_completed": labs,
               "labs_total": len(content.EXPERIMENTS), "attempts": attempts[:20], "mastery": mastery, "weak_topics": weak,
               "streak": streak, "xp": xp, "level_number": xp // 100 + 1, "badges": badges, "cards_reviewed": reviewed,
               "next_lesson": nxt and {"id": nxt["id"], "title": nxt["title"]}})

# ---- tutor ----
async def tutor_endpoint(request):
    u = current_user(request)
    with connect() as c:
        if request.method == "DELETE":
            c.execute("DELETE FROM tutor_messages WHERE user_id=?", (u["id"],))
            return ok([])
        if request.method == "GET":
            rows = c.execute("SELECT role,content,sources,mode FROM tutor_messages WHERE user_id=? ORDER BY id", (u["id"],)).fetchall()
            return ok([{**dict(r), "sources": json.loads(r["sources"])} for r in rows])
    limit(request, f"tutor{u['id']}", 20)
    d = await body(request, Ask)
    with connect() as c:
        rows = c.execute("SELECT role,content FROM tutor_messages WHERE user_id=? AND mode='ai' ORDER BY id DESC LIMIT 6", (u["id"],)).fetchall()
    history = []
    for r in reversed(rows):
        history.append({"role": r["role"], "content": r["content"]})
    while history and history[0]["role"] != "user":
        history.pop(0)
    reply = tutor.answer(d.question, u["level"], history)
    with connect() as c:
        c.execute("INSERT INTO tutor_messages(user_id,role,content,mode) VALUES (?,?,?,?)", (u["id"], "user", d.question, reply["mode"]))
        c.execute("INSERT INTO tutor_messages(user_id,role,content,sources,mode) VALUES (?,?,?,?,?)",
                  (u["id"], "assistant", reply["content"], json.dumps(reply["sources"]), reply["mode"]))
        touch(c, u["id"])
    return ok({"role": "assistant", **reply})

async def http_error(request, exc):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)

DIST = ROOT / "apps" / "web" / "dist"
V = "/api/v1"
routes = [
    Route(V + "/auth/register", register, methods=["POST"]),
    Route(V + "/auth/login", login, methods=["POST"]),
    Route(V + "/auth/logout", logout, methods=["POST"]),
    Route(V + "/users/me", me, methods=["GET", "PATCH", "DELETE"]),
    Route(V + "/lessons", static_list(content.LESSONS)),
    Route(V + "/diseases", static_list(content.DISEASES)),
    Route(V + "/risks", static_list(content.RISKS)),
    Route(V + "/glossary", static_list(content.GLOSSARY)),
    Route(V + "/progress", progress),
    Route(V + "/progress/lessons/{lesson_id}", complete_lesson, methods=["POST"]),
    Route(V + "/quizzes/attempts", quiz_start, methods=["POST"]),
    Route(V + "/quizzes/attempts/{attempt_id:int}", quiz_submit, methods=["POST"]),
    Route(V + "/flashcards/due", cards_due),
    Route(V + "/flashcards/reviews", card_review, methods=["POST"]),
    Route(V + "/laboratory/{experiment_id}", experiment, methods=["POST"]),
    Route(V + "/tutor", tutor_endpoint, methods=["GET", "POST", "DELETE"]),
]
if DIST.exists():
    routes.append(Mount("/", StaticFiles(directory=DIST, html=True)))

migrate()
app = Starlette(routes=routes, exception_handlers={HTTPException: http_error})
'''

# ==========================================================================================
# FILE: backend/app/security.py
# ==========================================================================================
FILES['backend/app/security.py'] = r'''import base64, hashlib, hmac, os, secrets, time
import jwt
from .db import db_path

def _secret() -> str:
    env = os.environ.get("HEARTRISK_SECRET")
    if env:
        return env
    f = db_path().parent / "secret.key"
    if not f.exists():
        f.write_text(secrets.token_hex(32))
        f.chmod(0o600)
    return f.read_text().strip()

def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    key = hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1)
    return base64.b64encode(salt).decode() + "$" + base64.b64encode(key).decode()

def verify_password(pw: str, stored: str) -> bool:
    salt, key = (base64.b64decode(x) for x in stored.split("$"))
    return hmac.compare_digest(key, hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1))

def make_token(user_id: int, version: int) -> str:
    return jwt.encode({"sub": str(user_id), "v": version, "exp": int(time.time()) + 7 * 86400}, _secret(), algorithm="HS256")

def read_token(token: str) -> dict:
    return jwt.decode(token, _secret(), algorithms=["HS256"])

_hits: dict[str, list[float]] = {}
def allow(key: str, limit: int, window: int = 60) -> bool:
    """In-memory sliding-window limiter (single process only)."""
    now = time.time()
    hits = [t for t in _hits.get(key, []) if now - t < window]
    ok = len(hits) < limit
    if ok:
        hits.append(now)
    _hits[key] = hits
    return ok
'''

# ==========================================================================================
# FILE: backend/app/tutor.py
# ==========================================================================================
FILES['backend/app/tutor.py'] = r'''"""Retrieval-augmented tutor: BM25 retrieval over the bundled content, then an optional LLM."""
import json, math, os, re, urllib.request
from collections import Counter
from .content import LESSONS, DISEASES, RISKS, GLOSSARY

STOP = set("a an the is are was were be of to and or in on for with what how why does do did i me my you it its "
           "that this can please explain tell about between".split())

def tokens(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z]+", text.lower()):
        if w in STOP:
            continue
        out.append(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith(("is", "us", "ss")) else w)
    return out

def build_docs(level: str) -> list[dict]:
    docs = []
    for l in LESSONS:
        docs.append(dict(id=l["id"], title=l["title"], link=f"#/academy/{l['id']}", refs=l["references"],
                         text=l["body"][level] + " " + " ".join(l["facts"])))
    for d in DISEASES:
        docs.append(dict(id=d["id"], title=d["title"], link=f"#/diseases/{d['id']}", refs=d["references"],
                         text=f"{d['definition']} Causes: {d['causes']} Mechanism: {d['mechanism']} Symptoms: {d['symptoms']} Prevention: {d['prevention']}"))
    for r in RISKS:
        docs.append(dict(id=r["id"], title=r["title"], link="#/prevention", refs=r["references"], text=f"{r['how']} {r['action']}"))
    for g in GLOSSARY:
        docs.append(dict(id="term-" + g["term"], title=g["term"], link="#/glossary", refs=[],
                         text=g["advanced"] if level == "advanced" else g["simple"]))
    return docs

def retrieve(question: str, level: str, k: int = 3) -> list[dict]:
    docs = build_docs(level)
    bags = [Counter(tokens((d["title"] + " ") * 3 + d["text"])) for d in docs]
    avg = sum(sum(b.values()) for b in bags) / len(bags)
    scored = []
    q = set(tokens(question))
    df = {t: sum(1 for b in bags if t in b) for t in q}
    for d, b in zip(docs, bags):
        n = sum(b.values())
        s = sum(math.log(1 + (len(docs) - df[t] + 0.5) / (df[t] + 0.5)) * b[t] * 2.2 / (b[t] + 1.2 * (0.25 + 0.75 * n / avg))
                for t in q if b[t])
        if s > 1.5:
            scored.append((s, d))
    return [d for _, d in sorted(scored, key=lambda x: -x[0])[:k]]

PERSONAL = r"\b(i|i'm|im|my|me|he|she|someone|friend|mum|mom|dad|father|mother)\b"
URGENT = r"(chest (pain|pressure|tightness)|can'?t breathe|trouble breathing|short(ness)? of breath|faint(ed|ing)?|passed out|collapsed|face (is )?droop|slurred|arm (is )?(weak|numb)|heart (is )?racing)"
EMERGENCY = ("This may be an emergency. Call 112 (Ghana) or your local emergency number now, or get to the nearest "
             "hospital. Tell an adult or someone nearby. I am an educational tool, not a healthcare professional, and I cannot assess you.")
NOT_CLINICAL = ("I can't assess, diagnose or advise on a personal health concern. Please speak to a qualified healthcare "
                "professional. I can explain the general science.")

def safety_check(q: str) -> str | None:
    low = q.lower()
    if re.search(PERSONAL, low) and re.search(URGENT, low):
        return "emergency"
    if re.search(r"\b(do i have|am i (having|at risk)|should i (take|stop)|diagnose me|my (blood pressure|cholesterol|ecg) is)\b", low):
        return "personal"
    return None

def call_llm(question, level, docs, history) -> str | None:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    context = "\n\n".join(f"[{i+1}] {d['title']}: {d['text']}" for i, d in enumerate(docs))
    system = (f"You are HeartRisk AI, an educational cardiovascular tutor for a {level} student. You are not a healthcare "
              "professional: never diagnose, treat or predict a person's disease. Answer from the numbered SOURCES and cite "
              "them like [1]. If they do not cover the question, say so.\n\nSOURCES:\n" + context)
    body = json.dumps({"model": os.environ.get("HEARTRISK_LLM_MODEL", "claude-haiku-5-5"), "max_tokens": 700,
                       "system": system, "messages": history + [{"role": "user", "content": question}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            data = json.load(r)
        return "".join(b.get("text", "") for b in data["content"]) or None
    except Exception as e:  # reported to the user as retrieval mode, never faked
        print("LLM call failed:", type(e).__name__, e)
        return None

def answer(question: str, level: str, history: list[dict]) -> dict:
    flag = safety_check(question)
    if flag == "emergency":
        return dict(content=EMERGENCY, sources=[], mode="safety")
    if flag == "personal":
        return dict(content=NOT_CLINICAL, sources=[], mode="safety")
    docs = retrieve(question, level)
    if not docs:
        return dict(content="I couldn't find that in the approved lessons. Try naming a heart structure, process or condition.",
                    sources=[], mode="no-match")
    sources = [dict(title=d["title"], link=d["link"], refs=d["refs"]) for d in docs]
    text = call_llm(question, level, docs, history)
    if text:
        return dict(content=text, sources=sources, mode="ai")
    body = "\n\n".join(f"{d['title']}: {d['text']}" for d in docs[:2])
    return dict(content=body, sources=sources, mode="lesson-search")
'''

# ==========================================================================================
# FILE: backend/migrations/001_init.sql
# ==========================================================================================
FILES['backend/migrations/001_init.sql'] = r'''CREATE TABLE users (
  id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
  password_hash TEXT NOT NULL, level TEXT NOT NULL DEFAULT 'beginner',
  token_version INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE student_progress (
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, lesson_id TEXT NOT NULL,
  completed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (user_id, lesson_id));
CREATE TABLE quiz_attempts (
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  topic TEXT NOT NULL, question_ids TEXT NOT NULL, time_limit INTEGER,
  started_at REAL NOT NULL, submitted_at TEXT, score INTEGER, total INTEGER NOT NULL);
CREATE TABLE student_answers (
  attempt_id INTEGER NOT NULL REFERENCES quiz_attempts(id) ON DELETE CASCADE,
  question_id INTEGER NOT NULL, answer TEXT NOT NULL, correct INTEGER NOT NULL,
  PRIMARY KEY (attempt_id, question_id));
CREATE TABLE flashcard_reviews (
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, card_id TEXT NOT NULL,
  repetitions INTEGER NOT NULL, interval_days INTEGER NOT NULL, ease REAL NOT NULL,
  due_date TEXT NOT NULL, PRIMARY KEY (user_id, card_id));
CREATE TABLE experiment_attempts (
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, experiment_id TEXT NOT NULL,
  observation TEXT NOT NULL, completed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (user_id, experiment_id));
CREATE TABLE tutor_messages (
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  role TEXT NOT NULL, content TEXT NOT NULL, sources TEXT NOT NULL DEFAULT '[]', mode TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE activity (
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, day TEXT NOT NULL,
  PRIMARY KEY (user_id, day));
CREATE INDEX idx_attempts_user ON quiz_attempts(user_id);
CREATE INDEX idx_messages_user ON tutor_messages(user_id);
'''

# ==========================================================================================
# FILE: backend/tests/e2e.py
# ==========================================================================================
FILES['backend/tests/e2e.py'] = r'''"""Browser test. Start the server first, then: python backend/tests/e2e.py [screenshot_dir]"""
import sys, time
from playwright.sync_api import sync_playwright, expect

BASE, OUT = "http://127.0.0.1:8000", sys.argv[1] if len(sys.argv) > 1 else "/tmp"
with sync_playwright() as p:
    page = p.chromium.launch().new_page(viewport={"width": 390, "height": 844})
    errors = []
    page.on("pageerror", lambda e: (errors.append(str(e)), print("PAGEERROR", page.url, e)))
    page.goto(BASE); page.screenshot(path=f"{OUT}/landing.png")
    page.click("text=Create free account")
    page.fill("input[autocomplete=name]", "Kofi"); page.fill("input[type=email]", f"k{time.time_ns()}@x.com")
    page.fill("input[type=password]", "s3cret-pass"); page.check("input[type=checkbox]"); page.click("button:text('Register')")
    expect(page.locator("h1")).to_contain_text("Welcome, Kofi")

    page.goto(BASE + "/#/academy/heart-valves"); page.click("text=Mark lesson complete")
    expect(page.locator("button:text('✓ Completed')")).to_be_visible()
    page.click("text=Start questions")
    for fs in page.locator("fieldset").all():
        (fs.locator("input[type=radio]").first.check() if fs.locator("input[type=radio]").count() else fs.locator("input").fill("x"))
    page.click("text=Submit answers"); expect(page.locator("h3:has-text('Score:')")).to_be_visible()

    page.goto(BASE + "/#/lab"); canvas = page.locator("canvas.heart"); expect(canvas).to_be_visible(); page.wait_for_timeout(500)
    before = canvas.screenshot()
    box = canvas.bounding_box(); cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(cx, cy); page.mouse.down(); page.mouse.move(cx + 120, cy + 20, steps=5); page.mouse.up(); page.wait_for_timeout(300)
    assert canvas.screenshot() != before, "rotation did not redraw"
    page.click("button:text('Reset')"); page.select_option("select", "aorta")
    expect(page.locator(".card h3")).to_have_text("Aorta"); page.wait_for_timeout(300)
    canvas.scroll_into_view_if_needed(); page.screenshot(path=f"{OUT}/heart.png")

    for lab in ["circulation", "ecg", "bp", "plaque", "heartrate"]:
        page.goto(f"{BASE}/#/lab/{lab}"); expect(page.locator("h2")).to_be_visible(), (errors, lab)
    page.goto(BASE + "/#/lab/ecg"); page.screenshot(path=f"{OUT}/ecg.png")
    page.click("text=Start questions")
    for fs in page.locator("fieldset").all(): fs.locator("input[type=radio]").first.check()
    page.click("text=Submit answers"); expect(page.locator("h3:has-text('Score:')")).to_be_visible()
    page.fill("textarea", "Faster rates bring the R waves closer."); page.click("text=Complete experiment")
    expect(page.locator("text=Experiment recorded.")).to_be_visible()

    page.goto(BASE + "/#/flashcards"); page.click("button.flash"); page.click("button:text('Good')")
    page.goto(BASE + "/#/tutor"); page.fill("input[aria-label='Your question']", "What does the mitral valve do?"); page.click("button:text('Ask')")
    expect(page.locator("text=Lesson excerpts")).to_be_visible()
    for r in ["diseases", "diseases/stroke", "prevention", "assess", "glossary", "profile"]:
        page.goto(f"{BASE}/#/{r}"); expect(page.locator("h1")).to_be_visible()
    page.goto(BASE + "/#/home"); expect(page.locator("text=Experiments")).to_be_visible(); page.wait_for_timeout(300)
    page.screenshot(path=f"{OUT}/dashboard.png", full_page=True)
    overflow = page.evaluate("document.documentElement.scrollWidth - innerWidth")
    assert not errors, errors
    assert overflow <= 0, f"horizontal overflow {overflow}"
    print("E2E PASSED")
'''

# ==========================================================================================
# FILE: backend/tests/test_api.py
# ==========================================================================================
FILES['backend/tests/test_api.py'] = r'''import os, tempfile
os.environ["HEARTRISK_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
os.environ.pop("ANTHROPIC_API_KEY", None)
import pytest
from starlette.testclient import TestClient
from backend.app.main import app, sm2
from backend.app import content, security, tutor

client = TestClient(app)
V = "/api/v1"

@pytest.fixture(autouse=True)
def reset_limits():
    security._hits.clear()

def signup(email):
    r = client.post(V + "/auth/register", json={"email": email, "name": "Ama", "password": "s3cret-pass", "consent": True})
    assert r.status_code == 201, r.text
    return {"authorization": "Bearer " + r.json()["data"]["token"]}

def test_auth():
    signup("a@x.com")
    assert client.post(V + "/auth/register", json={"email": "A@x.com", "name": "B", "password": "s3cret-pass", "consent": True}).status_code == 409
    assert client.post(V + "/auth/register", json={"email": "b@x.com", "name": "B", "password": "short", "consent": True}).status_code == 422
    assert client.post(V + "/auth/register", json={"email": "c@x.com", "name": "B", "password": "s3cret-pass", "consent": False}).status_code == 422
    assert client.post(V + "/auth/login", json={"email": "a@x.com", "password": "nope-nope"}).status_code == 401
    assert client.post(V + "/auth/login", json={"email": "a@x.com", "password": "s3cret-pass"}).status_code == 200
    assert client.get(V + "/progress").status_code == 401

def test_logout_revokes_and_delete_removes():
    h = signup("d@x.com")
    client.post(V + "/progress/lessons/heart-valves", headers=h)
    assert client.post(V + "/auth/logout", headers=h).status_code == 200
    assert client.get(V + "/users/me", headers=h).status_code == 401
    h = signup("e@x.com")
    assert client.delete(V + "/users/me", headers=h).status_code == 200
    assert client.get(V + "/users/me", headers=h).status_code == 401

def test_quiz_graded_on_server_and_persisted():
    h = signup("q@x.com")
    r = client.post(V + "/quizzes/attempts", headers=h, json={"topic": "anatomy", "count": 3}).json()["data"]
    assert all("answer" not in q and "explanation" not in q for q in r["questions"])
    answers = {q["id"]: content.QUESTION_BY_ID[q["id"]]["answer"] for q in r["questions"]}
    url = f"{V}/quizzes/attempts/{r['attempt_id']}"
    assert client.post(url, headers=h, json={"answers": answers}).json()["data"]["score"] == 3
    assert client.post(url, headers=h, json={"answers": answers}).status_code == 409
    assert client.post(url, headers=signup("other@x.com"), json={"answers": answers}).status_code == 404
    p = client.get(V + "/progress", headers=h).json()["data"]
    assert p["mastery"]["anatomy"] == 100 and p["xp"] == 30 and "Perfect quiz" in p["badges"] and p["streak"] == 1

def test_lab_needs_questions_first():
    h = signup("l@x.com")
    obs = {"observation": "The R waves get closer together."}
    assert client.post(V + "/laboratory/ecg", headers=h, json=obs).status_code == 409
    r = client.post(V + "/quizzes/attempts", headers=h, json={"topic": "lab-ecg"}).json()["data"]
    client.post(f"{V}/quizzes/attempts/{r['attempt_id']}", headers=h, json={"answers": {}})
    assert client.post(V + "/laboratory/ecg", headers=h, json=obs).status_code == 200

def test_spaced_repetition():
    assert sm2(0, 0, 2.5, 4)[:2] == (1, 1)
    assert sm2(1, 1, 2.5, 4)[:2] == (2, 6)
    assert sm2(2, 6, 2.5, 4)[1] == 15
    assert sm2(5, 40, 2.5, 1)[:2] == (0, 1)
    h = signup("f@x.com")
    before = client.get(V + "/flashcards/due", headers=h).json()["data"]["due_count"]
    client.post(V + "/flashcards/reviews", headers=h, json={"card_id": content.CARDS[0]["id"], "quality": 4})
    assert client.get(V + "/flashcards/due", headers=h).json()["data"]["due_count"] == before - 1

def test_tutor_retrieval_and_safety():
    assert tutor.retrieve("What does the mitral valve do?", "beginner")
    h = signup("t@x.com")
    ask = lambda q: client.post(V + "/tutor", headers=h, json={"question": q}).json()["data"]
    a = ask("How does atherosclerosis develop?")
    assert a["mode"] == "lesson-search" and a["sources"]
    assert ask("I have chest pain right now")["mode"] == "safety"
    assert "112" in ask("my dad collapsed")["content"]
    assert ask("Do I have hypertension?")["mode"] == "safety"
    assert ask("zebra spaceship")["mode"] == "no-match"
    assert len(client.get(V + "/tutor", headers=h).json()["data"]) == 10

def test_content_integrity():
    assert len(content.DISEASES) == 10 and len(content.RISKS) == 11
    for q in content.QUESTIONS:
        assert q["type"] == "fill" or q["answer"] in q["options"], q
'''

# ==========================================================================================
# FILE: content/make_content.py
# ==========================================================================================
FILES['content/make_content.py'] = r'''"""Source of all educational content. Run: python content/make_content.py
Content is DRAFT and has NOT been reviewed by a medical professional."""
import json, pathlib

OUT = pathlib.Path(__file__).parent
WHO = {"title": "WHO: Cardiovascular diseases (fact sheet)", "url": "https://www.who.int/news-room/fact-sheets/detail/cardiovascular-diseases-(cvds)"}
WHOH = {"title": "WHO: Hypertension", "url": "https://www.who.int/health-topics/hypertension"}
NHS = {"title": "NHS: Cardiovascular disease", "url": "https://www.nhs.uk/conditions/cardiovascular-disease/"}
CHD = {"title": "NHS: Coronary heart disease", "url": "https://www.nhs.uk/conditions/coronary-heart-disease/causes/"}
VALVE = {"title": "NHS: Heart valve disease", "url": "https://www.nhs.uk/conditions/heart-valve-disease/"}
CONG = {"title": "NHS: Congenital heart disease", "url": "https://www.nhs.uk/conditions/congenital-heart-disease/"}
HF = {"title": "NHS: Heart failure", "url": "https://www.nhs.uk/conditions/heart-failure/"}

def L(id, module, title, objectives, beginner, intermediate, advanced, terms, facts, refs=(NHS,)):
    return dict(id=id, module=module, title=title, objectives=objectives,
                body={"beginner": beginner, "intermediate": intermediate, "advanced": advanced},
                terms=terms, facts=facts, references=list(refs))

A, P = "Heart Anatomy", "Cardiovascular Physiology"
lessons = [
 L("heart-overview", A, "Heart overview",
   ["Say where the heart is and what it does", "Name its two sides"],
   "The heart is a muscular pump, about the size of your fist, in the chest between the lungs and tilted to the left. The right side sends blood to the lungs. The left side sends blood to the rest of the body.",
   "The heart is a four-chambered pump in the mediastinum. It is two pumps working in series: the right heart drives the low-pressure pulmonary circuit and the left heart drives the high-pressure systemic circuit. A double sac, the pericardium, surrounds it.",
   "Because the two circuits are in series, average left and right ventricular outputs must match. The left ventricle has a thicker wall because it ejects against systemic resistance. The fibrous skeleton supports the valves and electrically separates atria from ventricles.",
   ["mediastinum", "pericardium"], ["The apex points down and to the left.", "Both sides beat together."]),
 L("heart-chambers", A, "The four chambers",
   ["Name the four chambers", "Trace blood through them in order"],
   "There are four rooms: two atria on top that receive blood, and two ventricles below that pump it out. Order: right atrium, right ventricle, lungs, left atrium, left ventricle, body.",
   "The right atrium receives deoxygenated blood from the venae cavae and coronary sinus. The right ventricle pumps it to the pulmonary trunk. The left atrium receives oxygenated blood from the pulmonary veins and the left ventricle pumps it into the aorta. Septa separate right from left.",
   "Ventricular filling is mostly passive; atrial contraction adds a late fraction that matters more at high heart rates or with stiff ventricles. The left ventricle is roughly conical with a thick wall; the right wraps around it as a thinner crescent.",
   ["atrium", "ventricle", "septum"], ["The left ventricle has the thickest wall."]),
 L("heart-valves", A, "Heart valves",
   ["Name the four valves", "Explain why valves matter"],
   "Valves are one-way doors. They keep blood moving forward. The 'lub-dub' sound is mainly valves closing.",
   "Atrioventricular valves: tricuspid (right) and mitral (left). Semilunar valves: pulmonary and aortic. The first sound (S1) is AV valve closure and the second (S2) is semilunar closure.",
   "Valves open and close passively with pressure gradients. Chordae tendineae and papillary muscles do not open AV valves; they stop the leaflets prolapsing during systole. Stenosis obstructs forward flow; regurgitation allows backflow.",
   ["mitral", "tricuspid", "semilunar"], ["The mitral valve normally has two leaflets."], (VALVE,)),
 L("great-vessels", A, "Aorta, venae cavae and pulmonary vessels",
   ["Identify the great vessels", "Say which carry oxygen-rich blood"],
   "Big tubes connect to the heart. The venae cavae bring blood back from the body. Pulmonary arteries take it to the lungs. Pulmonary veins bring it back. The aorta takes it to the body.",
   "Arteries carry blood away from the heart; veins carry it towards the heart. So pulmonary arteries carry deoxygenated blood and pulmonary veins carry oxygenated blood. The superior vena cava drains the upper body and the inferior vena cava the lower body.",
   "The elastic aorta stretches in systole and recoils in diastole, smoothing flow and supporting diastolic pressure (the Windkessel effect). Arterial stiffening with age tends to raise systolic and pulse pressure.",
   ["aorta", "vena cava"], ["Artery and vein describe direction, not oxygen content."]),
 L("heart-wall", A, "Layers of the heart wall",
   ["Name the three layers", "State the role of each"],
   "The wall has three layers: an outer covering, a thick muscle in the middle, and a smooth inner lining.",
   "Epicardium (outer), myocardium (muscle, does the pumping) and endocardium (inner lining, also covering the valves).",
   "Cardiomyocytes are linked by intercalated discs containing desmosomes for mechanical strength and gap junctions for electrical coupling, so the myocardium contracts as a functional syncytium.",
   ["epicardium", "myocardium", "endocardium"], ["Myocardium is the thickest layer."]),
 L("coronary-circulation", A, "Coronary circulation",
   ["Explain how heart muscle gets oxygen", "Name the main coronary arteries"],
   "The heart muscle needs its own blood supply. Coronary arteries on its surface bring oxygen to it.",
   "The left and right coronary arteries arise from the aortic root. The left divides into the left anterior descending and circumflex arteries. Cardiac veins drain mostly to the coronary sinus.",
   "The left ventricle is perfused mainly in diastole because systolic compression squeezes intramural vessels. The myocardium already extracts much of the oxygen delivered, so extra demand is met chiefly by increasing flow.",
   ["coronary artery", "coronary sinus"], ["Fast heart rates shorten diastole."], (CHD,)),
 L("blood-circulation", P, "Blood circulation",
   ["Describe double circulation"],
   "Blood goes round in two loops: heart to lungs and back, then heart to body and back.",
   "Double circulation separates gas exchange in the lungs from delivery to tissues, allowing different pressures in each loop.",
   "Flow through a vascular bed follows the pressure difference divided by resistance. Arterioles are the main site of adjustable resistance.",
   ["circulation", "capillary"], ["Capillaries are where exchange happens."]),
 L("pulmonary-circulation", P, "Pulmonary circulation",
   ["Trace blood to the lungs and back"],
   "Blood goes to the lungs to pick up oxygen and drop off carbon dioxide.",
   "Right ventricle, pulmonary trunk, pulmonary arteries, lung capillaries around alveoli, pulmonary veins, left atrium.",
   "It is a low-resistance, low-pressure circuit. Unlike systemic vessels, pulmonary arterioles constrict in low oxygen, diverting blood to better-ventilated regions.",
   ["alveoli"], ["Gas exchange occurs by diffusion."]),
 L("systemic-circulation", P, "Systemic circulation",
   ["Trace blood around the body"],
   "The left side pumps oxygen-rich blood to the whole body, which returns oxygen-poor.",
   "Left ventricle, aorta, arteries, arterioles, capillaries, venules, veins, venae cavae, right atrium.",
   "Veins hold most of the blood volume. Venous return is helped by the skeletal muscle pump, the respiratory pump and venous valves.",
   ["arteriole", "venule"], ["Veins act as a blood reservoir."]),
 L("cardiac-cycle", P, "The cardiac cycle",
   ["Define systole and diastole"],
   "Each beat has a squeeze (systole) and a relax-and-fill (diastole).",
   "Phases: atrial systole, isovolumetric ventricular contraction, ejection, isovolumetric relaxation, passive filling.",
   "In isovolumetric phases all valves are closed, so pressure changes without volume change. Stroke volume is end-diastolic volume minus end-systolic volume.",
   ["systole", "diastole"], ["At rest diastole lasts longer than systole."]),
 L("heartbeat", P, "Heartbeat",
   ["Explain what sets the rhythm"],
   "Your heart has its own natural pacemaker. A typical adult resting rate is about 60 to 100 beats per minute; trained athletes are often lower.",
   "The sinoatrial node sets the rate. The autonomic nervous system adjusts it: sympathetic activity speeds it, parasympathetic (vagal) activity slows it.",
   "SA node cells have no stable resting potential; their slow diastolic depolarisation reaches threshold by itself. Autonomic input changes the slope of that depolarisation.",
   ["sinoatrial node"], ["The heart can beat without nerve signals from the brain."]),
 L("cardiac-output", P, "Cardiac output",
   ["Calculate cardiac output"],
   "Cardiac output is how much blood the heart pumps each minute.",
   "Cardiac output = heart rate x stroke volume. Example: 70 beats/min x 70 mL = 4.9 L/min.",
   "Stroke volume depends on preload, contractility and afterload. The Frank-Starling mechanism means greater filling stretches fibres and increases force, within limits.",
   ["stroke volume", "preload", "afterload"], ["Resting output is roughly 5 L/min in adults."]),
 L("conduction-system", P, "Electrical conduction system",
   ["Order the conduction pathway"],
   "A spark starts at the top of the heart and spreads down, telling it when to squeeze.",
   "SA node, atria, AV node, bundle of His, bundle branches, Purkinje fibres, ventricles.",
   "AV nodal delay allows ventricular filling. Fast Purkinje conduction synchronises ventricular contraction. On an ECG, P is atrial depolarisation, QRS ventricular depolarisation and T ventricular repolarisation.",
   ["AV node", "Purkinje fibres"], ["The AV node pauses the signal briefly."]),
 L("blood-pressure", P, "Blood pressure fundamentals",
   ["Explain systolic and diastolic pressure"],
   "Blood pressure is the push of blood on artery walls. Two numbers: the higher is when the heart squeezes, the lower is when it rests.",
   "Written systolic/diastolic in mmHg, for example 120/80. Readings vary with activity, stress and technique, so one reading does not establish hypertension.",
   "Mean arterial pressure is approximately diastolic + one third of pulse pressure at resting heart rates, and relates to cardiac output x systemic vascular resistance. Baroreceptors and the renin-angiotensin-aldosterone system regulate it over short and long timescales.",
   ["systolic", "diastolic", "mmHg"], ["High blood pressure often causes no symptoms."], (WHOH,)),
]

WARN = "Warning signs such as chest pain or pressure, sudden breathlessness, fainting, or face drooping, arm weakness or speech difficulty need emergency help at once (112 in Ghana, or your local number)."
def D(id, title, definition, causes, mechanism, risk, effects, symptoms, prevention, treatment, terms, refs):
    return dict(id=id, title=title, definition=definition, causes=causes, mechanism=mechanism, risk_factors=risk,
                effects=effects, symptoms=symptoms, warning=WARN, prevention=prevention, treatment=treatment,
                terms=terms, references=list(refs) + [WHO])
diseases = [
 D("coronary-artery-disease", "Coronary artery disease", "Narrowing or blockage of the arteries that supply the heart muscle.", "Mostly atherosclerosis.", "Plaque builds in the artery wall and limits flow; a plaque can rupture and a clot can form.", "High blood pressure, high LDL cholesterol, smoking, diabetes, inactivity, age, family history.", "Heart muscle receives too little oxygen, especially during exertion.", "Chest pain or tightness on effort, breathlessness; some people have none.", "Not smoking, activity, healthy eating, controlling pressure, lipids and glucose.", "Lifestyle change, medicines, and in some cases stents or bypass surgery, decided by clinicians.", ["angina", "ischaemia"], [CHD]),
 D("hypertension", "Hypertension", "Blood pressure that stays persistently high.", "Often no single cause; sometimes kidney or hormone disorders or medicines.", "Raised vascular resistance and stiff arteries increase the load on the heart and damage vessel walls.", "High salt intake, excess weight, alcohol, inactivity, age, family history.", "Raises risk of stroke, heart disease, heart failure and kidney damage.", "Usually none. Only measurement can detect it.", "Less salt, activity, healthy weight, limiting alcohol, regular checks.", "Lifestyle measures and medicines prescribed and monitored by a clinician.", ["systolic", "diastolic"], [WHOH]),
 D("heart-failure", "Heart failure", "The heart cannot pump well enough for the body's needs. It does not mean the heart has stopped.", "Coronary disease, hypertension, cardiomyopathy, valve disease.", "Weak pumping or stiff filling; hormonal compensation retains fluid and strains the heart further.", "Previous heart attack, hypertension, diabetes.", "Fluid can collect in lungs and legs.", "Breathlessness, tiredness, swollen ankles.", "Treating blood pressure and coronary disease, not smoking.", "Medicines, devices and monitoring under specialist care.", ["ejection fraction", "oedema"], [HF]),
 D("arrhythmias", "Arrhythmias", "Abnormal heart rhythms: too fast, too slow or irregular.", "Heart disease, electrolyte disturbance, some drugs, inherited conditions.", "Abnormal impulse formation or re-entry circuits in the conduction system.", "Age, heart disease, hypertension, thyroid disease, alcohol.", "May reduce output; atrial fibrillation raises stroke risk.", "Palpitations, dizziness, fainting, breathlessness.", "Managing risk factors; limiting alcohol and stimulants.", "Ranges from observation to medicines, ablation or pacemakers.", ["fibrillation", "bradycardia", "tachycardia"], [NHS]),
 D("atherosclerosis", "Atherosclerosis", "Build-up of fatty, inflammatory plaque inside artery walls.", "Long-term injury to the artery lining with cholesterol deposition.", "LDL enters the wall, is modified, attracts immune cells that become foam cells; a fibrous cap forms over a lipid core.", "Smoking, high LDL, hypertension, diabetes.", "Narrows arteries of the heart, brain or legs.", "Often silent until flow is badly limited or a clot forms.", "Not smoking, activity, healthy diet, managing lipids.", "Risk-factor control, medicines such as statins, procedures where needed.", ["plaque", "foam cell", "endothelium"], [NHS]),
 D("myocardial-infarction", "Myocardial infarction (heart attack)", "Death of heart muscle because its blood supply is blocked.", "Usually a clot on a ruptured coronary plaque.", "Without oxygen, cells are injured within minutes; delay means more muscle lost.", "Same as coronary artery disease.", "Can cause dangerous rhythms and heart failure.", "Chest pain or pressure that may spread to arm, jaw or back, sweating, nausea, breathlessness. Symptoms can be subtle.", "Controlling risk factors.", "Emergency treatment to reopen the artery. Time matters.", ["infarction", "troponin"], [CHD]),
 D("stroke", "Stroke", "Brain injury from interrupted blood supply or bleeding.", "Ischaemic: a blocked artery. Haemorrhagic: a burst vessel.", "Brain cells deprived of oxygen die quickly.", "Hypertension, atrial fibrillation, smoking, diabetes.", "Loss of movement, speech or other brain functions.", "FAST: Face drooping, Arm weakness, Speech difficulty, Time to call emergency services.", "Controlling blood pressure, not smoking, treating atrial fibrillation.", "Emergency hospital care; type must be established before treatment.", ["ischaemic", "haemorrhagic"], [NHS]),
 D("congenital-heart-disease", "Congenital heart conditions", "Heart structure problems present from birth.", "Often unknown; genetics, some maternal infections, medicines or diabetes.", "Development is altered, for example a hole in a septum or a narrowed valve.", "Family history, certain genetic syndromes.", "Varies from minor to serious altered blood flow.", "Bluish skin, poor feeding, breathlessness; some are found only in adulthood.", "Antenatal care and vaccination reduce some risks; many cannot be prevented.", "Monitoring, catheter procedures or surgery.", ["septal defect", "cyanosis"], [CONG]),
 D("cardiomyopathies", "Cardiomyopathies", "Diseases of the heart muscle.", "Genetic, infection, alcohol, or unknown.", "Muscle becomes dilated, thickened or stiff, impairing pumping or filling.", "Family history, heavy alcohol use.", "Can lead to heart failure or arrhythmias.", "Breathlessness, swelling, palpitations, fainting.", "Family screening where advised; avoiding heavy alcohol.", "Medicines, devices, and rarely transplant.", ["dilated", "hypertrophic"], [NHS]),
 D("valve-disease", "Valvular heart disease", "One or more valves do not open or close properly.", "Ageing and calcification, rheumatic heart disease, congenital defects, infection.", "Stenosis obstructs flow; regurgitation leaks backwards; chambers work harder.", "Age, untreated streptococcal throat infection leading to rheumatic fever.", "Chamber enlargement or thickening, heart failure.", "Breathlessness, chest pain, fatigue, fainting; may be silent.", "Prompt treatment of streptococcal infections.", "Monitoring, medicines, valve repair or replacement.", ["stenosis", "regurgitation"], [VALVE]),
]

def R(id, title, how, action, scenario):
    return dict(id=id, title=title, how=how, action=action, scenario=scenario, references=[WHO, NHS])
def S(q, options, answer, why): return dict(question=q, options=options, answer=answer, why=why)
risks = [
 R("blood-pressure", "Blood pressure", "Persistently high pressure injures artery linings and thickens the heart wall.", "Have it measured; follow professional advice.", S("A fictional student says 'I feel fine, so my pressure must be normal.'", ["Correct", "Not reliable"], 1, "High blood pressure usually has no symptoms.")),
 R("cholesterol", "Cholesterol", "Excess LDL cholesterol contributes to plaque.", "Healthy eating, activity, testing when advised.", S("Which particle is most linked to plaque formation?", ["LDL", "HDL"], 0, "LDL carries cholesterol into artery walls.")),
 R("diabetes", "Diabetes", "High glucose damages vessels over time.", "Screening, glucose control, activity.", S("Does diabetes affect blood vessels?", ["No", "Yes"], 1, "It raises cardiovascular risk.")),
 R("smoking", "Smoking", "Damages the artery lining, raises clotting and lowers oxygen delivery.", "Not starting; getting help to stop.", S("A fictional adult smokes 'only a few' a day.", ["That is safe", "Still harmful"], 1, "No level of smoking is safe.")),
 R("inactivity", "Physical inactivity", "Inactivity worsens pressure, weight and glucose handling.", "Regular movement; adults are advised about 150 minutes of moderate activity a week.", S("Which counts as moderate activity?", ["Brisk walking", "Watching football"], 0, "Brisk walking raises heart rate and breathing.")),
 R("nutrition", "Nutrition", "Diets high in salt, sugar and unhealthy fats raise risk.", "More vegetables, fruit, legumes and whole grains; less salt.", S("Which habit lowers salt intake?", ["Adding extra seasoning cubes", "Using herbs and spices instead"], 1, "Many seasoning cubes are high in salt.")),
 R("obesity", "Obesity", "Excess body fat is linked to hypertension, diabetes and abnormal lipids.", "Balanced eating and activity, with professional guidance.", S("Does one measure tell the whole health story?", ["Yes", "No"], 1, "Health involves many factors.")),
 R("stress", "Stress", "Long-term stress may raise pressure and encourage unhealthy habits.", "Rest, support, activity.", S("A healthy response to exam stress is...", ["Talking to someone and resting", "Skipping sleep"], 0, "Support and rest help.")),
 R("sleep", "Sleep", "Too little or poor sleep is associated with higher cardiovascular risk.", "Regular sleep schedule; teenagers generally need more than adults.", S("Regular short sleep is...", ["Harmless", "Associated with higher risk"], 1, "Sleep supports cardiovascular regulation.")),
 R("family-history", "Family history", "Genes and shared habits can raise risk.", "Know your family history and tell a clinician.", S("Family history means disease is certain.", ["True", "False"], 1, "It raises risk; it does not decide the outcome.")),
 R("age", "Age", "Arteries stiffen and risk rises with age.", "Healthy habits start early.", S("Can young people benefit from prevention?", ["Yes", "No"], 0, "Artery changes can begin early in life.")),
]

glossary_raw = """aorta|The body's largest artery.|The elastic artery arising from the left ventricle.
arrhythmia|An abnormal heartbeat rhythm.|A disorder of impulse formation or conduction.
arteriole|A very small artery.|The main site of adjustable vascular resistance.
atrium|An upper heart chamber that receives blood.|A low-pressure receiving chamber that primes a ventricle.
atherosclerosis|Fatty build-up in arteries.|A chronic inflammatory, lipid-driven disease of the arterial intima.
bradycardia|A slow heart rate.|Usually defined as below 60 beats per minute in adults.
tachycardia|A fast heart rate.|Usually defined as above 100 beats per minute in adults at rest.
capillary|A tiny exchange vessel.|A one-cell-thick vessel where diffusion and filtration occur.
cardiac output|Blood pumped per minute.|Heart rate multiplied by stroke volume.
diastole|The relaxing, filling phase.|The period of ventricular relaxation and filling.
systole|The squeezing phase.|The period of ventricular contraction.
endothelium|Inner lining of blood vessels.|A cell layer regulating tone, clotting and permeability.
infarction|Tissue death from lack of blood.|Necrosis caused by ischaemia.
ischaemia|Too little blood supply.|Perfusion insufficient for metabolic demand.
myocardium|Heart muscle.|The contractile middle layer of the heart wall.
pericardium|Sac around the heart.|A fibroserous sac with a lubricating cavity.
septum|Wall dividing left and right.|Interatrial and interventricular partitions.
stenosis|Narrowing.|Obstruction of flow through a valve or vessel.
regurgitation|Backward leaking.|Retrograde flow through an incompetent valve.
stroke volume|Blood pumped in one beat.|End-diastolic volume minus end-systolic volume.
vena cava|Large vein returning blood to the heart.|Superior and inferior trunks draining into the right atrium."""
glossary = [dict(zip(("term", "simple", "advanced"), line.split("|"))) for line in glossary_raw.splitlines()]

# Questions: topic|level|type|prompt|options(;)|answer|explanation
q_raw = """anatomy|beginner|mcq|How many chambers does the human heart have?|2;3;4;5|4|Two atria and two ventricles.
anatomy|beginner|mcq|Which chamber pumps blood to the body?|Right atrium;Left ventricle;Right ventricle;Left atrium|Left ventricle|The left ventricle ejects into the aorta.
anatomy|beginner|tf|Valves keep blood flowing in one direction.|True;False|True|They prevent backflow.
anatomy|intermediate|mcq|Which valve lies between the left atrium and left ventricle?|Tricuspid;Mitral;Aortic;Pulmonary|Mitral|The mitral (bicuspid) valve.
anatomy|intermediate|fill|The muscular layer of the heart wall is the ____.||myocardium|Myocardium does the contracting.
anatomy|advanced|mcq|What do the chordae tendineae mainly do?|Open the AV valves;Stop AV leaflets prolapsing;Conduct impulses;Supply blood|Stop AV leaflets prolapsing|They anchor leaflets during systole.
physiology|beginner|mcq|Where does blood pick up oxygen?|Liver;Lungs;Kidneys;Stomach|Lungs|Gas exchange happens at the alveoli.
physiology|beginner|tf|Pulmonary arteries carry oxygen-rich blood.|True;False|False|They carry oxygen-poor blood to the lungs.
physiology|intermediate|fill|Cardiac output = heart rate x ____ volume.||stroke|Stroke volume is the blood ejected per beat.
physiology|intermediate|mcq|Where does the normal heartbeat start?|AV node;SA node;Purkinje fibres;Bundle of His|SA node|The sinoatrial node is the pacemaker.
physiology|advanced|mcq|When is left ventricular muscle mainly perfused?|Systole;Diastole;Isovolumetric contraction;Ejection|Diastole|Systolic compression limits flow.
physiology|advanced|mcq|In isovolumetric contraction the valves are...|All closed;All open;Only AV open;Only semilunar open|All closed|Pressure rises with constant volume.
diseases|beginner|mcq|FAST is used to recognise...|Stroke;Asthma;Malaria;Fracture|Stroke|Face, Arm, Speech, Time.
diseases|beginner|tf|High blood pressure usually causes obvious symptoms.|True;False|False|It is often silent.
diseases|intermediate|mcq|Atherosclerosis is mainly a build-up of...|Plaque in artery walls;Air in veins;Fluid in lungs;Calcium in bones|Plaque in artery walls|Lipids and inflammatory cells accumulate.
diseases|intermediate|mcq|A valve that does not close fully causes...|Stenosis;Regurgitation;Infarction;Fibrillation|Regurgitation|Blood leaks backwards.
diseases|advanced|mcq|Which arrhythmia is strongly linked to cardioembolic stroke?|Sinus bradycardia;Atrial fibrillation;Sinus arrhythmia;First-degree AV block|Atrial fibrillation|Stasis in the atria can form clots.
prevention|beginner|mcq|Which helps protect the heart?|Smoking;Regular activity;More salt;Very little sleep|Regular activity|Activity improves cardiovascular health.
prevention|intermediate|tf|Family history guarantees a person will get heart disease.|True;False|False|It raises risk but is not certainty.
lab-circulation|beginner|mcq|Blood returning from the body enters the...|Left atrium;Right atrium;Aorta;Left ventricle|Right atrium|Via the venae cavae.
lab-circulation|beginner|tf|Pulmonary veins carry oxygenated blood.|True;False|True|They return blood from the lungs.
lab-ecg|beginner|mcq|The P wave represents...|Atrial depolarisation;Ventricular depolarisation;Ventricular repolarisation;Valve closure|Atrial depolarisation|It precedes atrial contraction.
lab-ecg|beginner|mcq|The QRS complex represents...|Atrial repolarisation only;Ventricular depolarisation;Diastole;AV valve opening|Ventricular depolarisation|Large ventricular muscle mass.
lab-bp|beginner|mcq|In 120/80, the 80 is the...|Systolic;Diastolic;Heart rate;Pulse pressure|Diastolic|Pressure while the heart relaxes.
lab-bp|intermediate|fill|For 120/80 mmHg the pulse pressure is ____ mmHg.||40|Systolic minus diastolic.
lab-plaque|intermediate|mcq|In an ideal tube, halving the radius changes flow (same pressure) to about...|One half;One quarter;One sixteenth;Double|One sixteenth|Poiseuille: flow is proportional to radius to the fourth power.
lab-plaque|beginner|tf|Plaque narrows the space where blood flows.|True;False|True|The lumen gets smaller.
lab-heartrate|beginner|mcq|During exercise heart rate usually...|Falls;Rises;Stops;Is unchanged|Rises|Muscles need more oxygen.
lab-heartrate|intermediate|mcq|HR 150 and stroke volume 100 mL gives an output of...|1.5 L/min;15 L/min;150 L/min;5 L/min|15 L/min|150 x 0.1 L."""
questions = []
for i, line in enumerate(q_raw.splitlines(), 1):
    topic, level, typ, prompt, opts, ans, why = line.split("|")
    questions.append(dict(id=i, topic=topic, level=level, type=typ, prompt=prompt,
                          options=opts.split(";") if opts else [], answer=ans, explanation=why))

cards = [dict(id=f"g-{i}", deck="Terminology", front=g["term"], back=g["simple"]) for i, g in enumerate(glossary)]
cards += [dict(id=f"q-{q['id']}", deck=q["topic"].title(), front=q["prompt"], back=f"{q['answer']}. {q['explanation']}")
          for q in questions if q["type"] == "mcq" and not q["topic"].startswith("lab") and "..." not in q["prompt"]]

for name, data in dict(lessons=lessons, diseases=diseases, risks=risks, glossary=glossary, questions=questions, cards=cards).items():
    (OUT / f"{name}.json").write_text(json.dumps(data, indent=1))
    print(name, len(data))
'''

# ==========================================================================================
# FILE: requirements.txt
# ==========================================================================================
FILES['requirements.txt'] = r'''starlette>=1.0
uvicorn>=0.30
pydantic>=2.7
PyJWT>=2.8
# tests only
pytest>=8
httpx2
'''

# ==========================================================================================
# FILE: run.py
# ==========================================================================================
FILES['run.py'] = r'''"""Start HeartRisk AI:  python run.py   then open http://localhost:8000"""
import os, uvicorn
uvicorn.run("backend.app.main:app", host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8000")))
'''

# ==========================================================================================
# FILE: API_DOCUMENTATION.md
# ==========================================================================================
FILES['API_DOCUMENTATION.md'] = r'''# API (base /api/v1)
Success: `{"data": ...}`. Failure: `{"error": "..."}`. Protected routes need `Authorization: Bearer <token>`.

| Method | Path | Auth | Body |
|---|---|---|---|
| POST | /auth/register | no | email, name, password (8+), level, consent=true |
| POST | /auth/login | no | email, password |
| POST | /auth/logout | yes | revokes all tokens |
| GET, PATCH, DELETE | /users/me | yes | PATCH: level |
| GET | /lessons, /diseases, /risks, /glossary | no | |
| GET | /progress | yes | |
| POST | /progress/lessons/{id} | yes | |
| POST | /quizzes/attempts | yes | topic, count, timed |
| POST | /quizzes/attempts/{id} | yes | answers {questionId: text} |
| GET | /flashcards/due?deck= | yes | |
| POST | /flashcards/reviews | yes | card_id, quality 0-5 |
| POST | /laboratory/{id} | yes | observation (10+ chars) |
| GET, POST, DELETE | /tutor | yes | POST: question |
'''

# ==========================================================================================
# FILE: ARCHITECTURE.md
# ==========================================================================================
FILES['ARCHITECTURE.md'] = r'''# Architecture
    React + TypeScript (apps/web)  --HTTP/JSON-->  Starlette API (backend/app)  -->  SQLite
                                                        |-- content/*.json (lessons, questions)
                                                        |-- tutor: safety check -> BM25 retrieval -> optional LLM
- One server process serves both the API and the built web app.
- Quiz answers stay on the server until an attempt is submitted.
- XP is awarded only for first-time achievements.
- Simulations run entirely in the browser.
'''

# ==========================================================================================
# FILE: CHANGELOG.md
# ==========================================================================================
FILES['CHANGELOG.md'] = r'''# Changelog
## 0.1.0 - 2026-12-13
Accounts, lessons, diseases, prevention, 3D explorer, five simulators, quizzes, flashcards, tutor, dictionary, progress.
'''

# ==========================================================================================
# FILE: DATABASE_SCHEMA.md
# ==========================================================================================
FILES['DATABASE_SCHEMA.md'] = r'''# Database schema

```sql
CREATE TABLE users (
  id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
  password_hash TEXT NOT NULL, level TEXT NOT NULL DEFAULT 'beginner',
  token_version INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE student_progress (
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, lesson_id TEXT NOT NULL,
  completed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (user_id, lesson_id));
CREATE TABLE quiz_attempts (
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  topic TEXT NOT NULL, question_ids TEXT NOT NULL, time_limit INTEGER,
  started_at REAL NOT NULL, submitted_at TEXT, score INTEGER, total INTEGER NOT NULL);
CREATE TABLE student_answers (
  attempt_id INTEGER NOT NULL REFERENCES quiz_attempts(id) ON DELETE CASCADE,
  question_id INTEGER NOT NULL, answer TEXT NOT NULL, correct INTEGER NOT NULL,
  PRIMARY KEY (attempt_id, question_id));
CREATE TABLE flashcard_reviews (
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, card_id TEXT NOT NULL,
  repetitions INTEGER NOT NULL, interval_days INTEGER NOT NULL, ease REAL NOT NULL,
  due_date TEXT NOT NULL, PRIMARY KEY (user_id, card_id));
CREATE TABLE experiment_attempts (
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, experiment_id TEXT NOT NULL,
  observation TEXT NOT NULL, completed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (user_id, experiment_id));
CREATE TABLE tutor_messages (
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  role TEXT NOT NULL, content TEXT NOT NULL, sources TEXT NOT NULL DEFAULT '[]', mode TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE activity (
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, day TEXT NOT NULL,
  PRIMARY KEY (user_id, day));
CREATE INDEX idx_attempts_user ON quiz_attempts(user_id);
CREATE INDEX idx_messages_user ON tutor_messages(user_id);
```
Teacher, class, group, certificate and other tables are added with those modules.
'''

# ==========================================================================================
# FILE: DEPLOYMENT.md
# ==========================================================================================
FILES['DEPLOYMENT.md'] = r'''# Deployment (not yet performed or tested)
Use any host that runs a long-lived Python process with a persistent disk.
1. Install: `pip install -r requirements.txt`
2. Environment: `HOST=0.0.0.0`, `PORT` (from the host), `HEARTRISK_SECRET`, `HEARTRISK_DB` on the persistent disk.
3. Start: `python run.py`
4. Serve over HTTPS only. Back up the database file.
Vercel's serverless filesystem is not suitable for the SQLite database.
'''

# ==========================================================================================
# FILE: DEVELOPMENT_STATUS.md
# ==========================================================================================
FILES['DEVELOPMENT_STATUS.md'] = r'''# Development status (2026-12-13)
States: Not started, In progress, Implemented, Tested, Completed. Nothing is marked Completed,
because medical review and real-device testing are outstanding.

| Module | State | Notes |
|---|---|---|
| Landing page, navigation | Tested | Browser walkthrough |
| Authentication | Tested | No password reset or email verification |
| Dashboard and progress | Tested | No time-spent tracking |
| Heart Academy | Implemented | 14 lessons, 3 levels; no courses hierarchy, images, animations or CMS |
| Disease lessons | Implemented | 10 conditions; shared question bank, no per-condition diagrams |
| Risk factors | Implemented | 11 factors with scenarios; no infographics |
| 3D Heart Explorer | Tested | Simplified model; custom canvas renderer, not Three.js |
| Circulation, ECG, BP, plaque, heart rate | Tested | |
| Quiz engine | Tested | Multiple choice, true/false, fill only; 29 questions |
| Flashcards (SM-2) | Tested | No student-created cards |
| AI tutor (retrieval) | Tested | Keyword (BM25) retrieval, not embeddings |
| AI tutor (LLM answers) | Implemented | Never run: no API key available |
| Voice input and read-aloud | Implemented | Not tested; depends on the browser |
| Medical dictionary | Implemented | 21 terms; no bookmarks |
| XP, badges, streaks | Tested | No quests, leaderboards or competitions |
| Offline reading (PWA) | In progress | Untested; no downloads or sync queue |
| Android / iOS apps | Not started | |
| Multiplayer, study groups | Not started | |
| Teacher and admin dashboards, roles | Not started | |
| Patient cases, research corner, certificates | Not started | |
| Study planner, notes/quiz generator, diagram explainer | Not started | |
| Body map, media library, multilingual, AR | Not started | |

## Differences from the specification
- Starlette instead of FastAPI, SQLite instead of PostgreSQL/pgvector, no Three.js or Tailwind:
  those packages could not be installed in the build environment.
- TypeScript has not been type-checked (React type packages were unavailable).

## Next
1. Medical review of content. 2. FastAPI + PostgreSQL. 3. Teacher/admin roles and content management.
4. Expo Android app using the same API. 5. Multiplayer and study groups.
'''

# ==========================================================================================
# FILE: README.md
# ==========================================================================================
FILES['README.md'] = r'''# HeartRisk AI: Learn. Understand. Protect.
Cardiovascular health education for students. **Version 0.1, an early working slice of the full specification.**
See DEVELOPMENT_STATUS.md for exactly what is and is not built.

## Run it
Needs Python 3.11+.

    python -m venv .venv
    source .venv/bin/activate          # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    python run.py                      # open http://localhost:8000

The web app is already built in `apps/web/dist`. To rebuild after editing (needs Node 20+):

    cd apps/web && npm install && npm run build

## Test
    python -m pytest -q backend/tests/test_api.py
    # browser test: needs `pip install playwright && playwright install chromium`, with the server running
    python backend/tests/e2e.py .

## AI tutor
Without `ANTHROPIC_API_KEY` the tutor returns matching lesson excerpts and says so. Set the key before
starting the server for generated answers. See `.env.example`.

## Edit content
Edit `content/make_content.py`, then run `python content/make_content.py` and restart.

**Educational use only. Content has not been reviewed by a medical professional.**
'''

# ==========================================================================================
# FILE: SECURITY.md
# ==========================================================================================
FILES['SECURITY.md'] = r'''# Security, privacy and medical safety
In place: scrypt password hashes, 7-day signed tokens with revocation, parameterised SQL, input validation,
rate limits on auth and tutor, account deletion, consent box, emergency and personal-question handling in the tutor.

Missing before public use: HTTPS (provide by the host), email verification, password reset, security headers/CSP,
shared rate limiting (current limiter is per process and per IP seen by the server), backups, audit logs,
a written privacy notice checked against Ghana's Data Protection Act, 2012 (Act 843), verified guardian consent.
Tokens are kept in browser localStorage. When the AI key is set, tutor questions are sent to Anthropic.
The keyword safety check is a backstop, not a guarantee of catching every urgent message.
'''

# ==========================================================================================
# FILE: docs/PRODUCT.md
# ==========================================================================================
FILES['docs/PRODUCT.md'] = r'''# Product requirements (summary)
Users: SHS and university students of biology, nursing, medicine and allied health, in Ghana and beyond.
Goal: understand cardiovascular science through reading, doing and testing. Not a diagnostic tool.

## User journey
Landing -> register (pick level) -> dashboard -> lesson -> knowledge check -> 3D heart / lab -> quiz -> flashcards -> tutor.

## Screen map
Public: landing, sign in, register.
Signed in: dashboard, academy (list, lesson), diseases (list, detail), prevention, laboratory (3D, 5 experiments),
tutor, assessments, flashcards, dictionary, profile.

## Design system
Colours: navy #0a1b3d, blue #1668b3, cyan #22d3ee, grey #f3f5f8. Font: Inter or system sans.
Components (apps/web/src/ui.tsx, styles.css): card, button, form controls, tabs, progress bar, tag, notice, error, loading.
Accessibility: keyboard focus rings, skip link, labelled controls, reduced motion, light and dark.

## Milestones
The eight phases in the master specification. Version 0.1 covers parts of phases 1 to 5.
'''

# ==========================================================================================
# PRE-BUILT WEB APP (compressed; the readable source is in apps/web/src above)
# ==========================================================================================
BUILT = """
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
"""


def main():
    root = pathlib.Path("heartrisk-ai").resolve()
    for name, text in FILES.items():
        path = root / name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(BUILT))) as z:
        for name in z.namelist():
            if not (root / name).exists():
                z.extract(name, root)
    if not (root / "content" / "lessons.json").exists():
        subprocess.run([sys.executable, str(root / "content" / "make_content.py")], check=True)
    print("Project files are in", root)
    if "--extract" not in sys.argv:
        print("Open http://localhost:8000  (Ctrl+C to stop)")
        subprocess.run([sys.executable, "run.py"], cwd=root)


if __name__ == "__main__":
    main()
