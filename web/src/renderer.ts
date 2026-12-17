import type { AnimationSchema } from "./generated/animation";

export type Geometry = Record<string, [number, number]>;

export function parseGeometry(value: unknown): Geometry {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Invalid display geometry");
  }

  const entries = Object.entries(value);
  if (entries.length !== 250) {
    throw new Error("Display geometry must contain 250 LED positions");
  }

  const geometry: Geometry = {};
  for (const [index, position] of entries) {
    if (
      !/^\d+$/.test(index) ||
      !Array.isArray(position) ||
      position.length !== 2 ||
      typeof position[0] !== "number" ||
      !Number.isFinite(position[0]) ||
      typeof position[1] !== "number" ||
      !Number.isFinite(position[1])
    ) {
      throw new Error(`Invalid geometry position for LED ${index}`);
    }
    geometry[index] = [position[0], position[1]];
  }

  return geometry;
}

const MAX_X = 800;
const MAX_Y = 586;

export function drawFrame(
  ctx: CanvasRenderingContext2D,
  frame: AnimationSchema["frames"][number],
  geometry: Geometry,
  glow: boolean,
) {
  // Leave room around the mapped display so edge lights bloom symmetrically.
  const dx = (ctx.canvas.width - MAX_X) / 2;
  const dy = (ctx.canvas.height - MAX_Y) / 2;
  ctx.clearRect(0, 0, ctx.canvas.width, ctx.canvas.height);
  Object.values(geometry).forEach(([x, y], i) => {
    const [r, g, b] = frame[i];
    const cx = x * MAX_X + dx;
    const cy = y * MAX_Y + dy;
    const color = `rgb(${r},${g},${b})`;
    const intensity = Math.max(r, g, b) / 255;
    if (glow && intensity > 0) {
      const halo = ctx.createRadialGradient(cx, cy, 0, cx, cy, 37);
      halo.addColorStop(0, color);
      halo.addColorStop(0.13, color);
      halo.addColorStop(0.17, `rgba(${r},${g},${b},.53)`);
      halo.addColorStop(0.35, `rgba(${r},${g},${b},.21)`);
      halo.addColorStop(0.65, `rgba(${r},${g},${b},.055)`);
      halo.addColorStop(1, `rgba(${r},${g},${b},0)`);
      ctx.fillStyle = halo;
      ctx.fillRect(cx - 37, cy - 37, 74, 74);
      ctx.fillStyle = `rgba(255,255,255,${intensity * 0.6})`;
    } else ctx.fillStyle = glow ? "#101524" : color;
    ctx.beginPath();
    ctx.arc(cx, cy, glow ? 3.8 : 5, 0, Math.PI * 2);
    ctx.fill();
  });
}
