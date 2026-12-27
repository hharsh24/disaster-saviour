// Used by the three coordinator pages: Command, Zones and Teams.
// Asks the server for news every 4 seconds. Each page has its own draw() that shows the news.

let news = null;            // the last answer of the server
let lastAnswer = '';        // the same as text, to know if anything changed
let lastUpdate = '';        // when we last heard from the server
let asking = null;          // the question on the screen, such as "remove-3", while we ask "are you sure?"

const zoneById = (id) => [...news.waiting, ...news.closed].find(zone => zone.id === id);
const teamById = (id) => news.teams.find(team => team.id === id);
const teamsAt = (zone) => news.teams.filter(team => team.zone_id === zone.id);
const countOf = (number, word) => `${number} ${word}${number === 1 ? '' : 's'}`;

async function refresh() {
    try {
        const answer = await callServer('/api/command');
        lastUpdate = timeText(new Date());
        showStatus(`Updated ${lastUpdate}`);
        if (JSON.stringify(answer) !== lastAnswer) {
            lastAnswer = JSON.stringify(answer);
            news = answer;
            redraw();
        }
    } catch (error) {
        showStatus(lastUpdate ? `Cannot reach the server. This is from ${lastUpdate}.` : error.message, true);
    }
}

function redraw() {
    const focusedId = document.activeElement ? document.activeElement.id : '';
    byId('ai-problem').hidden = news.ai !== 'failed';
    draw();
    if (focusedId && byId(focusedId)) byId(focusedId).focus();
}

function showStatus(text, isProblem = false) {
    if (byId('status').textContent === text) return;
    byId('status').textContent = text;
    byId('status').classList.toggle('problem', isProblem);
}

// Ask the server to change something, then show the news. Returns true if it worked.
async function act(element, method, address, body) {
    element.disabled = true;
    let problem = '';
    showProblem('');
    try {
        await callServer(address, { method, headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });
        asking = null;
    } catch (error) {
        problem = error.message;
    }
    await refresh();
    element.disabled = false;
    showProblem(problem);
    return !problem;
}

// Stays on the screen until the next action, so nobody misses it.
function showProblem(text) {
    byId('problem').textContent = text;
    byId('problem').hidden = !text;
}

/* ---------- Rows and buttons ---------- */

function row(mark, title, lines, buttons = []) {
    const item = make('li', 'zone');
    const body = make('div', 'zone-body');
    body.append(typeof title === 'string' ? make('p', 'row-title', title) : title);
    body.append(...lines.filter(Boolean).map(line => typeof line === 'string' ? make('p', '', line) : line));
    if (buttons.length) body.append(buttonBox(buttons));
    if (mark) item.append(mark);
    item.append(body);
    return item;
}

function buttonBox(buttons) {
    const box = make('div', 'zone-actions');
    box.append(...buttons);
    return box;
}

function button(id, text, action, style = 'button-plain') {
    const element = make('button', style, text);
    element.type = 'button';
    element.id = id;
    element.addEventListener('click', () => action(element));
    return element;
}

// A button for something important. The first press asks, the second press does it.
function askingButtons(id, text, yesText, action) {
    if (asking !== id) return [button(id, text, () => { asking = id; redraw(); byId(`yes-${id}`).focus(); })];
    return [
        button(`yes-${id}`, yesText, action, 'button'),
        button(`no-${id}`, 'Cancel', () => { asking = null; redraw(); byId(id).focus(); })
    ];
}

// Put rows in a list, and hide its part of the page if there are none.
function fill(id, rows) {
    byId(id).replaceChildren(...rows);
    if (byId(`${id}-part`)) byId(`${id}-part`).hidden = rows.length === 0;
}

const zoneMark = (zone) => make('span', `zone-number ${zone.status === 'pending' ? zone.level : ''}`, zone.number);
const zoneText = (zone) => `${peopleText(zone.people)}, ${DAMAGE_NAMES[zone.damage]}`;

// Opens the photos. For a waiting zone, the coordinator can also correct the AI there.
function photoButton(zone, id) {
    const isWaiting = zone.status === 'pending';
    if (!isWaiting && !zone.photos) return null;
    const see = zone.photos === 1 ? 'See photo' : `See ${zone.photos} photos`;
    const text = !zone.photos ? 'Correct the AI' : isWaiting ? `${see} or correct the AI` : see;
    return button(id, text, () => openPhotos(zone), 'link-button');
}

const correctedText = (zone) => zone.corrected_by ? make('p', 'zone-place', `Corrected by ${zone.corrected_by}`) : '';

function falseAlarmButtons(zone, id) {
    return askingButtons(id, 'False alarm', 'Yes, false alarm', (element) => act(element, 'PATCH', `/api/zone/${zone.id}`, { status: 'false_alarm' }));
}

/* ---------- Correct the AI ---------- */

let correctingId = null;    // the zone whose photos are open

function openPhotos(zone) {
    correctingId = zone.id;
    byId('correct').hidden = zone.status !== 'pending';
    byId('correct').open = !zone.photos;        // with a photo, look at it first
    byId('correct-problem').hidden = true;
    byId('correct-people').value = zone.people;
    byId('correct-damage').value = zone.damage;
    showPhotos(zone);
}

byId('correct-form')?.addEventListener('submit', async (event) => {     // the Teams page has no photos
    event.preventDefault();
    const people = byId('correct-people');
    let problem = people.value === '' || !people.checkValidity() ? 'The number of people must be 0 to 10000.' : '';
    try {
        if (!problem) await sendJson(`/api/zone/${correctingId}/correct`, { people: Number(people.value), damage: byId('correct-damage').value });
    } catch (error) {
        problem = error.message;
    }
    byId('correct-problem').textContent = problem;
    byId('correct-problem').hidden = !problem;
    if (problem) return;
    byId('photos').close();
    refresh();
});

/* ---------- Teams ---------- */

// The coordinator must know if a team sees its job in the app, or if somebody has to call it.
function contactText(team) {
    if (team.contact === 'now') return '';
    const reason = team.contact === 'lost' ? `No contact since ${timeText(new Date(team.last_seen))}.` : 'Not in the app.';
    return make('p', 'zone-warning', `${reason} Call them.`);
}

/* ---------- Map ---------- */

const map = startMap('map');
let layers = [];            // pins and lines on the map
let mapPlaced = false;

function drawOnMap(newLayers) {
    if (!map) return;
    layers.forEach(layer => layer.remove());
    layers = newLayers;
    layers.forEach(layer => layer.addTo(map));
    // The first time, move the map so everything that matters is visible.
    const points = [...news.waiting, ...news.teams.filter(hasPlace)].map(thing => [thing.lat, thing.long]);
    if (!mapPlaced && points.length) {
        map.fitBounds(points, { padding: [50, 50], maxZoom: 13 });
        mapPlaced = true;
    }
}

const teamPins = () => news.teams.filter(hasPlace).map(teamMarker);

function start() {
    refresh();
    setInterval(refresh, 4000);
}
