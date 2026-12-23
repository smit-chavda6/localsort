// The pile: one button sorts it, and mixes it up again.
const table = document.querySelector<HTMLElement>(".table")!;
const sort = document.querySelector<HTMLButtonElement>("#sort")!;
const said = document.querySelector<HTMLElement>("#said")!;
sort.hidden = false;
table.classList.replace("sorted", "piled");
requestAnimationFrame(() => requestAnimationFrame(() => table.classList.add("moves")));
sort.addEventListener("click", () => {
  const sorted = table.classList.toggle("sorted");
  table.classList.toggle("piled", !sorted);
  sort.textContent = sorted ? "Mix them up again" : "Sort these photos";
  said.textContent = sorted ? "The photos are now in nine folders." : "The photos are mixed up again.";
});

// The tour: a list of jobs, and the screen for the chosen one.
const tabs = [...document.querySelectorAll<HTMLButtonElement>("[role=tab]")];
function show(tab: HTMLButtonElement, focus = false) {
  for (const t of tabs) {
    const on = t === tab;
    t.setAttribute("aria-selected", String(on));
    t.tabIndex = on ? 0 : -1;
    document.getElementById(t.getAttribute("aria-controls")!)!.hidden = !on;
  }
  if (focus) tab.focus();
}
tabs.forEach((t, i) => {
  t.addEventListener("click", () => show(t));
  t.addEventListener("keydown", (e) => {
    const to = { ArrowDown: i + 1, ArrowRight: i + 1, ArrowUp: i - 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    show(tabs[(to + tabs.length) % tabs.length], true);
  });
});

// Offer the visitor's own system first.
if (/Linux/.test(navigator.platform) && matchMedia("(pointer: fine)").matches) document.documentElement.classList.add("linux");
