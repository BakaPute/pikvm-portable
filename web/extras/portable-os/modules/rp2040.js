import {el, button, card, hint, field} from '../core/ui.js';

const controls = [
    ['Mode de ventilation', ['Automatique', 'Manuel', 'Silencieux', 'Pleine vitesse']],
    ['PWM manuel (%)', 0, 100],
    ['Luminosité OLED', 1, 255],
    ['Profil OLED', ['Compact', 'Lisible']],
    ['Début de la courbe (°C)', 30, 75],
    ['Pleine vitesse (°C)', 35, 80],
    ['PWM minimal (%)', 30, 100],
    ['Hystérésis (°C)', 1, 10],
    ['Alerte batterie (%)', 5, 50],
    ['Batterie critique (%)', 2, 49],
];

export function mountRp2040(outlet, {api, can, action}, historical) {
    const host = el('div');
    let active = true;
    const controller = new AbortController();
    const call = (method, body) => api.request('/extras/portable-os/api/settings/rp2040', {
        method, body, signal: controller.signal, timeout: 2500,
    }).then(response => response.result);
    const nap = () => new Promise(resolve => setTimeout(resolve, 600));
    async function refresh() {
        const status = await call('GET');
        if (!active) return;
        if (status.profile === 'historical') {
            host.replaceChildren();
            return;
        }
        historical.hidden = true;
        const body = [hint(status.connected
            ? `Connecté · firmware ${status.firmware} · UART v${status.protocol}${status.bench ? ' · banc' : ''}`
            : 'Liaison RP2040 indisponible.')];
        if (status.hardware_fresh) {
            body.push(hint(status.flags & 1
                ? `Batterie ${(status.centipercent / 100).toFixed(1)} % · ${status.millivolts} mV`
                : 'Jauge batterie indisponible.'));
            body.push(hint(`Ventilateur ${status.pwm} % · OLED ${status.flags & 2 ? 'actif' : 'indisponible'} · ${status.turns} crans · ${status.presses} appuis`));
            body.push(hint(`Erreurs UART · Pi ${status.pi_errors} · RP2040 ${status.mcu_errors} · Ouvertures du port ${status.reopens}`));
            if (!can || can('system.settings','oled.pages','oled.notifications')) {
                const inputs = controls.map(([label, low, high], index) => {
                    const input = Array.isArray(low)
                        ? el('select', {}, ...low.map((name, value) => el('option', {value}, name)))
                        : el('input', {type:'number', min:low, max:high, step:1, required:true});
                    input.value = status.settings[index];
                    body.push(field(label, input));
                    return input;
                });
                const feedback = el('p', {role:'status'});
                const apply = button('Appliquer au RP2040', () => action(async () => {
                    if (inputs.some(input => !input.reportValidity())) return;
                    apply.disabled = true;
                    try {
                        const {command} = await call('POST', {
                            session:status.session, previous:status.settings, values:inputs.map(input=>Number(input.value)),
                        });
                        feedback.textContent = 'Synchronisation avec le RP2040…';
                        for (let attempt = 0; active && attempt < 9; attempt++) {
                            await nap();
                            if (!active) return;
                            const update = await call('GET');
                            if (update.command === command && update.command_result > 0)
                                throw Error('Réglages refusés. Actualiser les valeurs du RP2040.');
                            if (update.command === command && update.command_result === 0 &&
                                !(update.flags & 64) && update.hardware_fresh &&
                                update.settings.every((value, index) => value === Number(inputs[index].value))) {
                                await refresh();
                                host.append(el('p', {role:'status'}, 'Réglages enregistrés sur le RP2040.'));
                                return;
                            }
                        }
                        if (active) feedback.textContent = 'Écriture reçue ou en attente. Actualiser pour vérifier les valeurs.';
                    } finally {
                        apply.disabled = false;
                    }
                }), 'primary');
                body.push(apply, feedback);
            }
        }
        body.push(button('Actualiser', () => action(refresh), 'quiet'));
        host.replaceChildren(card('Matériel révision C', ...body));
    }
    outlet.prepend(host);
    refresh().catch(error => {
        if (active) host.replaceChildren(card('Matériel révision C', hint(error.message)));
    });
    return () => {active = false; controller.abort();};
}
