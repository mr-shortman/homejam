/** The start page: covers that set the color, the script that runs, and the way of a song while somebody scrolls. */

const all = <E extends Element = HTMLElement>(selector: string, root: ParentNode = document) => [...root.querySelectorAll<E>(selector)];

export function startPage(keepColor: (color: string) => void): void {
  covers(keepColor);
  terminal();
  scene();
}

/** A cover gives the page its accent, and the app in the pictures plays that album. */
function covers(keepColor: (color: string) => void): void {
  const stage = document.querySelector<HTMLElement>("[data-stage]");
  if (!stage) return;
  const root = document.documentElement;
  const first = stage.dataset["stage"] ?? "";
  const buttons = all<HTMLButtonElement>("[data-cover]", stage);
  const pictures = all<HTMLImageElement>("img", stage).map((image) => ({ image, name: image.src.replace(`-${first}`, "-{cover}") }));
  let present = first;

  const press = () => {
    for (const button of buttons) button.setAttribute("aria-pressed", String(button.dataset["cover"] === present));
  };

  /** The new picture fades in above the old one, once it is there. */
  const show = async (cover: string) => {
    present = cover;
    press();
    await Promise.all(
      pictures.map(async (picture) => {
        const next = picture.image.cloneNode() as HTMLImageElement;
        next.classList.remove("arriving");
        next.src = picture.name.replace("{cover}", cover);
        // The one of the other brightness is hidden and may wait.
        if (getComputedStyle(picture.image).display !== "none") await next.decode().catch(() => {});
        if (present !== cover) return;
        const old = picture.image;
        picture.image = next;
        next.classList.add("arriving");
        old.after(next);
        setTimeout(() => {
          old.remove();
          next.classList.remove("arriving");
        }, 700);
      }),
    );
  };

  for (const button of buttons) {
    const { cover = "", hue = "", tint = "" } = button.dataset;
    button.addEventListener("click", () => {
      if (present === cover) return;
      root.style.setProperty("--hue", hue);
      root.style.setProperty("--tint", tint);
      keepColor(`${hue} ${tint}`);
      void show(cover);
    });
    // Ready when it is clicked.
    button.addEventListener("pointerenter", () => {
      for (const { image, name } of pictures) if (getComputedStyle(image).display !== "none") new Image().src = name.replace("{cover}", cover);
    });
  }

  // Somebody who comes back finds the cover of the color that was chosen.
  const hue = Number(root.style.getPropertyValue("--hue") || Number.NaN);
  const chosen = buttons.find((button) => Number(button.dataset["hue"]) === hue)?.dataset["cover"];
  if (chosen && chosen !== first) void show(chosen);
}

const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** The lines come one after the other, once somebody sees them. */
function terminal(): void {
  const screen = document.querySelector<HTMLElement>("[data-terminal]");
  if (!screen || calm()) return;
  screen.classList.add("waiting");
  const observer = new IntersectionObserver(
    ([entry]) => {
      if (!entry?.isIntersecting) return;
      screen.classList.replace("waiting", "running");
      observer.disconnect();
    },
    { threshold: 0.35 },
  );
  observer.observe(screen);
}

const STEPS = 6;

/** Stands still while the steps appear. Without space or with little motion everything is there at once. */
function scene(): void {
  const section = document.querySelector<HTMLElement>("[data-scene]");
  if (!section) return;
  const roomy = matchMedia("(min-width: 66rem) and (min-height: 43rem) and (prefers-reduced-motion: no-preference)");
  const update = () => {
    section.classList.toggle("live", roomy.matches);
    if (!roomy.matches) return;
    const { top, height } = section.getBoundingClientRect();
    const way = Math.max(0, Math.min(1, -top / (height - innerHeight)));
    // The last step stays for a moment before the page goes on.
    section.dataset["step"] = String(Math.min(STEPS, Math.floor(way * (STEPS + 1.5))));
  };
  addEventListener("scroll", update, { passive: true });
  addEventListener("resize", update);
  roomy.addEventListener("change", update);
  update();
}
