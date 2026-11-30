// Copy link: the button ships hidden and shows only when the clipboard API exists.
const copyLabel = "Copy link";

for (const button of document.querySelectorAll("[data-copy]")) {
  if (!navigator.clipboard) continue;
  button.hidden = false;
  button.addEventListener("click", async () => {
    await navigator.clipboard.writeText(button.dataset.copy);
    button.textContent = "Copied";
    setTimeout(() => { button.textContent = copyLabel; }, 2000);
  });
}
