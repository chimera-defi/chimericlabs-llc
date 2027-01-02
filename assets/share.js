// Copy link: the button ships hidden and shows only when the clipboard API can write.
const copyLabel = "Copy link";

for (const button of document.querySelectorAll("[data-copy]")) {
  if (typeof navigator.clipboard?.writeText !== "function" || !button.dataset.copy) continue;
  button.hidden = false;
  let resetTimer;
  let clickGen = 0;
  button.addEventListener("click", async () => {
    const gen = ++clickGen;
    clearTimeout(resetTimer);
    try {
      await navigator.clipboard.writeText(button.dataset.copy);
    } catch {
      if (gen !== clickGen) return;
      clearTimeout(resetTimer);
      button.textContent = copyLabel;
      return;
    }
    if (gen !== clickGen) return;
    clearTimeout(resetTimer);
    button.textContent = "Copied";
    resetTimer = setTimeout(() => { button.textContent = copyLabel; }, 2000);
  });
}
