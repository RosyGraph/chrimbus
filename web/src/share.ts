import { titleFor } from "./labels";
import type { Entry } from "./library";

const share = document.querySelector<HTMLButtonElement>("#share")!;
const shareLabel = share.querySelector("span")!;
const link = document.querySelector<HTMLInputElement>("#link")!;
const label = typeof navigator.share === "function" ? "Share" : "Copy link";
let resetLabel: number | undefined;
function setLabel(copied = false) {
  shareLabel.textContent = copied ? "Copied!" : label;
  share.title = shareLabel.textContent;
  share
    .querySelector("use")!
    .setAttribute("href", copied ? "#icon-check" : "#icon-link");
}

export function updateShare(entry: Entry) {
  const url = new URL(location.origin + location.pathname);
  if (entry.source === "repo") url.searchParams.set("animation", entry.name);
  if (entry.source === "shared")
    url.searchParams.set("submission", String(entry.id));

  clearTimeout(resetLabel);
  share.hidden = entry.source === "local";
  setLabel();
  link.hidden = true;
  link.value = share.hidden ? "" : url.href;
  document.title = share.hidden ? "Chrimbus" : `${titleFor(entry)} · Chrimbus`;

  // Keep unrelated parameters in the address bar but out of the shared URL.
  const page = new URL(location.href);
  page.searchParams.delete("animation");
  page.searchParams.delete("submission");
  for (const [key, value] of url.searchParams)
    page.searchParams.set(key, value);
  if (page.href !== location.href)
    history.replaceState(history.state, "", page);
}

share.onclick = async () => {
  const url = link.value;
  if (!url) return;
  if (navigator.share) {
    try {
      await navigator.share({ title: document.title, url });
      return;
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") return;
    }
  }
  try {
    await navigator.clipboard.writeText(url);
    if (link.value !== url) return;
    setLabel(true);
    clearTimeout(resetLabel);
    resetLabel = window.setTimeout(() => setLabel(), 2000);
  } catch {
    // Clipboard access may be blocked or unavailable on a local HTTP host.
    if (link.value !== url) return;
    link.hidden = false;
    link.select();
  }
};
