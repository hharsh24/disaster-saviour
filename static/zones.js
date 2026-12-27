// Zones page: every place, most urgent first. Here the coordinator closes a place or puts it back.

let selectedId = null;      // the zone the user clicked

function draw() {
    const { waiting, closed } = news;       // the server sorts these
    byId('summary-text').textContent = waiting.length ? `${countOf(waiting.length, 'zone')} waiting` : 'No zone is waiting';
    fill('zone-list', waiting.map(zoneRow));
    fill('closed-list', closed.map(zoneRow));
    byId('empty').hidden = waiting.length > 0;
    byId('closed').hidden = closed.length === 0;
    byId('closed-title').textContent = `Closed (${closed.length})`;
    if (map) drawOnMap([...[...closed, ...waiting].map(zone => zoneMarker(zone).on('click', () => select(zone, false))), ...teamPins()]);
}

function zoneRow(zone) {
    const isWaiting = zone.status === 'pending';
    const title = button(`title-${zone.id}`, `Zone ${zone.number}, ${zoneName(zone)}`, () => select(zone, true), 'zone-title');
    title.setAttribute('aria-label', `Zone ${zone.number}, ${zoneName(zone)}. Show on map`);

    const helpers = teamsAt(zone).map(team => team.name);
    const seen = zone.first_seen ? `, first seen ${timeText(new Date(zone.first_seen))}` : '';
    const lines = [
        isWaiting ? zoneText(zone) : '',
        isWaiting ? scoreText(zone.points) : '',
        zone.saved ? `${zone.saved === 1 ? '1 person' : `${zone.saved} people`} saved` : '',
        helpers.length ? make('p', 'zone-team', `${helpers.join(' and ')} ${helpers.length === 1 ? 'is' : 'are'} on this job`) : '',
        photoWarning(zone),
        correctedText(zone),
        make('p', 'zone-place', `${zone.lat.toFixed(4)}, ${zone.long.toFixed(4)}${seen}`),
        photoButton(zone, `photos-${zone.id}`)
    ];

    const change = (status) => (element) => act(element, 'PATCH', `/api/zone/${zone.id}`, { status });
    const saved = askingButtons(`rescued-${zone.id}`, 'Everyone is saved', 'Yes, everyone is saved', change('rescued'));
    const falseAlarm = falseAlarmButtons(zone, `false-${zone.id}`);
    let buttons = [...saved, ...falseAlarm];
    if (saved.length > 1) buttons = saved;                      // while we ask, show only that question
    if (falseAlarm.length > 1) buttons = falseAlarm;
    if (!isWaiting) buttons = [button(`undo-${zone.id}`, 'Put back on the list', change('pending'))];

    const item = row(zoneMark(zone), title, lines, buttons);
    item.id = `zone-${zone.id}`;
    item.classList.toggle('selected', zone.id === selectedId);
    return item;
}

// People can be saved, move away, or be missed by the AI. A person must decide which.
function photoWarning(zone) {
    if (zone.status !== 'pending' || zone.corrected_by || zone.newest_photo_people === null || zone.newest_photo_people >= zone.people) return '';
    const newest = zone.newest_photo_people === 0 ? 'nobody' : `only ${zone.newest_photo_people}`;
    return make('p', 'zone-warning', `The newest photo shows ${newest}. Check before you decide.`);
}

function select(zone, moveMap) {
    selectedId = zone.id;
    document.querySelectorAll('.zone.selected').forEach(item => item.classList.remove('selected'));
    if (zone.status !== 'pending') byId('closed').open = true;
    const item = byId(`zone-${zone.id}`);
    item.classList.add('selected');
    if (moveMap && map) {
        map.setView([zone.lat, zone.long], Math.max(map.getZoom(), 13));
        byId('map').scrollIntoView({ block: 'nearest' });
    } else {
        item.scrollIntoView({ block: 'nearest' });
    }
}

start();
