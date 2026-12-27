// Teams page: the pass key, all teams, and adding a team that has no phone.

let movingTeam = null;      // the team whose new place the next map click sets

function draw() {
    const { teams, waiting } = news;
    const free = teams.filter(team => team.zone_id === null && team.is_ready).length;
    byId('summary-text').textContent = teams.length ? `${countOf(teams.length, 'team')}, ${free} free` : 'No teams yet';
    byId('pass-key').textContent = news.pass_key;
    fill('teams', teams.map(teamRow));
    if (map) drawOnMap([...waiting.map(zoneMarker), ...teamPins()]);
}

function teamRow(team) {
    if (movingTeam && movingTeam.id === team.id) {
        return row(null, team.name, [`Click the map where ${team.name} is now.`],
            [button(`stop-move-${team.id}`, 'Cancel', () => { movingTeam = null; redraw(); })]);
    }
    const lines = [stateText(team), `Can take ${team.carries} in one trip`, contactText(team)];
    if (team.zone_id !== null) return row(null, team.name, lines);

    const ready = button(`ready-${team.id}`, 'Ready now', (element) => act(element, 'POST', `/api/team/${team.id}/ready`));
    const remove = askingButtons(`remove-${team.id}`, 'Remove', 'Yes, remove', (element) => act(element, 'DELETE', `/api/team/${team.id}`));
    if (remove.length > 1) return row(null, team.name, lines, remove);
    return row(null, team.name, lines, [
        ...(team.is_ready ? [] : [ready]),
        button(`move-${team.id}`, hasPlace(team) ? 'Change place' : 'Mark its place', () => startMoving(team)),
        ...remove
    ]);
}

function stateText(team) {
    if (team.zone_id !== null) return `Sent to zone ${zoneById(team.zone_id).number}`;
    if (!hasPlace(team)) return make('p', 'zone-warning', 'We do not know where it is, so it gets no job.');
    return team.is_ready ? 'Free' : 'Not ready for a new job yet';
}

/* ---------- Map ---------- */

const picker = placePicker(map, { needExact: false });
if (map) {
    if (lastPlace()) map.setView(lastPlace(), 11);
    map.on('click', (event) => {
        const { lat, lng } = event.latlng.wrap();
        if (!movingTeam) return picker.choose(lat, lng);
        const { id } = movingTeam;
        movingTeam = null;
        act({}, 'PATCH', `/api/team/${id}`, { lat, long: lng });
    });
}

function startMoving(team) {
    movingTeam = team;
    redraw();
    byId('map').scrollIntoView({ block: 'nearest' });
}

/* ---------- Forms ---------- */

byId('key-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const worked = await act(event.submitter, 'PUT', '/api/pass-key', { pass_key: byId('new-key').value });
    if (worked) event.target.reset();
});

byId('team-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    let problem = '';
    if (!byId('name').value.trim()) problem = 'Give the team a name.';
    else if (!byId('carries').value || !byId('carries').checkValidity()) problem = 'The number of people must be 1 to 500.';
    else if (!picker.place()) problem = 'Show where the team is: click the map, search a place, or use your location.';
    showFormError(problem);
    if (problem) return;

    byId('add-button').disabled = true;
    try {
        await sendJson('/api/teams', { name: byId('name').value, carries: Number(byId('carries').value), ...picker.place() });
        event.target.reset();
        picker.clear();
        await refresh();
    } catch (error) {
        showFormError(error.message);
    }
    byId('add-button').disabled = false;
});

function showFormError(text) {
    byId('form-error').textContent = text;
    byId('form-error').hidden = !text;
    if (text) byId('form-error').scrollIntoView({ block: 'nearest' });
}

start();
