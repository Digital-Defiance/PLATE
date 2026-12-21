/**
 * Preview background: a view-only backdrop behind the Source and SVG previews, to
 * judge transparent artwork against white, black, grey or any colour. It changes
 * nothing in the image or the download.
 */
export function setupBackdrop(doc: Document): () => void {
  const host = doc.getElementById("result");
  const group = doc.getElementById("preview-backdrop");
  const custom = doc.getElementById("backdrop-colour") as HTMLInputElement | null;
  if (!host || !group) return () => {};
  const buttons = Array.from(group.querySelectorAll<HTMLButtonElement>("[data-backdrop]"));
  const choose = (value: string) => {
    if (value === "checker") {
      delete host.dataset.backdrop;
      host.style.removeProperty("--backdrop");
    } else {
      host.dataset.backdrop = "solid";
      host.style.setProperty("--backdrop", value);
    }
    for (const button of buttons) button.setAttribute("aria-pressed", String(button.dataset.backdrop === value));
    if (custom) custom.closest("label")?.toggleAttribute("data-active", value !== "checker" && !buttons.some(b => b.dataset.backdrop === value));
  };
  const onClick = (event: Event) => {
    const button = (event.target as Element).closest<HTMLButtonElement>("[data-backdrop]");
    if (button) choose(button.dataset.backdrop!);
  };
  const onColour = () => { if (custom) choose(custom.value); };
  group.addEventListener("click", onClick);
  custom?.addEventListener("input", onColour);
  return () => {
    group.removeEventListener("click", onClick);
    custom?.removeEventListener("input", onColour);
  };
}
