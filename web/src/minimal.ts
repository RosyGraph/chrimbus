// A second copy keeps the marquee continuous without repeating it to screen readers.
const news = document.querySelector<HTMLElement>(".ticker span")!;
const repeat = news.cloneNode(true) as HTMLElement;
repeat.setAttribute("aria-hidden", "true");
news.after(repeat);

const dialog = document.querySelector<HTMLDialogElement>("#message")!;
const caption = document.querySelector<HTMLElement>("#caption")!;
const details = document.querySelector<HTMLElement>("#details")!;
const retry = document.querySelector<HTMLButtonElement>("#retry")!;
const icon = dialog.querySelector("i")!;

function message(title: string, body: string, canRetry = false) {
  caption.textContent = title;
  details.textContent = body;
  retry.hidden = !canRetry;
  icon.className = title === "Help" ? "folder" : "failure";
  dialog.showModal();
}

document.querySelector<HTMLButtonElement>("#help")!.onclick = () => {
  message(
    "Help",
    "Pick an animation from Repo or open a JSON file from your computer. Files stay in this tab. Press Esc to leave expanded view.",
  );
};
for (const button of document.querySelectorAll<HTMLElement>("main .quit")) {
  button.onclick = () =>
    message(
      "Window in use",
      "You can’t close this window. Chris just finished hanging 250 lights on it.",
    );
}
dialog.querySelector<HTMLButtonElement>(".quit")!.onclick = () =>
  dialog.close();

document.querySelector<HTMLButtonElement>("#counter")!.onclick = () => {
  message(
    "Visitor statistics",
    "Congratulations! You are our 250th visitor. So was everyone else. The counter is wired to the lights.",
  );
};

// The error trail is decorative. Only the front dialog accepts input.
function cascade() {
  const count = dialog.querySelectorAll(".ghost").length;
  for (let i = count; i < Math.min(15, count + 5); i++) {
    const ghost = dialog.lastElementChild!.cloneNode(true) as HTMLElement;
    ghost.classList.add("ghost");
    ghost.inert = true;
    ghost.setAttribute("aria-hidden", "true");
    for (const node of ghost.querySelectorAll("[id], [autofocus]")) {
      node.removeAttribute("id");
      node.removeAttribute("autofocus");
    }
    ghost.style.setProperty("--step", String(i + 1));
    ghost.style.animationDelay = (i - count) * 55 + "ms";
    dialog.prepend(ghost);
  }
}

document.querySelector<HTMLButtonElement>("#minimal")!.onclick = () => {
  message(
    "Minimalism.exe",
    "Cannot remove style.css. The file is currently in use by both Christmas trees.",
    true,
  );
  cascade();
};
retry.onclick = () => {
  if (dialog.querySelectorAll(".ghost").length >= 15) {
    details.textContent =
      "You have opened 16 windows in an attempt to make this page simpler.";
    retry.hidden = true;
    dialog.querySelector<HTMLButtonElement>("form button[autofocus]")?.focus();
    return;
  }
  cascade();
};
dialog.addEventListener("close", () => {
  dialog.querySelectorAll(".ghost").forEach((node) => node.remove());
});
