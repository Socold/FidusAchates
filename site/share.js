// The share menu: the system dialog where there is one, otherwise the list of links.
const menu = document.querySelector(".share");
if (menu) {
  const url = document.querySelector("link[rel=canonical]").href;
  const button = menu.querySelector("button");
  menu.querySelector("summary").addEventListener("click", (event) => {
    if (!navigator.share || !matchMedia("(pointer: coarse)").matches) return;
    event.preventDefault();
    navigator.share({ title: document.querySelector("h1").textContent, url }).catch(() => {});
  });
  if (navigator.clipboard) {
    button.parentElement.hidden = false;
    const label = button.textContent;
    button.addEventListener("click", async () => {
      await navigator.clipboard.writeText(url);
      button.textContent = button.dataset.copied;
      setTimeout(() => { button.textContent = label; }, 2000);
    });
  }
  document.addEventListener("click", (event) => { if (!menu.contains(event.target)) menu.open = false; });
  document.addEventListener("keydown", (event) => { if (event.key === "Escape") menu.open = false; });
}
