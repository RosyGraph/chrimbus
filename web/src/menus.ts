// Popovers escape the player's rounded clipping edge. Position them from the
// actual controls so they follow scroll, resizing and the on-screen keyboard.
export function anchorMenu(
  panel: HTMLElement,
  anchor: HTMLElement,
  preferredHeight: number,
) {
  const gap = 7;
  function place() {
    const rect = anchor.getBoundingClientRect();
    const view = window.visualViewport;
    const top = view?.offsetTop ?? 0;
    const bottom = top + (view?.height ?? window.innerHeight);
    const above = rect.top - top - gap * 2;
    const below = bottom - rect.bottom - gap * 2;
    const up = below < preferredHeight && above > below;
    panel.style.left = `${rect.left}px`;
    panel.style.top = up ? "auto" : `${rect.bottom + gap}px`;
    panel.style.bottom = up
      ? `${window.innerHeight - rect.top + gap}px`
      : "auto";
    panel.style.maxHeight = `${Math.max(0, up ? above : below)}px`;
    panel.style.setProperty("--anchor-width", `${rect.width}px`);
    panel.style.setProperty(
      "--available-width",
      `${document.documentElement.clientWidth - rect.left * 2}px`,
    );
  }

  panel.addEventListener("beforetoggle", (event) => {
    if (event.newState === "open") place();
  });
  const resize = new ResizeObserver(place);
  panel.addEventListener("toggle", () => {
    const open = panel.matches(":popover-open");
    if (open) resize.observe(anchor);
    else resize.disconnect();
    for (const target of [window, window.visualViewport]) {
      if (open) {
        target?.addEventListener("resize", place);
        target?.addEventListener("scroll", place);
      } else {
        target?.removeEventListener("resize", place);
        target?.removeEventListener("scroll", place);
      }
    }
  });
}

export function setupSpeed(
  button: HTMLButtonElement,
  onChange: (value: number) => void,
) {
  const menu = document.querySelector<HTMLElement>("#rates")!;
  const options = [...menu.querySelectorAll("button")];
  const label = button.querySelector("strong")!;
  anchorMenu(menu, button, 280);
  for (const option of options) {
    option.tabIndex = -1;
    option.autofocus = option.ariaChecked === "true";
    option.onclick = () => {
      for (const other of options) {
        other.ariaChecked = String(other === option);
        other.autofocus = other === option;
      }
      button.value = option.value;
      label.textContent = option.textContent;
      onChange(Number(option.value));
      menu.hidePopover();
      button.focus({ preventScroll: true });
    };
  }
  button.onkeydown = (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      menu.showPopover();
    }
  };
  menu.onkeydown = (event) => {
    const index = options.findIndex(
      (option) => option === document.activeElement,
    );
    switch (event.key) {
      case "ArrowDown":
        options[(index + 1) % options.length].focus();
        break;
      case "ArrowUp":
        options[(index + options.length - 1) % options.length].focus();
        break;
      case "Home":
        options[0].focus();
        break;
      case "End":
        options[options.length - 1].focus();
        break;
      case "Tab":
        menu.hidePopover();
        return;
      default:
        return;
    }
    event.preventDefault();
  };
}
