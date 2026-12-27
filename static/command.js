// Command page: what the app suggests, so that nobody has to work it out under pressure.
// It says who could go where and why. The coordinator decides: yes, another team, or false alarm.

let choosing = null;        // { id, teams } while the coordinator chooses another team

function draw() {
    const { steps, still_waiting, teams, waiting, closed } = news;
    const critical = waiting.filter(zone => zone.level === 'critical').length;
    byId('summary-text').textContent = critical ? `${countOf(critical, 'critical zone')} to save`
        : waiting.length ? `${countOf(waiting.length, 'zone')} waiting` : 'No zone is waiting';

    fill('counts', [
        ...Object.keys(LEVEL_NAMES).map(level => countItem(waiting.filter(zone => zone.level === level).length, LEVEL_NAMES[level], level)),
        countItem([...waiting, ...closed].reduce((sum, zone) => sum + zone.saved, 0), 'People saved'),
        countItem(closed.filter(zone => zone.status === 'rescued').length, 'Zones saved')
    ]);

    byId('pass-key').textContent = news.pass_key;
    byId('share-key').hidden = teams.length > 0;
    byId('decision').replaceChildren(...decision());
    fill('steps', steps.map(stepRow));
    fill('waiting', teams.length ? still_waiting.map(waitingRow) : []);
    fill('busy', teams.filter(team => team.zone_id !== null).map(busyRow));
    fill('log', news.log.map(logRow));

    const line = (team, zone, dashed) => L.polyline([[team.lat, team.long], [zone.lat, zone.long]],
        { color: '#1b2733', weight: 3, opacity: 0.8, dashArray: dashed ? '4 8' : null, interactive: false });
    if (map) drawOnMap([
        ...steps.map(step => line(teamById(step.team_id), zoneById(step.zone_id), true)),       // dashed: not sent yet
        ...teams.filter(team => team.zone_id).map(team => line(team, zoneById(team.zone_id), false)),
        ...waiting.map(zoneMarker),
        ...teamPins()
    ]);
}

function countItem(number, name, level) {
    const item = make('li', level ? `count ${level}` : 'count');
    item.append(make('strong', '', number), make('span', '', name));
    return item;
}

/* ---------- The suggestion ---------- */

// The part above the list of steps: one button for everything, or the reason why there is nothing to do.
function decision() {
    const sendNow = news.steps.filter(step => step.from_zone_id === null);
    const lost = news.teams.filter(team => team.zone_id === null && !hasPlace(team)).map(team => team.name);
    const parts = [];
    if (sendNow.length > 1) {
        parts.push(button('send-all', `Yes, send all ${sendNow.length} teams`, (element) => sendSteps(element, sendNow), 'button button-big'));
    }
    parts.push(news.steps.length ? make('p', 'hint', 'You decide. Look at the photos first. Distances are in a straight line.') : make('p', '', nothingToDo()));
    if (lost.length) parts.push(make('p', 'zone-warning', `We do not know where ${lost.join(' and ')} ${lost.length === 1 ? 'is' : 'are'}. Ask them to mark their place, or do it on the Teams page.`));
    return parts;
}

function nothingToDo() {
    const { teams, waiting, still_waiting } = news;
    if (!teams.length) return 'First let your teams in. Then the app suggests who could go where.';
    if (!waiting.length) return 'Nobody is waiting. Add a drone photo to check a new place.';
    if (!still_waiting.length) return 'Every zone that needs a team has one.';
    return `No team is free. Zone ${zoneById(still_waiting[0].zone_id).number} needs the next one most.`;
}

async function sendSteps(element, steps) {
    const orders = steps.map(({ team_id, zone_id, from_zone_id }) => ({ team_id, zone_id, from_zone_id }));
    choosing = null;
    return act(element, 'POST', '/api/send', { orders });
}

// The coordinator may know something that the app does not, such as a broken bridge.
// id: the row on the page, because one zone can be in two rows.
function decideButtons(zone, id, yes) {
    if (choosing?.id === id) return choiceButtons(zone);
    const falseAlarm = falseAlarmButtons(zone, `false-${id}`);
    if (falseAlarm.length > 1) return falseAlarm;       // while we ask, show only that question
    return [...yes, button(`choose-${id}`, yes.length ? 'Choose another team' : 'Choose a team', (element) => openChoices(element, zone, id)), ...falseAlarm];
}

