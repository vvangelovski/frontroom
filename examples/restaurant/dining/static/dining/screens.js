// The minutes on the tickets, and a sound for what's new.
(() => {
  let context;
  let known;

  function tick() {
    for (const part of document.querySelectorAll("[data-since]")) {
      const minutes = Math.floor((Date.now() - new Date(part.dataset.since)) / 60000);
      const wait = part.querySelector("[data-wait]");
      if (wait && minutes >= 0) wait.textContent = minutes ? `${minutes} min` : "just now";
      part.classList.toggle("is-late", minutes >= Number(part.dataset.late));
    }
  }

  function ring() {
    if (context?.state !== "running") return;
    [0, 0.18].forEach((after, step) => {
      const tone = context.createOscillator();
      const volume = context.createGain();
      const at = context.currentTime + after;
      tone.frequency.value = step ? 1175 : 880;
      volume.gain.setValueAtTime(0.5, at);
      volume.gain.exponentialRampToValueAtTime(0.001, at + 0.5);
      tone.connect(volume).connect(context.destination);
      tone.start(at);
      tone.stop(at + 0.5);
    });
  }

  function show() {
    const button = document.querySelector("[data-sound]");
    if (!button) return;
    const isOn = context?.state === "running";
    button.setAttribute("aria-pressed", isOn);
    button.textContent = isOn ? "Sound is on" : "Turn sound on";
  }

  function update() {
    tick();
    show();
    const now = new Set([...document.querySelectorAll("[data-alert]")].map((e) => e.dataset.alert));
    if (known && [...now].some((name) => !known.has(name))) ring();
    known = now;
  }

  // Browsers only allow sound after somebody has pressed something on the page.
  document.addEventListener("click", async (event) => {
    if (!event.target.closest("[data-sound]")) return;
    const isOn = context?.state === "running";
    // A new one can be running already, or not yet: that differs by browser.
    context ??= new AudioContext();
    await (isOn ? context.suspend() : context.resume());
    show();
    ring();
  });
  document.addEventListener("turbo:load", update);
  document.addEventListener("turbo:render", update);
  setInterval(tick, 5000);
})();
