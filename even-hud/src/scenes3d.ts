/**
 * Live 3D Architectural Wireframe Scenes for Heads-Up CEO.
 * Matches the /pitch deck visual language:
 * - True perspective camera (+z toward viewer, -z receding)
 * - Fading perspective floor grid + obsidian #09090b atmosphere
 * - Single signature Even G2 emerald (#5ef2a0) accent + crisp white hairlines
 * - Interactive node click hit-testing + reduced-motion static fallback
 */

export interface SwarmNode3D {
  index: number;
  codename: string;
  name: string;
  role: string;
  active: boolean;      // has pending signal or focused
  paused: boolean;
  focused: boolean;
  budgetLabel: string;
}

export interface SwarmSceneState {
  nodes: SwarmNode3D[];
  pendingCount: number;
  focusMode: boolean;
  hubSubtitle: string;
}

export interface OpticsSceneState {
  eyebrow: string;
  headline: string;
  actionLabel: string;
  wearing: boolean;
  focusMode: boolean;
}

interface Projected {
  x: number;
  y: number;
  z: number;
  k: number;
}

interface HitTarget {
  index: number;
  x: number;
  y: number;
  r: number;
}

const prefersReducedMotion = (): boolean =>
  typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function makeProjector(
  w: number,
  h: number,
  yaw: number,
  pitch: number,
  dist: number,
  fov: number,
  cxRatio = 0.5,
  cyRatio = 0.56
) {
  const cy = Math.cos(yaw);
  const sy = Math.sin(yaw);
  const cp = Math.cos(pitch);
  const sp = Math.sin(pitch);
  return function project(x: number, y: number, z: number): Projected | null {
    const x1 = x * cy - z * sy;
    const z1 = x * sy + z * cy;
    const y2 = y * cp - z1 * sp;
    const depth = dist - (z1 * cp + y * sp);
    if (depth <= 0.4) return null;
    const k = fov / depth;
    return { x: w * cxRatio + x1 * k, y: h * cyRatio - y2 * k, z: depth, k };
  };
}

function drawFadingGrid(
  ctx: CanvasRenderingContext2D,
  proj: (x: number, y: number, z: number) => Projected | null,
  half: number,
  step: number,
  yLevel: number
) {
  ctx.lineWidth = 1;
  for (let i = -half; i <= half; i += step) {
    const alpha = 0.085 * (1 - Math.abs(i) / (half + 0.6));
    ctx.strokeStyle = `rgba(255,255,255,${alpha.toFixed(3)})`;
    const a1 = proj(i, yLevel, -half);
    const b1 = proj(i, yLevel, half);
    if (a1 && b1) {
      ctx.beginPath();
      ctx.moveTo(a1.x, a1.y);
      ctx.lineTo(b1.x, b1.y);
      ctx.stroke();
    }
    const a2 = proj(-half, yLevel, i);
    const b2 = proj(half, yLevel, i);
    if (a2 && b2) {
      ctx.beginPath();
      ctx.moveTo(a2.x, a2.y);
      ctx.lineTo(b2.x, b2.y);
      ctx.stroke();
    }
  }
}

function drawWireRing(
  ctx: CanvasRenderingContext2D,
  proj: (x: number, y: number, z: number) => Projected | null,
  cx: number,
  cy: number,
  cz: number,
  r: number,
  segs: number,
  stroke: string,
  width: number
) {
  ctx.strokeStyle = stroke;
  ctx.lineWidth = width;
  ctx.beginPath();
  let started = false;
  for (let i = 0; i <= segs; i++) {
    const a = (i / segs) * Math.PI * 2;
    const p = proj(cx + Math.cos(a) * r, cy, cz + Math.sin(a) * r);
    if (!p) continue;
    if (!started) {
      ctx.moveTo(p.x, p.y);
      started = true;
    } else {
      ctx.lineTo(p.x, p.y);
    }
  }
  ctx.stroke();
}

