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
const LED_RADIUS = 5;

function fillCirc(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  pixel: AnimationSchema["frames"][number][number],
) {
  const [r, g, b] = pixel;
  ctx.fillStyle = `rgb(${r}, ${g}, ${b})`;
  ctx.beginPath();
  ctx.arc(x, y, LED_RADIUS, 0, Math.PI * 2);
  ctx.fill();
}

export function drawFrame(
  ctx: CanvasRenderingContext2D,
  frame: AnimationSchema["frames"][number],
  geometry: Geometry,
  glow = false,
) {
  ctx.clearRect(0, 0, ctx.canvas.width, ctx.canvas.height);
  ctx.shadowBlur = glow ? 10 : 0;
  Object.values(geometry).forEach(([x, y], i) => {
    const pixel = frame[i];
    if (glow) ctx.shadowColor = `rgb(${pixel.join(", ")})`;
    fillCirc(ctx, x * MAX_X + LED_RADIUS, y * MAX_Y + LED_RADIUS, pixel);
  });
  ctx.shadowBlur = 0;
}
