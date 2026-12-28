// Copies the address of the page. The button stays hidden without this script.
const button = document.querySelector(".share button");
if (button && navigator.clipboard) {
  const status = button.nextElementSibling;
  button.parentElement.hidden = false;
  button.addEventListener("click", async () => {
    await navigator.clipboard.writeText(document.querySelector("link[rel=canonical]").href);
    status.textContent = status.dataset.copied;
    setTimeout(() => { status.textContent = ""; }, 2000);
  });
}
