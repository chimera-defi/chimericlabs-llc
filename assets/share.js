// Copy link: the button ships hidden and shows only when the clipboard API can write.
const copyLabel = "Copy link";

for (const button of document.querySelectorAll("[data-copy]")) {
  if (typeof navigator.clipboard?.writeText !== "function" || !button.dataset.copy) continue;
  button.hidden = false;
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(button.dataset.copy);
    } catch {
      return;
    }
    button.textContent = "Copied";
    setTimeout(() => { button.textContent = copyLabel; }, 2000);
  });
}
