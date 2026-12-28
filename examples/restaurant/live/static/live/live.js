// Asks whether the page is still right, and lets Turbo bring it up to date. See live/pages.py.
(() => {
  let sending = false;
  let asking = false;
  let last = 0;
  let failed = 0;

  const typing = () =>
    [...document.querySelectorAll("main input, main textarea")].some(
      (box) => box.type !== "hidden" && box.value !== box.defaultValue,
    );

  function say(isDown) {
    const note = document.querySelector("[data-live-down]");
    if (note) note.hidden = !isDown;
  }

  async function look(now) {
    const page = document.querySelector("[data-live-stamp]");
    if (!page || document.hidden || sending || asking || typing()) return;
    const every = Number(page.dataset.liveEvery) * 1000;
    if (!now && Date.now() - last < every) return;
    asking = true;
    last = Date.now();
    const address = location.href;
    try {
      const answer = await fetch(address, { headers: { "X-Live": "1" }, cache: "no-store" });
      if (answer.status >= 500) throw new Error(answer.status);
      failed = 0;
      say(false);
      // Not the short answer: logged out, or the page is gone. Show whatever it is now.
      if (!answer.headers.get("X-Live")) return location.reload();
      const stamp = await answer.text();
      const same = page.isConnected && page.dataset.liveStamp === stamp;
      if (!same && !sending && !typing() && location.href === address) {
        Turbo.visit(address, { action: "replace" });
      }
    } catch {
      failed += 1;
      if (failed > 1) say(true); // Once can be a phone that changes from one network to another.
    } finally {
      asking = false;
    }
  }

  document.addEventListener("turbo:submit-start", () => (sending = true));
  document.addEventListener("turbo:submit-end", () => (sending = false));
  document.addEventListener("visibilitychange", () => look(true));
  addEventListener("online", () => look(true));
  setInterval(look, 500, false);
})();
