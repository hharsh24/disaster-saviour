// Used by every page that shows zones or teams: names, map pins and the photo window.

// "Critical", "Saved" or "False alarm"
function zoneName(zone) {
    if (zone.status === 'pending') return LEVEL_NAMES[zone.level];
    return zone.status === 'rescued' ? 'Saved' : 'False alarm';
}

// "Score 80/100: people 40 + damage 40"
function scoreText(points) {
    const [people, damage, total] = [points.people, points.damage, points.total].map(Math.round);
    return `Score ${total}/100: people ${people} + damage ${damage}`;
}

/* ---------- Map ---------- */

// A new team has not said yet where it is.
const hasPlace = (team) => team.lat !== null;

function zoneMarker(zone) {
    const isWaiting = zone.status === 'pending';
    const icon = L.divIcon({ className: `zone-number ${isWaiting ? zone.level : ''}`, html: String(zone.number), iconSize: null, iconAnchor: [17, 17] });
    const name = `Zone ${zone.number}, ${zoneName(zone)}`;
    // Urgent zones are drawn on top of the others.
    return L.marker([zone.lat, zone.long], { icon, title: name, alt: name, zIndexOffset: isWaiting ? zone.points.total * 10 : -1000 });
}

function teamMarker(team) {
    const icon = L.divIcon({ className: '', html: make('span', 'team-mark', team.name), iconSize: [0, 0] });
    return L.marker([team.lat, team.long], { icon, title: `Team ${team.name}`, alt: `Team ${team.name}`, zIndexOffset: -500 });
}

/* ---------- Photos ---------- */

async function showPhotos(zone) {
    byId('photos-title').textContent = `Zone ${zone.number}`;
    byId('photos-list').replaceChildren(make('p', 'hint', 'Loading photos'));
    byId('photos').showModal();
    try {
        const { photos } = await callServer(`/api/zone/${zone.id}/photos`);
        byId('photos-list').replaceChildren(...(photos.length ? photos.map(photoBox) : [make('p', 'hint', 'There is no photo of this zone.')]));
    } catch (error) {
        byId('photos-list').replaceChildren(make('p', 'message-error', error.message));
    }
}

function photoBox(report) {
    const box = make('div', 'zone-photo');
    const canvas = make('canvas', 'photo');
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('aria-label', `Photo with boxes around what the AI found. ${foundText(report.found)}`);
    const added = report.added_by ? `, added by ${report.added_by}` : '';
    box.append(make('p', '', foundText(report.found)), make('p', 'zone-place', `${timeText(new Date(report.time))}${added}`), canvas);
    drawPhoto(canvas, report.photo, report.found).catch(() => {
        canvas.replaceWith(make('p', 'message-error', 'This photo could not be opened.'));
    });
    return box;
}

byId('photos-close')?.addEventListener('click', () => byId('photos').close());     // the Teams page has no photos
