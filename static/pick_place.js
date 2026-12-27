// Choose a place without typing numbers: search a name, use my location, or click the map.
// Used by the pages Add photo, Teams and My job.

// needExact: true for photos. A town name is only near the right spot, so the person must
// click the exact place. Without this, two photos from one town would become one zone.
// onChoose: saves the new place at once and returns true if that worked. Without it, the page reads place() later.
function placePicker(map, { needExact, onChoose }) {
    const lat = byId('lat');
    const long = byId('long');
    const search = byId('place-search');
    const results = byId('place-results');
    let pin = null;

    function drawPin() {
        if (pin) pin.remove();
        pin = null;
        if (map && place()) {
            pin = L.circleMarker([lat.value, long.value], { radius: 9, weight: 3, color: '#fff', fillColor: '#0a5ea8', fillOpacity: 1 }).addTo(map);
        }
    }

    // {lat, long}, or null if no good place is chosen.
    function place() {
        const isGood = lat.value && long.value && lat.validity.valid && long.validity.valid;
        return isGood ? { lat: Number(lat.value), long: Number(long.value) } : null;
    }

    async function choose(newLat, newLong) {
        rememberPlace(newLat, newLong);
        if (onChoose) {
            const saved = await onChoose({ lat: newLat, long: newLong });
            return say(saved ? 'Place saved. Click the map if it is not right.' : 'The place was not saved. Try again.');
        }
        lat.value = newLat.toFixed(6);
        long.value = newLong.toFixed(6);
        drawPin();
        say('Place chosen. Click the map to change it.');
    }

    // A place that may be some way off, such as the middle of a town.
    function chooseRoughly(newLat, newLong, zoom, name) {
        if (map) map.setView([newLat, newLong], zoom);
        if (needExact && map) {
            clear();
            say(`The map shows ${name}. Now click the exact spot.`);
            byId(map.getContainer().id).scrollIntoView({ block: 'center' });
        } else {
            choose(newLat, newLong);
        }
    }

    function clear() {
        lat.value = long.value = '';
        drawPin();
        say('');
    }

    function say(text) {
        byId('place-status').textContent = text;
    }

    /* ---------- Search ---------- */

    async function findPlaces() {
        const words = search.value.trim();
        results.hidden = true;
        if (!words) return say('Type a place name first.');
        byId('search-button').disabled = true;
        say('Searching...');
        try {
            // A free service from OpenStreetMap. It allows one search a second, and no search while typing.
            const answer = await fetch('https://nominatim.openstreetmap.org/search?' + new URLSearchParams(
                { q: words, format: 'jsonv2', limit: 6, 'accept-language': 'en' }), { signal: AbortSignal.timeout(10000) });
            if (!answer.ok) throw new Error();
            showResults(await answer.json());
        } catch {
            say('Search needs internet and did not work. Click the map instead.');
        }
        byId('search-button').disabled = false;
    }

    // Always let the person choose: many towns in India have the same name.
    function showResults(places) {
        say(places.length ? 'Choose the right one:' : 'Nothing found. Check the spelling, or add the district name.');
        results.replaceChildren(...places.map(found => {
            const button = make('button', 'place-result', `${found.display_name} (${(found.addresstype || 'place').replace('_', ' ')})`);
            button.type = 'button';
            button.addEventListener('click', () => {
                results.hidden = true;
                search.value = found.display_name.split(',')[0];
                chooseRoughly(Number(found.lat), Number(found.lon), 14, search.value);
            });
            const item = make('li');
            item.append(button);
            return item;
        }));
        results.hidden = places.length === 0;
    }

    byId('search-button').addEventListener('click', findPlaces);
    search.addEventListener('keydown', (event) => {
        if (event.key !== 'Enter') return;
        event.preventDefault();         // Enter must search, not send the whole form
        if (!byId('search-button').disabled) findPlaces();
    });

    /* ---------- My location ---------- */

    byId('my-location').addEventListener('click', () => {
        // Browsers share the location only with https sites and with the computer that runs the app.
        if (!navigator.geolocation || !window.isSecureContext) return say('This browser does not share your location here. Click the map instead.');
        byId('my-location').disabled = true;
        say('Finding you...');
        navigator.geolocation.getCurrentPosition(({ coords }) => {
            byId('my-location').disabled = false;
            if (coords.accuracy <= 50) {
                if (map) map.setView([coords.latitude, coords.longitude], 17);
                choose(coords.latitude, coords.longitude);
            } else {
                chooseRoughly(coords.latitude, coords.longitude, 14, 'roughly where you are');
            }
        }, () => {
            byId('my-location').disabled = false;
            say('Your location is not available. Search or click the map instead.');
        }, { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 });
    });

    /* ---------- Numbers ---------- */

    [lat, long].forEach(box => box.addEventListener('change', () => {
        if (onChoose && place()) choose(place().lat, place().long);
        else drawPin();
    }));

    return { choose, clear, place };
}

/* ---------- Open the map where the person worked last time ---------- */

function rememberPlace(lat, long) {
    try { localStorage.setItem('last-place', JSON.stringify([lat, long])); } catch { /* not important */ }
}

function lastPlace() {
    try { return JSON.parse(localStorage.getItem('last-place')); } catch { return null; }
}
