import { drawFrame, parseGeometry } from "./renderer";
import { validateAnimation } from "./animation";
import { play } from "./player";

const DEFAULT_EXAMPLE = "v0-twinkly_snow";

const canvas = document.querySelector<HTMLCanvasElement>("#display");
const errDisplay = document.querySelector<HTMLElement>("#error");
const examplesDiv = document.querySelector<HTMLParagraphElement>("#examples");

if (!canvas || !errDisplay || !examplesDiv) {
  throw new Error("Unexpected error: missing html elements");
}

const ctx = canvas.getContext("2d");
if (!ctx) {
  throw new Error("2D canvas context unavailable");
}

const geometryResponse = await fetch(`${import.meta.env.BASE_URL}geometry.json`);
if (!geometryResponse.ok) {
  throw new Error("Could not load display geometry");
}
const geometry = parseGeometry(await geometryResponse.json());

let stop = () => {};
function setAnimation(ctx: CanvasRenderingContext2D, data: unknown) {
  const animation = validateAnimation(data);
  let currFrame = 0;
  stop();
  stop = play(animation.fps, () => {
    drawFrame(ctx, animation.frames[currFrame], geometry);
    currFrame = (currFrame + 1) % animation.frames.length;
  });
}

const files = import.meta.glob(
  "./examples/{v0-twinkly_snow,rule110,v0-radial_gradient,v0-meteor,v0-dvd_bounce,v0-snake,v0-cluster,v0-candy_cane}.json",
  {
    eager: true,
  },
);
const examples = Object.fromEntries(
  Object.entries(files).map(([path, module]) => {
    return [
      path.split("/").pop()!.replace(".json", ""),
      (module as { default: unknown }).default,
    ];
  }),
);
setAnimation(ctx, examples[DEFAULT_EXAMPLE]);

const upload = document.querySelector<HTMLInputElement>("#animation-upload");
if (!upload) {
  throw new Error("Animation upload not found");
}
upload.addEventListener("change", async () => {
  const file = upload.files?.[0];
  if (!file) {
    return;
  }
  try {
    const text = await file.text();
    const data: unknown = JSON.parse(text);
    errDisplay.textContent = "";
    stop();
    setAnimation(ctx, data);
  } catch (error) {
    errDisplay.textContent =
      error instanceof Error ? error.message : "invalid animation";
  }
});

Object.entries(examples).forEach(([name, data]) => {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "file-button";
  button.textContent = name;
  button.addEventListener("click", () => {
    setAnimation(ctx, data);
  });
  examplesDiv.appendChild(button);
  examplesDiv.appendChild(document.createTextNode(" "));
});