async function openChoices(element, zone, id) {
    element.disabled = true;
    try {
        choosing = { id, teams: (await callServer(`/api/zone/${zone.id}/teams`)).teams };
        showProblem(choosing.teams.length ? '' : 'No other team is ready.');
        if (!choosing.teams.length) choosing = null;
    } catch (error) {
        showProblem(error.message);
    }
    redraw();
}

function choiceButtons(zone) {
    const choices = choosing.teams.filter(choice => teamById(choice.team_id)).map(choice => {
        const team = teamById(choice.team_id);
        const from = choice.from_zone_id ? `, away from zone ${zoneById(choice.from_zone_id).number}` : '';
        return button(`choice-${team.id}`, `Send ${team.name}${from} (${wayText(choice.way)}, takes ${team.carries})`,
            (element) => sendSteps(element, [{ ...choice, zone_id: zone.id }]), 'button-plain choice');
    });
    return [make('p', 'zone-team', `Who goes to zone ${zone.number}?`), ...choices,
        button('no-choice', 'Cancel', () => { choosing = null; redraw(); }, 'link-button')];
}

function stepRow(step) {
    const team = teamById(step.team_id);
    const zone = zoneById(step.zone_id);
    const isMove = step.from_zone_id !== null;

    const lines = [`${LEVEL_NAMES[zone.level]}: ${zoneText(zone)}`];
    if (step.people < zone.people) lines.push(`${zone.people - step.people} of them have a team, ${step.people} more need one`);
    lines.push(scoreText(step.points));
    if (isMove) {
        const from = zoneById(step.from_zone_id);
        lines.push(`No team is free. Zone ${from.number} is only ${LEVEL_NAMES[from.level]} (score ${Math.round(from.points.total)}), so its team can move.`);
    }
    let reason = '';
    if (!isMove) reason = step.is_nearest ? ' It is the nearest free team.' : ' Another team is nearer, but this one can take everyone.';
    const takes = step.people > team.carries ? ` It can take ${team.carries} in one trip.` : '';
    lines.push(`${team.name} has to go ${wayText(step.way)}.${reason}${takes}`);
    lines.push(correctedText(zone), contactText(team), photoButton(zone, `photo-step-${team.id}`));

    // Only one button on the page should shout. With many steps, that is "Yes, send all".
    const verb = isMove ? 'Move' : 'Send';
    const yes = button(`send-${team.id}`, `Yes, ${verb.toLowerCase()} ${team.name}`, (element) => sendSteps(element, [step]),
        news.steps.length === 1 ? 'button' : 'button-plain');
    return row(zoneMark(zone), `${verb} ${team.name} to zone ${zone.number}?`, lines, decideButtons(zone, `step-${team.id}`, [yes]));
}

function waitingRow(item) {
    const zone = zoneById(item.zone_id);
    const seen = item.people < zone.people ? `${item.people} still without a team` : peopleText(zone.people);
    return row(zoneMark(zone), `Zone ${zone.number}, ${LEVEL_NAMES[zone.level]}`,
        [`${seen}, ${DAMAGE_NAMES[zone.damage]}`, scoreText(item.points), correctedText(zone), photoButton(zone, `photo-waiting-${zone.id}`)],
        decideButtons(zone, `waiting-${zone.id}`, []));
}

/* ---------- Teams at work ---------- */

function busyRow(team) {
    const zone = zoneById(team.zone_id);
    const isClosed = zone.status !== 'pending';
    const buttons = isClosed ? [] : askingButtons(`saved-${team.id}`, 'Everyone is saved', `Yes, zone ${zone.number} is saved`,
        (element) => act(element, 'PATCH', `/api/zone/${zone.id}`, { status: 'rescued' }));
    return row(zoneMark(zone), `${team.name} was sent to zone ${zone.number}`, [
        isClosed ? 'This zone is finished. The team still has to say how many people it saved.' : zoneText(zone),
        contactText(team),
        make('p', 'zone-place', `${timeText(new Date(team.sent_at))}, by ${team.sent_by}`)
    ], [...buttons, button(`back-${team.id}`, 'Call back', (element) => act(element, 'POST', `/api/team/${team.id}/call-back`))]);
}

function logRow(event) {
    const item = make('li');
    item.append(make('span', 'zone-place', timeText(new Date(event.time))), make('span', '', event.text));
    return item;
}

start();
