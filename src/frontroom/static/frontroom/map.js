// <div data-map="ID" data-tiles="…" data-credit="…"> shows the places in the JSON element with that id:
// [{lat, lng, title, url, note}]. The same places have to be on the page as a list too.
for (const box of document.querySelectorAll("[data-map]")) {
  const places = JSON.parse(document.getElementById(box.dataset.map).textContent);
  if (!places.length) {
    box.hidden = true;
    continue;
  }
  const map = L.map(box, { scrollWheelZoom: false });
  L.tileLayer(box.dataset.tiles, { attribution: box.dataset.credit, maxZoom: 19 }).addTo(map);
  for (const place of places) {
    const about = document.createElement("div");
    const name = document.createElement(place.url ? "a" : "strong");
    name.textContent = place.title; // Never as HTML: strangers may have written it.
    if (place.url) name.href = place.url;
    about.append(name);
    if (place.note) about.append(document.createElement("br"), place.note);
    L.marker([place.lat, place.lng], { title: place.title, alt: place.title }).addTo(map).bindPopup(about);
  }
  map.fitBounds(places.map((place) => [place.lat, place.lng]), { padding: [30, 30], maxZoom: 16 });
}
