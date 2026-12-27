// The two doors: a coordinator starts a rescue or comes back, a team joins with the pass key.

// Send a form when its button is pressed. If it does not work, say why above the first field.
function onSend(formId, send) {
    const form = byId(formId);
    if (!form) return;      // this page has the other door
    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        const problem = form.querySelector('.message-error');
        const button = form.querySelector('.button');
        problem.hidden = button.disabled = true;
        try {
            await send(Object.fromEntries(new FormData(form)));
        } catch (error) {
            problem.textContent = error.message;
            problem.hidden = false;
        }
        button.disabled = false;
    });
}

function show(formId) {
    document.querySelectorAll('form').forEach(form => { form.hidden = form.id !== formId; });
    byId(formId).querySelector('input').focus();
}

async function enter(address, values) {
    const { first_page } = await sendJson(address, values);
    window.location.href = first_page;
}

/* ---------- Coordinator ---------- */

onSend('start-form', (values) => enter('/api/start', values));
onSend('login-form', (values) => enter('/api/login', values));
document.querySelectorAll('[data-show]').forEach(button =>
    button.addEventListener('click', () => show(button.dataset.show)));

/* ---------- Team ---------- */

onSend('key-form', async (values) => {
    await sendJson('/api/check-pass-key', values);
    show('join-form');
});

onSend('join-form', (values) => join(values, false));

async function join(values, isOurTeam) {
    if (!values.name.trim()) throw new Error('Give your team a name.');
    if (!byId('carries').value || !byId('carries').checkValidity()) throw new Error('The number of people must be 1 to 500.');
    const team = { name: values.name, carries: Number(values.carries), pass_key: byId('pass-key').value, is_our_team: isOurTeam };
    try {
        await enter('/api/join', team);
    } catch (error) {
        if (error.status !== 409) throw error;
        // Perhaps it is a second phone of the same team, or this phone was signed out.
        byId('our-team-button').hidden = false;
        throw new Error(`${error.message} Is it yours? If not, choose another name.`);
    }
}

if (byId('join-form')) {
    byId('our-team-button').addEventListener('click', () => {
        const values = Object.fromEntries(new FormData(byId('join-form')));
        join(values, true).catch(error => {
            const problem = byId('join-form').querySelector('.message-error');
            problem.textContent = error.message;
            problem.hidden = false;
        });
    });
    byId('team-name').addEventListener('input', () => { byId('our-team-button').hidden = true; });
}
