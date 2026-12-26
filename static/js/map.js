function initMap(id, center=[19.0760, 72.8777], zoom=12) {
    const map = L.map(id, {
        zoomControl: true
    }).setView(center, zoom);

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19
    }).addTo(map);

    // Fix invisible map issue
    setTimeout(() => {
        map.invalidateSize();
    }, 350);

    return map;
}

function placeBusMarker(map, lat, lng, label = "") {
    return L.marker([lat, lng]).addTo(map).bindPopup(label);
}
