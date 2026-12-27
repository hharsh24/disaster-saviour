// Small helpers used by every page.

const byId = (id) => document.getElementById(id);

const LEVEL_NAMES = { critical: 'Critical', high: 'High', medium: 'Medium', low: 'Low' };
const DAMAGE_NAMES = { severe: 'severe damage', moderate: 'moderate damage', none: 'no damage seen' };

function peopleText(count) {
    if (count === 0) return 'No people seen';
    return count === 1 ? '1 person seen' : `${count} people seen`;
}

// "7.4 km north-east", "350 m north". For "go ..." and for "it is ... from here".
function wayText({ metres, direction }) {
    if (metres < 30) return 'less than 30 m';
    return `${metres < 1000 ? `${Math.round(metres / 10) * 10} m` : `${(metres / 1000).toFixed(1)} km`} ${direction}`;
}

function percent(number) {
    return `${Math.round(number * 100)}%`;
}

// "12:40 am", or "21 Dec 12:40 am" if it was not today.
function timeText(date) {
    const time = date.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' });
    if (date.toDateString() === new Date().toDateString()) return time;
    return `${date.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })} ${time}`;
}

// "2 people seen. Damage seen: flood (81% sure)."
function foundText(found) {
    const surest = {};      // the AI can draw many boxes for one flood; name it once
    found.damage.forEach(d => { surest[d.name] = Math.max(surest[d.name] || 0, d.confidence); });
    const damage = Object.entries(surest).map(([name, sure]) => `${name.replace('_', ' ')} (${percent(sure)} sure)`);
    return `${peopleText(found.people.length)}. ` + (damage.length ? `Damage seen: ${damage.join(', ')}.` : 'No damage seen.');
}

// Make an HTML element. Text is added as plain text, never as HTML,
// so nobody can put code in a username and run it here.
function make(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
}

// Call our server. Returns the answer, or throws an error with a message to show.
async function callServer(url, options) {
    let response;
    try {
        response = await fetch(url, options);
    } catch {
        throw new Error('Cannot reach the server. Check that it is running, then try again.');
    }
    const data = await response.json().catch(() => ({}));
    if (response.ok) return data;
    if (response.status === 401) window.location.href = '/';
    const error = new Error(typeof data.detail === 'string' ? data.detail : 'The server could not do that. Try again.');
    error.status = response.status;
    throw error;
}

function sendJson(url, body) {
    return callServer(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
    });
}

async function signOut() {
    try { await callServer('/api/logout', { method: 'POST' }); } catch { /* leave anyway */ }
    window.location.href = '/';
}

// Start a map. Returns null if the map library did not load,
// so the rest of the page can keep working.
function startMap(id) {
    const box = document.getElementById(id);
    if (!window.L) {
        box.classList.add('map-failed');
        box.textContent = 'The map could not load. The rest of this page still works.';
        return null;
    }
    const map = L.map(box).setView([28.6139, 77.2090], 9);
    L.control.scale({ imperial: false }).addTo(map);
    const note = addGrid(map);
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
        maxZoom: 19
    }).on('tileerror', () => { note.hidden = false; }).on('tileload', () => { note.hidden = true; }).addTo(map);
    return map;
}

// Map pictures need internet. Pins do not. So there is always a grid of squares under the pictures:
// without internet you see the grid, and can still judge how far things are. Returns the note that explains it.
function addGrid(map) {
    const KM_PER_DEGREE = 111.32;
    map.createPane('grid').style.zIndex = 150;      // map pictures are at 200, so they cover it
    const lines = L.layerGroup().addTo(map);
    const note = make('p', 'map-note');
    note.hidden = true;
    const corner = L.control({ position: 'topright' });
    corner.onAdd = () => note;
    corner.addTo(map);

    function draw() {
        lines.clearLayers();
        const view = map.getBounds();
        const narrower = Math.cos(Math.round(map.getCenter().lat) * Math.PI / 180);     // degrees get narrower near the poles
        const kmPerPixel = 40075 * narrower / (256 * 2 ** map.getZoom());
        const km = roundUp(kmPerPixel * 80);        // a square is 80 to 200 pixels wide
        note.textContent = `No internet, so no map pictures. Each square is ${km < 1 ? `${Math.round(km * 1000)} m` : `${km} km`} wide. Up is north.`;
        const line = (from, to) => L.polyline([from, to], { pane: 'grid', color: '#b9c4cd', weight: 1, interactive: false }).addTo(lines);
        const high = km / KM_PER_DEGREE;
        const wide = high / narrower;
        for (let lat = Math.ceil(view.getSouth() / high) * high; lat < view.getNorth(); lat += high) line([lat, view.getWest()], [lat, view.getEast()]);
        for (let long = Math.ceil(view.getWest() / wide) * wide; long < view.getEast(); long += wide) line([view.getSouth(), long], [view.getNorth(), long]);
    }
    map.on('moveend resize', draw);
    draw();
    return note;
}

// The next easy number: 1, 2, 5, 10, 20, 50 and so on.
function roundUp(number) {
    const power = 10 ** Math.floor(Math.log10(number));
    return [1, 2, 5, 10].map(step => step * power).find(step => step >= number);
}

// Draw a saved photo on a canvas, then a box around each thing the AI found.
async function drawPhoto(canvas, address, found) {
    const photo = new Image();
    photo.src = address;
    await photo.decode();
    const scale = Math.max(1, 900 / photo.width);       // small photos need sharp labels too
    canvas.width = photo.width * scale;
    canvas.height = photo.height * scale;
    const pen = canvas.getContext('2d');
    pen.drawImage(photo, 0, 0, canvas.width, canvas.height);

    const line = canvas.width / 250;
    const textHeight = canvas.width / 34;
    const gap = line * 1.5;
    pen.lineWidth = line;
    pen.font = `600 ${textHeight}px "Segoe UI", Roboto, sans-serif`;
    pen.textBaseline = 'top';

    function drawBox(thing, colour) {
        const [left, top, right, bottom] = thing.box.map(n => n * scale);
        const label = `${thing.name.replace('_', ' ')} ${percent(thing.confidence)}`;
        const labelWidth = pen.measureText(label).width + gap * 2;
        const labelHeight = textHeight + gap * 2;
        const labelLeft = Math.min(left, canvas.width - labelWidth);
        const labelTop = top >= labelHeight ? top - labelHeight : top;
        pen.strokeStyle = pen.fillStyle = colour;
        pen.strokeRect(left, top, right - left, bottom - top);
        pen.fillRect(labelLeft, labelTop, labelWidth, labelHeight);
        pen.fillStyle = '#fff';
        pen.fillText(label, labelLeft + gap, labelTop + gap);
    }
    found.damage.forEach(d => drawBox(d, '#c4500a'));
    found.people.forEach(p => drawBox(p, '#0a5ea8'));
}
