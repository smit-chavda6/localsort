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

// The address isn't written on the page: the button opens the visitor's email app, and copies the address for those without one.
const email = document.querySelector<HTMLButtonElement>("#email");
if (email) {
  email.hidden = false;
  email.addEventListener("click", async () => {
    const to = atob(email.dataset.to!);
    const say = document.querySelector<HTMLElement>("#emailed")!;
    const copied = await navigator.clipboard.writeText(to).then(() => true, () => false);
    say.textContent = copied ? "Opening your email app. The address is copied too, so you can paste it anywhere." : "Opening your email app.";
    location.href = "mailto:" + to;
  });
}

// Offer the visitor's own system first.
if (/Linux/.test(navigator.platform) && matchMedia("(pointer: fine)").matches) document.documentElement.classList.add("linux");
