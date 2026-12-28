// Keeps each element with an id and data-live="20" up to date, by looking at the page again every
// 20 seconds. One look is for every part that's due. Only parts to read: docs/live.md says why.
(() => {
  const TICK = 1000;
  const PATIENCE = 30_000;
  const PARTS = "[data-live][id]";
  const states = new WeakMap();
  const touched = new WeakSet(); // Parts in which somebody filled in something.
  let asking = false;
  let wasStale = false;
  let voice;

  const address = () => location.href.split("#")[0];
  const every = (part) => Number(part.dataset.live) * 1000;
  const withId = (page, id) => page.querySelectorAll(`[id="${CSS.escape(id)}"]`);
  const clock = (time) => time.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

  function find() {
    const parts = [...document.querySelectorAll(PARTS)].filter(
      (part) => every(part) > 0 && withId(document, part.id).length === 1,
    );
    for (const part of parts) {
      if (states.has(part)) continue;
      states.set(part, {
        shown: part.innerHTML,
        next: performance.now() + every(part),
        seen: new Date(),
        isStale: false,
        isGone: false,
      });
    }
    if (parts.length && !voice?.isConnected) {
      // One for the page, so that three parts that change at once are heard once.
      voice = document.createElement("p");
      voice.setAttribute("role", "status");
      voice.style.cssText = "position:absolute;width:1px;height:1px;margin:0;overflow:hidden;clip-path:inset(50%)";
      document.body.append(voice);
    }
    return parts;
  }

  function isBusy(part) {
    const focused = document.activeElement;
    return touched.has(part) || (focused !== part && part.contains(focused));
  }

  function note(part, ...content) {
    const state = states.get(part);
    if (!state.note?.isConnected) {
      state.note = document.createElement("p");
      state.note.className = "live-note";
      part.after(state.note);
    }
    state.note.replaceChildren(...content);
    state.note.hidden = !content.length;
  }

  function goStale(part) {
    const state = states.get(part);
    if (state.isStale || state.isGone) return;
    state.isStale = true;
    note(part, `No answer. This is from ${clock(state.seen)} and may be out of date.`);
  }

  /** The server doesn't show it to this visitor any more. Then we don't either. */
  function withdraw(part) {
    const state = states.get(part);
    if (state.isGone) return false;
    Object.assign(state, { shown: null, isStale: false, isGone: true });
    part.replaceChildren();
    const again = document.createElement("a");
    again.href = address();
    again.textContent = "Load the page again";
    note(part, "This part isn’t shown any more. ", again);
    return true;
  }

  /** Whether something changed. */
  function update(part, page) {
    const state = states.get(part);
    const found = withId(page, part.id);
    if (!found.length) return withdraw(part);
    if (found.length > 1) {
      goStale(part);
      return false;
    }
    if (isBusy(part)) {
      state.next = 0; // As soon as nobody is in it.
      return false;
    }
    const fresh = found[0].innerHTML;
    const isNew = fresh !== state.shown;
    if (state.isStale) note(part);
    Object.assign(state, { shown: fresh, seen: new Date(), isStale: false, isGone: false });
    if (isNew) {
      part.innerHTML = fresh;
      note(part, `Changed at ${clock(state.seen)}.`);
    }
    return isNew;
  }

  /** The page, or null if this visitor may not see it now. */
  async function ask(asked) {
    const answer = await fetch(asked, {
      headers: { Accept: "text/html" },
      redirect: "manual", // This is where the last redirect led, so another one is most likely a login.
      signal: AbortSignal.timeout(PATIENCE),
    });
    if (answer.type === "opaqueredirect" || answer.status === 401 || answer.status === 403) return null;
    if (!answer.ok || !answer.headers.get("Content-Type")?.startsWith("text/html")) {
      throw new Error(`No page: ${answer.status}`);
    }
    return new DOMParser().parseFromString(await answer.text(), "text/html");
  }

  /** Changes the parts, and keeps what has the focus where it is on the screen. */
  function steadily(change) {
    const focused = document.activeElement;
    const top = focused?.getBoundingClientRect().top;
    const isInView = focused !== document.body && top >= 0 && top <= innerHeight;
    change();
    if (!isInView) return;
    const moved = focused.getBoundingClientRect().top - top;
    if (moved) scrollBy({ top: moved, behavior: "instant" });
  }

  function say(changed, isAnswered) {
    const isStale = find().some((part) => states.get(part).isStale);
    const said = [];
    if (isStale && !wasStale) said.push("No answer. This page may be out of date.");
    if (!isStale && wasStale && isAnswered) said.push("This page is up to date again.");
    wasStale = isStale;
    if (changed.length) {
      const text = changed
        .map((part) => part.textContent.replace(/\s+/g, " ").trim() || "A part isn’t shown any more")
        .join(". ");
      said.push(`Changed at ${clock(new Date())}${text.length > 150 ? "" : `: ${text}`}.`);
    }
    if (said.length) voice.textContent = said.join(" ");
  }

  async function look(isNow) {
    if (document.hidden || asking) return;
    const started = performance.now();
    const due = find().filter(
      (part) => (isNow || states.get(part).next <= started + TICK / 2) && !isBusy(part),
    );
    if (!due.length) return;
    asking = true;
    const asked = address();
    let page;
    try {
      page = await ask(asked);
    } catch {
      page = undefined; // No connection, or nothing that we can use.
    }
    asking = false;
    const took = performance.now() - started;
    for (const part of due) {
      // The next time that's still to come. Those that were missed aren't made up for.
      states.get(part).next = started + every(part) * (Math.floor(took / every(part)) + 1);
    }
    if (address() !== asked) {
      for (const part of due) states.get(part).next = 0;
      return;
    }
    const parts = find();
    let changed = [];
    steadily(() => {
      if (page === undefined) {
        for (const part of parts) if (due.includes(part)) goStale(part);
      } else if (page === null) {
        changed = parts.filter(withdraw);
      } else {
        changed = parts.filter(
          (part) =>
            part.isConnected && (due.includes(part) || states.get(part).isStale) && update(part, page),
        );
      }
    });
    say(changed, Boolean(page));
  }

  document.addEventListener("input", (event) => {
    let part = event.target.closest?.(PARTS);
    while (part) {
      touched.add(part);
      part = part.parentElement?.closest(PARTS);
    }
  });
  document.addEventListener("visibilitychange", () => look(true));
  setInterval(() => look(false), TICK);
  find();
})();