function drawOctahedron(
  ctx: CanvasRenderingContext2D,
  proj: (x: number, y: number, z: number) => Projected | null,
  cx: number,
  cy: number,
  cz: number,
  r: number,
  stroke: string,
  fill: string
) {
  const verts = [
    [cx, cy + r, cz],
    [cx, cy - r, cz],
    [cx + r, cy, cz],
    [cx - r, cy, cz],
    [cx, cy, cz + r],
    [cx, cy, cz - r],
  ].map((v) => proj(v[0], v[1], v[2]));

  const edges: [number, number][] = [
    [0, 2], [0, 3], [0, 4], [0, 5],
    [1, 2], [1, 3], [1, 4], [1, 5],
    [2, 4], [4, 3], [3, 5], [5, 2],
  ];

  if (fill && verts[0] && verts[1] && verts[2] && verts[3]) {
    ctx.fillStyle = fill;
    ctx.beginPath();
    ctx.moveTo(verts[0].x, verts[0].y);
    ctx.lineTo(verts[2].x, verts[2].y);
    ctx.lineTo(verts[1].x, verts[1].y);
    ctx.lineTo(verts[3].x, verts[3].y);
    ctx.closePath();
    ctx.fill();
  }

  ctx.strokeStyle = stroke;
  ctx.lineWidth = 1.25;
  for (const [i, j] of edges) {
    const a = verts[i];
    const b = verts[j];
    if (a && b) {
      ctx.beginPath();
      ctx.moveTo(a.x, a.y);
      ctx.lineTo(b.x, b.y);
      ctx.stroke();
    }
  }
}

function drawCallout(
  ctx: CanvasRenderingContext2D,
  anchor: Projected | null,
  value: string,
  title: string,
  dir: "up" | "down",
  accent: boolean,
  warn = false
) {
  if (!anchor) return;
  const h = 28;
  const sign = dir === "up" ? -1 : 1;
  const accentColor = warn ? "#fbbf24" : "#5ef2a0";

  ctx.beginPath();
  ctx.arc(anchor.x, anchor.y, 3.6, 0, Math.PI * 2);
  ctx.fillStyle = "#09090b";
  ctx.fill();
  ctx.lineWidth = 1.5;
  ctx.strokeStyle = accent ? accentColor : "rgba(255,255,255,0.65)";
  ctx.stroke();

  const grad = ctx.createLinearGradient(anchor.x, anchor.y, anchor.x, anchor.y + sign * h);
  grad.addColorStop(0, accent ? (warn ? "rgba(251,191,36,0.75)" : "rgba(94,242,160,0.75)") : "rgba(255,255,255,0.5)");
  grad.addColorStop(1, "rgba(255,255,255,0.06)");
  ctx.strokeStyle = grad;
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(anchor.x, anchor.y + sign * 4.5);
  ctx.lineTo(anchor.x, anchor.y + sign * h);
  ctx.stroke();

  ctx.textAlign = "center";
  const baseY = anchor.y + sign * (h + (dir === "up" ? 20 : 15));
  ctx.font = '500 15px "DM Sans", sans-serif';
  ctx.fillStyle = accent ? accentColor : "#ffffff";
  ctx.fillText(value, anchor.x, baseY);
  ctx.font = '400 10.5px "JetBrains Mono", monospace';
  ctx.fillStyle = "rgba(255,255,255,0.46)";
  ctx.fillText(title, anchor.x, baseY + 14);
}

function drawPoly3D(
  ctx: CanvasRenderingContext2D,
  proj: (x: number, y: number, z: number) => Projected | null,
  pts: [number, number, number][],
  stroke: string,
  width: number,
  close: boolean,
  fill?: string
) {
  ctx.beginPath();
  let started = false;
  for (const p of pts) {
    const s = proj(p[0], p[1], p[2]);
    if (!s) continue;
    if (!started) {
      ctx.moveTo(s.x, s.y);
      started = true;
    } else {
      ctx.lineTo(s.x, s.y);
    }
  }
  if (close) ctx.closePath();
  if (fill) {
    ctx.fillStyle = fill;
    ctx.fill();
  }
  ctx.strokeStyle = stroke;
  ctx.lineWidth = width;
  ctx.stroke();
}

function lensContour(cx: number, y0: number, z0: number, rx: number, ry: number, segs: number): [number, number, number][] {
  const pts: [number, number, number][] = [];
  for (let i = 0; i < segs; i++) {
    const a = (i / segs) * Math.PI * 2;
    pts.push([cx + Math.cos(a) * rx, y0 + Math.sin(a) * ry * (Math.sin(a) < 0 ? 1.08 : 0.92), z0]);
  }
  return pts;
}

