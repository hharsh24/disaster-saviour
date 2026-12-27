// Add photo page: choose a photo, mark the place, see what the AI found.

const form = byId('photo-form');
const photoInput = byId('photo');
const latInput = byId('lat');
const longInput = byId('long');
const map = startMap('location-map');

/* ---------- Photo preview ---------- */

photoInput.addEventListener('change', () => {
    const file = photoInput.files[0];
    byId('preview').hidden = !file;
    if (file) byId('preview').src = URL.createObjectURL(file);
});

/* ---------- Place ---------- */

const picker = placePicker(map, { needExact: true });
if (map) {
    if (lastPlace()) map.setView(lastPlace(), 13);
    map.on('click', (event) => {
        const place = event.latlng.wrap();
        picker.choose(place.lat, place.lng);
    });
}

/* ---------- Send to the server ---------- */

function whatIsMissing() {
    if (!photoInput.files[0]) return 'Choose a photo first.';
    if (!latInput.validity.valid) return 'Latitude must be between -90 and 90.';
    if (!longInput.validity.valid) return 'Longitude must be between -180 and 180.';
    if (!latInput.value !== !longInput.value) return 'Fill in both latitude and longitude, or leave both empty.';
    return '';      // no position is fine if the photo has GPS; the server checks that
}

function showError(text) {
    byId('form-error').textContent = text;
    byId('form-error').hidden = !text;
    if (text) byId('form-error').scrollIntoView({ block: 'center' });
}

form.addEventListener('submit', async (event) => {
    event.preventDefault();
    showError(whatIsMissing());
    if (whatIsMissing()) {
        if (!picker.place() && (latInput.value || longInput.value)) byId('type-place').open = true;
        return;
    }

    const button = byId('check-button');
    button.disabled = true;
    button.textContent = 'Checking photo...';

    const data = new FormData();
    data.append('file', photoInput.files[0]);
    if (latInput.value) {
        data.append('lat', latInput.value);
        data.append('long', longInput.value);
    }
    try {
        const answer = await callServer('/api/detect', { method: 'POST', body: data });
        await showResult(answer);
    } catch (error) {
        showError(error.message);
    }
    button.disabled = false;
    button.textContent = 'Check photo';
});

/* ---------- Result ---------- */

const RESULT_TITLES = {
    added: (zone) => `Zone ${zone.number} added, ${zone.level} priority`,
    updated: (zone) => `Zone ${zone.number} updated, ${zone.level} priority`,
    reopened: (zone) => `Zone ${zone.number} is back on the list, ${zone.level} priority`,
    still_closed: (zone) => `Zone ${zone.number} stays closed`
};

async function showResult({ what_happened, place_from, zone, report }) {
    byId('result-number').textContent = zone.number;
    byId('result-number').className = `zone-number ${what_happened === 'still_closed' ? '' : zone.level}`;
    byId('result-title').textContent = RESULT_TITLES[what_happened](zone);
    byId('result-found').textContent = foundText(report.found);

    const notes = [];
    if (what_happened === 'reopened') notes.push('This place was closed before, but the new photo shows something.');
    if (what_happened === 'updated' && zone.people > report.people) {
        notes.push(`An earlier photo of this place shows more people, so the zone still says: ${peopleText(zone.people)}.`);
    }
    if (place_from === 'photo') notes.push(`The position came from the photo itself: ${zone.lat.toFixed(4)}, ${zone.long.toFixed(4)}.`);
    byId('result-note').textContent = notes.join(' ');
    byId('result-note').hidden = notes.length === 0;

    form.hidden = true;
    byId('result').hidden = false;
    window.scrollTo(0, 0);
    byId('result').focus({ preventScroll: true });
    await drawPhoto(byId('result-photo'), report.photo, report.found).catch(() => {
        byId('result-note').textContent = 'The photo was checked and saved, but it could not be shown here.';
        byId('result-note').hidden = false;
    });
}

byId('another-button').addEventListener('click', () => {
    form.reset();
    form.hidden = false;
    byId('result').hidden = true;
    byId('preview').hidden = true;
    picker.clear();
    photoInput.focus();
});

// Tell people early if the AI is not working.
callServer('/health').then(({ ai }) => { byId('ai-problem').hidden = ai !== 'failed'; }).catch(() => {});
