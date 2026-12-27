// My job page: a rescue team sees where to go, says who was saved, and gets the next job.

let map = null;             // made when it is first shown; a hidden map would get the wrong size
let picker = null;
let layers = [];
let news = null;            // the last answer of the server
let lastAnswer = '';
let lastUpdate = '';
let lastJobId = null;
let askingFalseAlarm = false;

/* ---------- Get data ---------- */

async function refresh() {
    try {
        await sendKeptAnswer();
        const answer = await callServer('/api/my-team');
        lastUpdate = timeText(new Date());
        byId('status').textContent = `Updated ${lastUpdate}. New jobs appear here by themselves.`;
        if (JSON.stringify(answer) !== lastAnswer) {
            lastAnswer = JSON.stringify(answer);
            news = answer;
            draw();
        }
    } catch (error) {
        byId('status').textContent = lastUpdate ? `Cannot reach the server. This is from ${lastUpdate}.` : error.message;
    }
}

/* ---------- No contact ---------- */

// Far away, the phone can lose contact. Then "who was saved" is kept on the phone and sent when contact is back.
const keptAnswer = () => JSON.parse(localStorage.getItem('kept-answer'));

function keepAnswer(address, body) {
    localStorage.setItem('kept-answer', JSON.stringify({ address, body }));
    byId('saved-form').hidden = true;
}

async function sendKeptAnswer() {
    const kept = keptAnswer();
    if (!kept) return;
    let problem = '';
    try {
        await sendJson(kept.address, kept.body);
    } catch (error) {
        if (!error.status) throw error;     // still no contact, so keep it
        problem = `Your answer was not saved. ${error.message}`;
    }
    localStorage.removeItem('kept-answer');
    showProblem(problem);
}

function showProblem(text) {
    byId('problem').textContent = text;
    byId('problem').hidden = !text;
    if (text) byId('problem').scrollIntoView({ block: 'center' });
}

/* ---------- Draw ---------- */

function draw() {
    const { team, job } = news;
    const jobId = job ? job.id : null;
    if (lastJobId !== jobId) {          // do not finish a new job with the old form
        lastJobId = jobId;
        byId('saved-form').hidden = true;
        askingFalseAlarm = false;
        if (job && navigator.userActivation?.hasBeenActive) navigator.vibrate?.(300);
    }
    byId('place-part').hidden = false;
    byId('job-part').hidden = !hasPlace(team);      // first we must know where the team is
    document.title = job ? `Zone ${job.number} - go now` : 'My job - Disaster Saviour';

    const isClosed = job && job.status !== 'pending';
    if (isClosed) show(`Zone ${job.number} is finished`, closedDetails());
    else if (job) show(`Go to zone ${job.number}`, jobDetails(team, job));
    else if (team.is_ready) show('No job right now', [make('p', '', 'Stay ready. Your next job shows here.')]);
    else show('Ready for the next job?', [
        make('p', '', 'If people are with you, take them to a safe place first. Then check your place below and press this button. You get no new job before that.'),
        buttonBox([button('We are ready for the next job', () => act('/api/my-team/ready', {}), 'button button-big')])
    ]);
    drawMap();
}

function show(title, parts) {
    byId('job-title').textContent = title;
    byId('job').replaceChildren(...parts);
}

function jobDetails(team, job) {
    const lines = [
        make('p', 'job-people', `${wayText(news.way)} from you`),
        make('p', 'job-people', `${LEVEL_NAMES[job.level]}: ${peopleText(job.people)}, ${DAMAGE_NAMES[job.damage]}`)
    ];
    if (job.people > team.carries) lines.push(make('p', '', `You can take ${team.carries} in one trip.`));
    if (news.other_teams.length) lines.push(make('p', '', `Also going there: ${news.other_teams.join(', ')}.`));
    lines.push(make('p', 'zone-place', `Sent ${timeText(new Date(team.sent_at))} by ${team.sent_by}. Position ${job.lat.toFixed(5)}, ${job.long.toFixed(5)}`));

    if (askingFalseAlarm) {
        return [...lines, buttonBox([
            button('Yes, false alarm', () => act('/api/my-team/finish', { zone_id: job.id, result: 'false_alarm' }), 'button'),
            button('Cancel', () => { askingFalseAlarm = false; draw(); })
        ])];
    }
    const directions = make('a', 'button-plain', 'Google Maps (needs internet)');
    directions.href = `https://www.google.com/maps/dir/?api=1&destination=${job.lat},${job.long}`;
    directions.target = '_blank';
    directions.rel = 'noopener';
    return [
        ...lines,
        buttonBox([button('We saved them', openSavedForm, 'button button-big')]),
        buttonBox([
            ...(job.photos ? [button('See photo', () => showPhotos(job))] : []),
            directions,
            button('Nobody needs help here', () => { askingFalseAlarm = true; draw(); })
        ])
    ];
}