export class Live3DManager {
  private rafId: number | null = null;
  private startTime = performance.now();
  private swarmHits: HitTarget[] = [];
  private swarmState: SwarmSceneState | null = null;
  private opticsState: OpticsSceneState | null = null;
  private onSelectNode: ((idx: number) => void) | null = null;
  private boundSwarmCanvas: HTMLCanvasElement | null = null;

  public update(
    swarmState: SwarmSceneState | null,
    opticsState: OpticsSceneState | null,
    onSelectNode?: (idx: number) => void
  ): void {
    this.swarmState = swarmState;
    this.opticsState = opticsState;
    if (onSelectNode) this.onSelectNode = onSelectNode;

    const swarmEl = document.getElementById("live-swarm-3d") as HTMLCanvasElement | null;
    const opticsEl = document.getElementById("live-optics-3d") as HTMLCanvasElement | null;

    if (swarmEl && swarmEl !== this.boundSwarmCanvas) {
      this.bindSwarmClicks(swarmEl);
    }

    if (!swarmEl && !opticsEl) {
      this.stop();
      return;
    }

    const t = (performance.now() - this.startTime) / 1000;
    if (swarmEl && this.swarmState) this.renderSwarm(swarmEl, this.swarmState, t);
    if (opticsEl && this.opticsState) this.renderOptics(opticsEl, this.opticsState, t);

    if (!prefersReducedMotion() && this.rafId === null) {
      const loop = (now: number) => {
        const sEl = document.getElementById("live-swarm-3d") as HTMLCanvasElement | null;
        const oEl = document.getElementById("live-optics-3d") as HTMLCanvasElement | null;
        if (!sEl && !oEl) {
          this.rafId = null;
          return;
        }
        const elapsed = (now - this.startTime) / 1000;
        if (sEl && this.swarmState) this.renderSwarm(sEl, this.swarmState, elapsed);
        if (oEl && this.opticsState) this.renderOptics(oEl, this.opticsState, elapsed);
        this.rafId = requestAnimationFrame(loop);
      };
      this.rafId = requestAnimationFrame(loop);
    }
  }

