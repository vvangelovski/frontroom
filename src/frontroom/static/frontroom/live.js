// Keeps the parts with data-live="20" up to date, by fetching the page again every 20 seconds.
for (const part of document.querySelectorAll("[data-live][id]")) {
  let shown = part.innerHTML;
  const said = document.createElement("p");
  said.className = "live-note";
  said.setAttribute("role", "status");
  part.after(said);
  const look = async () => {
    if (document.hidden) return;
    let answer;
    try {
      answer = await fetch(location.href, { headers: { Accept: "text/html" } });
    } catch {
      return; // No connection. The next look may work.
    }
    if (!answer.ok) return;
    const page = new DOMParser().parseFromString(await answer.text(), "text/html");
    const fresh = page.getElementById(part.id)?.innerHTML;
    if (fresh === undefined || fresh === shown) return;
    shown = part.innerHTML = fresh;
    const time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    said.textContent = `Changed at ${time}.`;
  };
  setInterval(look, Number(part.dataset.live) * 1000);
  document.addEventListener("visibilitychange", look);
}