// Another team said that nobody is left. This team still has to say how many people it saved.
function closedDetails() {
    return [make('p', '', 'Nobody is left there. How many people did you save?'), buttonBox([button('Tell us', openSavedForm, 'button button-big')])];
}

function buttonBox(buttons) {
    const box = make('div', 'zone-actions');
    box.append(...buttons);
    return box;
}

function button(text, action, style = 'button-plain') {
    const element = make('button', style, text);
    element.type = 'button';
    element.addEventListener('click', action);
    return element;
}

/* ---------- Who was saved ---------- */

function openSavedForm() {
    const { team, job } = news;
    byId('saved').value = job.status === 'pending' ? Math.min(job.people, team.carries) : 0;
    byId('people-left').value = '';
    askIfAnyoneIsLeft(true);
    byId('saved-form').hidden = false;
    byId('saved').select();
    byId('saved-form').scrollIntoView({ block: 'nearest' });
}

// Either the question or the number box. Never both: a wrong tap could close a place with people in it.
function askIfAnyoneIsLeft(ask) {
    byId('ask-left').hidden = !ask;
    byId('left-part').hidden = ask;
}

function finish(peopleLeft) {
    // An empty box must not count as 0: that would hide people who still wait.
    const wrongBox = [byId('saved'), ...(peopleLeft === undefined ? [byId('people-left')] : [])]
        .find(box => box.value === '' || !box.checkValidity());
    if (wrongBox) return wrongBox.focus();
    act('/api/my-team/finish', {
        zone_id: news.job.id, result: 'saved', saved: Number(byId('saved').value),
        people_left: peopleLeft ?? Number(byId('people-left').value)
    });
}

byId('nobody-left').addEventListener('click', () => finish(0));
byId('some-left').addEventListener('click', () => {
    askIfAnyoneIsLeft(false);
    byId('people-left').focus();
});
byId('saved-cancel').addEventListener('click', () => { byId('saved-form').hidden = true; });
byId('saved-form').addEventListener('submit', (event) => {
    event.preventDefault();         // Enter in the first box must not say "nobody is left"
    if (!byId('left-part').hidden) finish();
});

/* ---------- Map ---------- */

function drawMap() {
    const { team, job, zones } = news;
    if (!picker) {
        map = startMap('map');
        picker = placePicker(map, { needExact: false, onChoose: (place) => act('/api/my-team/position', place) });
        if (map) map.on('click', (event) => {
            const place = event.latlng.wrap();
            picker.choose(place.lat, place.lng);
        });
        // A new team has no place yet. Show the zones, so it can find itself on the map.
        if (map && zones.length) map.fitBounds(zones.map(zone => [zone.lat, zone.long]), { padding: [50, 50], maxZoom: 11 });
        else if (map && lastPlace()) map.setView(lastPlace(), 11);
    }
    if (!map) return;
    layers.forEach(layer => layer.remove());
    layers = zones.map(zoneMarker);
    if (hasPlace(team)) layers.push(teamMarker(team));
    if (job) {
        const line = [[team.lat, team.long], [job.lat, job.long]];
        layers.push(zoneMarker(job), L.polyline(line, { color: '#1b2733', weight: 3, opacity: 0.8, interactive: false }));
        map.fitBounds(line, { padding: [50, 50], maxZoom: 14 });
    } else if (hasPlace(team)) {
        map.setView([team.lat, team.long], Math.max(map.getZoom(), 12));
    }
    layers.forEach(layer => layer.addTo(map));
}

/* ---------- Actions ---------- */

// Tell the server something, then show the news. Returns true if it worked.
async function act(address, body) {
    let problem = '';
    try {
        await sendJson(address, body);
        askingFalseAlarm = false;
    } catch (error) {
        problem = error.message;
        if (!error.status && address.endsWith('/finish')) {
            keepAnswer(address, body);
            problem = 'No contact with the server. Your answer is kept on this phone. Leave this page open: it is sent when contact is back.';
        }
    }
    if (!keptAnswer()) await refresh();
    showProblem(problem);
    return !problem;
}

refresh();
setInterval(refresh, 4000);