  public stop(): void {
    if (this.rafId !== null) {
      cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
  }

  private bindSwarmClicks(canvas: HTMLCanvasElement): void {
    this.boundSwarmCanvas = canvas;
    canvas.addEventListener("click", (e) => {
      if (!this.onSelectNode) return;
      const rect = canvas.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;
      for (const hit of this.swarmHits) {
        const dx = x - hit.x;
        const dy = y - hit.y;
        if (dx * dx + dy * dy <= hit.r * hit.r) {
          this.onSelectNode(hit.index);
          return;
        }
      }
      // Clicking empty obsidian space clears agent focus -> returns to active Decision Card
      this.onSelectNode(-1);
    });
    canvas.addEventListener("mousemove", (e) => {
      const rect = canvas.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;
      const over = this.swarmHits.some((h) => (x - h.x) ** 2 + (y - h.y) ** 2 <= h.r * h.r);
      canvas.style.cursor = over ? "pointer" : "default";
    });
  }

  private sizeCanvas(canvas: HTMLCanvasElement): { ctx: CanvasRenderingContext2D; w: number; h: number } | null {
    const rect = canvas.getBoundingClientRect();
    const w = Math.max(320, Math.round(rect.width || 640));
    const h = Math.max(260, Math.round(rect.height || 420));
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) return null;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx, w, h };
  }

  private renderSwarm(canvas: HTMLCanvasElement, state: SwarmSceneState, t: number): void {
    const sized = this.sizeCanvas(canvas);
    if (!sized) return;
    const { ctx, w, h } = sized;
    ctx.clearRect(0, 0, w, h);

    const reduced = prefersReducedMotion();
    const yaw = 0.24 + (reduced ? 0 : Math.sin(t * 0.3) * 0.22);
    const wide = w >= 980;
    const fov = Math.min(wide ? w * 0.62 : w, h) * 1.15;
    const cxRatio = wide ? 0.36 : 0.5;
    const cyRatio = wide ? 0.54 : 0.56;
    const proj = makeProjector(w, h, yaw, 0.45, 11.2, fov, cxRatio, cyRatio);

    drawFadingGrid(ctx, proj, 5, 1, -1.32);
    drawWireRing(ctx, proj, 0, -1.31, 0, 3.25, 68, "rgba(255,255,255,0.11)", 1);
    drawWireRing(
      ctx,
      proj,
      0,
      -1.31,
      0,
      1.26,
      52,
      state.focusMode ? "rgba(251,191,36,0.28)" : "rgba(94,242,160,0.22)",
      1
    );

    // Heartbeat pulse ring on floor
    if (!state.focusMode) {
      const pulse = reduced ? 0.5 : (t * 0.34) % 1;
      drawWireRing(
        ctx,
        proj,
        0,
        -1.29,
        0,
        0.48 + pulse * 3.1,
        60,
        `rgba(94,242,160,${(0.3 * (1 - pulse)).toFixed(3)})`,
        1.3
      );
    }

    const nodes = state.nodes.slice(0, 8);
    const count = Math.max(1, nodes.length);
    const startOffset = count === 3 ? 0.52 : 0.46;

    const positioned = nodes.map((node, i) => {
      const angle = startOffset + (i * Math.PI * 2) / count;
      const radius = 3.25;
      const nx = Math.cos(angle) * radius;
      const nz = Math.sin(angle) * radius;
      const ny = -0.34 + Math.sin(t * 1.15 + i) * (reduced ? 0 : 0.08);
      const center = proj(nx, ny, nz);
      return { kind: "agent" as const, node, i, nx, ny, nz, depth: center ? center.z : 99 };
    });

    // Draw parabolic arcs first
    positioned.forEach(({ node, i, nx, ny, nz }) => {
      const lit = !node.paused && (node.active || node.focused) && !state.focusMode;
      ctx.beginPath();
      const steps = 24;
      for (let s = 0; s <= steps; s++) {
        const u = s / steps;
        const px = nx * (1 - u);
        const pz = nz * (1 - u);
        const py = ny * (1 - u) + 0.35 * u + Math.sin(u * Math.PI) * 1.12;
        const pt = proj(px, py, pz);
        if (!pt) continue;
        if (s === 0) ctx.moveTo(pt.x, pt.y);
        else ctx.lineTo(pt.x, pt.y);
      }
      ctx.strokeStyle = lit
        ? node.focused
          ? "rgba(94,242,160,0.62)"
          : "rgba(94,242,160,0.36)"
        : "rgba(255,255,255,0.1)";
      ctx.lineWidth = node.focused ? 1.6 : lit ? 1.25 : 1;
      ctx.stroke();

      if (lit) {
        const u = reduced ? 0.55 : (t * 0.42 + i * 0.29) % 1;
        const px = nx * (1 - u);
        const pz = nz * (1 - u);
        const py = ny * (1 - u) + 0.35 * u + Math.sin(u * Math.PI) * 1.12;
        const pt = proj(px, py, pz);
        if (pt) {
          ctx.beginPath();
          ctx.arc(pt.x, pt.y, 3.8, 0, Math.PI * 2);
          ctx.fillStyle = "#5ef2a0";
          ctx.shadowColor = "#5ef2a0";
          ctx.shadowBlur = 12;
          ctx.fill();
          ctx.shadowBlur = 0;
        }
      }
    });

    // Depth sort all nodes + central CEO hub
    const hubCenter = proj(0, 0.35, 0);
    const drawList: Array<
      | (typeof positioned)[number]
      | { kind: "hub"; depth: number }
    > = [...positioned, { kind: "hub", depth: hubCenter ? hubCenter.z : 10 }];
    drawList.sort((a, b) => b.depth - a.depth);

    const hits: HitTarget[] = [];

    drawList.forEach((it) => {
      if (it.kind === "hub") {
        const hBot = proj(0, -0.32, 0);
        const hFlr = proj(0, -1.31, 0);
        if (hBot && hFlr) {
          ctx.strokeStyle = state.focusMode ? "rgba(251,191,36,0.3)" : "rgba(94,242,160,0.28)";
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(hBot.x, hBot.y);
          ctx.lineTo(hFlr.x, hFlr.y);
          ctx.stroke();
        }
        const hubStroke = state.focusMode ? "#fbbf24" : "#5ef2a0";
        const hubFill = state.focusMode ? "rgba(251,191,36,0.12)" : "rgba(94,242,160,0.12)";
        drawOctahedron(ctx, proj, 0, 0.35, 0, 0.66, hubStroke, hubFill);
        drawWireRing(
          ctx,
          proj,
          0,
          0.35,
          0,
          1.0,
          48,
          state.focusMode ? "rgba(251,191,36,0.45)" : "rgba(94,242,160,0.42)",
          1.2
        );
        return;
      }

      const { node, nx, ny, nz, depth } = it;
      const depthFactor = Math.max(0.46, Math.min(1, (14.4 - depth) / 5.8));
      const pCenter = proj(nx, ny, nz);
      if (pCenter) {
        hits.push({ index: node.index, x: pCenter.x, y: pCenter.y, r: 34 });
      }

      const pTop = proj(nx, ny - 0.34, nz);
      const pFloor = proj(nx, -1.31, nz);
      if (pTop && pFloor) {
        ctx.strokeStyle = `rgba(255,255,255,${(0.14 * depthFactor).toFixed(3)})`;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(pTop.x, pTop.y);
        ctx.lineTo(pFloor.x, pFloor.y);
        ctx.stroke();
      }

      const isGreen = !node.paused && (node.focused || node.active);
      const stroke = isGreen
        ? `rgba(94,242,160,${depthFactor.toFixed(2)})`
        : node.paused
          ? `rgba(255,255,255,${(0.24 * depthFactor).toFixed(2)})`
          : `rgba(255,255,255,${(0.58 * depthFactor).toFixed(2)})`;
      const fill = isGreen
        ? `rgba(94,242,160,${(node.focused ? 0.2 : 0.12) * depthFactor})`
        : `rgba(255,255,255,${(0.035 * depthFactor).toFixed(3)})`;

      if (node.focused) {
        drawWireRing(ctx, proj, nx, ny, nz, 0.56, 36, `rgba(94,242,160,${(0.55 * depthFactor).toFixed(2)})`, 1.1);
      }
      drawOctahedron(ctx, proj, nx, ny, nz, node.focused ? 0.38 : 0.32, stroke, fill);

      const isFront = depth < 11.1;
      const labelPt = proj(nx, isFront ? ny - 0.56 : ny + 0.56, nz);
      if (labelPt) {
        ctx.textAlign = "center";
        ctx.font = '500 11.5px "JetBrains Mono", monospace';
        ctx.fillStyle = isGreen
          ? `rgba(94,242,160,${depthFactor.toFixed(2)})`
          : `rgba(255,255,255,${(node.paused ? 0.34 : 0.7) * depthFactor})`;
        ctx.fillText(node.name.toUpperCase().slice(0, 20), labelPt.x, labelPt.y);
        ctx.font = '400 10px "DM Sans", sans-serif';
        ctx.fillStyle = `rgba(255,255,255,${(0.4 * depthFactor).toFixed(2)})`;
        ctx.fillText(node.paused ? "Paused" : node.budgetLabel, labelPt.x, labelPt.y + 13);
      }
    });

    this.swarmHits = hits;

    const hubAnchor = proj(0, 1.32, 0);
    drawCallout(
      ctx,
      hubAnchor,
      state.focusMode ? "Focus · Silenced" : "CEO · G2 Lens",
      state.hubSubtitle.toUpperCase(),
      "up",
      true,
      state.focusMode
    );
  }

  private renderOptics(canvas: HTMLCanvasElement, state: OpticsSceneState, t: number): void {
    const sized = this.sizeCanvas(canvas);
    if (!sized) return;
    const { ctx, w, h } = sized;
    ctx.clearRect(0, 0, w, h);

    const reduced = prefersReducedMotion();
    const yaw = -0.34 + (reduced ? 0 : Math.sin(t * 0.45) * 0.14);
    const pitch = 0.24 + (reduced ? 0 : Math.cos(t * 0.35) * 0.035);
    const fov = Math.min(w, h) * 1.12;
    const proj = makeProjector(w, h, yaw, pitch, 9.2, fov, 0.48, 0.50);

    drawFadingGrid(ctx, proj, 5, 1, -1.6);

    const leftLens = lensContour(-1.26, 0.2, 1.18, 0.94, 0.76, 36);
    const rightLens = lensContour(1.26, 0.2, 1.18, 0.94, 0.76, 36);
    const accent = state.focusMode ? "#fbbf24" : "#5ef2a0";
    const accentFill = state.focusMode ? "rgba(251,191,36,0.06)" : "rgba(94,242,160,0.07)";

    drawPoly3D(ctx, proj, leftLens, "rgba(255,255,255,0.65)", 1.7, true, "rgba(255,255,255,0.03)");
    drawPoly3D(ctx, proj, rightLens, accent, 1.9, true, accentFill);

    // Bridge & temples
    drawPoly3D(ctx, proj, [[-0.32, 0.36, 1.18], [0, 0.48, 1.22], [0.32, 0.36, 1.18]], "rgba(255,255,255,0.72)", 1.9, false);
    drawPoly3D(ctx, proj, [[-2.2, 0.44, 1.18], [-2.32, 0.44, -1.55], [-2.32, -0.05, -2.2]], "rgba(255,255,255,0.48)", 1.7, false);
    drawPoly3D(ctx, proj, [[2.2, 0.44, 1.18], [2.32, 0.44, -1.55], [2.32, -0.05, -2.2]], "rgba(255,255,255,0.72)", 1.9, false);

    const emitter = proj(2.26, 0.42, 0.55);
    if (emitter) {
      ctx.beginPath();
      ctx.arc(emitter.x, emitter.y, 4.2, 0, Math.PI * 2);
      ctx.fillStyle = accent;
      ctx.fill();
    }

    // Floating 3D emerald HUD plane in front of right lens
    const hudCorners: [number, number, number][] = [
      [0.08, 1.08, 2.58],
      [2.82, 1.08, 2.58],
      [2.82, -0.4, 2.58],
      [0.08, -0.4, 2.58],
    ];
    const lensCenter = proj(1.26, 0.2, 1.18);
    hudCorners.forEach((corner) => {
      const c = proj(corner[0], corner[1], corner[2]);
      if (lensCenter && c) {
        ctx.strokeStyle = state.focusMode ? "rgba(251,191,36,0.16)" : "rgba(94,242,160,0.16)";
        ctx.lineWidth = 1;
        ctx.setLineDash([4, 6]);
        ctx.beginPath();
        ctx.moveTo(lensCenter.x, lensCenter.y);
        ctx.lineTo(c.x, c.y);
        ctx.stroke();
        ctx.setLineDash([]);
      }
    });

    drawPoly3D(
      ctx,
      proj,
      hudCorners,
      state.focusMode ? "rgba(251,191,36,0.7)" : "rgba(94,242,160,0.72)",
      1.5,
      true,
      accentFill
    );

    const tierLines = [
      { y: 0.82, x1: 0.28, x2: 1.5, col: state.focusMode ? "rgba(251,191,36,0.42)" : "rgba(94,242,160,0.42)", w: 1.4 },
      { y: 0.48, x1: 0.28, x2: 2.5, col: accent, w: 2.8 },
      { y: 0.16, x1: 0.28, x2: 2.18, col: state.focusMode ? "rgba(251,191,36,0.68)" : "rgba(94,242,160,0.68)", w: 1.9 },
      { y: -0.14, x1: 0.28, x2: 1.1, col: accent, w: 2.2 },
    ];
    tierLines.forEach((l) => {
      drawPoly3D(ctx, proj, [[l.x1, l.y, 2.59], [l.x2, l.y, 2.59]], l.col, l.w, false);
    });

    // R1 Ring on perspective floor
    const rCx = -1.62;
    const rCz = 2.0;
    const rY = -1.42;
    drawWireRing(ctx, proj, rCx, rY, rCz, 0.54, 40, "rgba(255,255,255,0.65)", 1.5);
    drawWireRing(ctx, proj, rCx, rY + 0.22, rCz, 0.54, 40, "rgba(255,255,255,0.65)", 1.5);
    const rp = reduced ? 0.5 : (t * 0.55) % 1;
    drawWireRing(
      ctx,
      proj,
      rCx,
      rY,
      rCz,
      0.54 + rp * 0.65,
      36,
      `rgba(94,242,160,${(0.42 * (1 - rp)).toFixed(3)})`,
      1.15
    );

    drawCallout(
      ctx,
      proj(1.62, 1.12, 2.58),
      "576 × 288 · 3 Tiers",
      state.eyebrow.toUpperCase().slice(0, 24),
      "up",
      true,
      state.focusMode
    );
    drawCallout(ctx, proj(-2.22, 0.48, 0.2), "16kHz PCM Mic", "AUDIOSPEAKERROLE.SELF", "up", false);
    drawCallout(
      ctx,
      proj(rCx, rY - 0.02, rCz),
      "R1 Ring / Temple",
      `TAP ${state.actionLabel.toUpperCase()} · 2× UNDO`,
      "down",
      true,
      state.focusMode
    );
  }
}
