const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const {closeBrowser} = require('../../tests/browser-cleanup.cjs');

async function main() {
    const url = new URL(process.env.PORTABLE_TEST_URL || 'http://127.0.0.1:8765/extras/portable-os/');
    assert.ok(['127.0.0.1', 'localhost'].includes(url.hostname));
    const options = {headless:true};
    if (process.env.PORTABLE_BROWSER_PATH) options.executablePath = process.env.PORTABLE_BROWSER_PATH;
    const browser = await chromium.launch(options);
    try {
        const page = await browser.newPage();
        const initial = [0, 65, 160, 0, 45, 70, 40, 3, 15, 5];
        const errors = [];
        page.on('pageerror', error => errors.push(error.message));
        let state = {profile:'historical', connected:false};
        let post;
        await page.route('**/extras/portable-os/api/settings/rp2040', route => {
            if (route.request().method() === 'POST') {
                post = route.request().postDataJSON();
                state = {...state, settings:post.values, command:'test', command_result:0};
                return route.fulfill({json:{ok:true,result:{command:'test'}}});
            }
            return route.fulfill({json:{ok:true,result:state}});
        });
        await page.goto(url.href + '#settings');
        const navigation = page.getByRole('navigation', {name:'Catégories des paramètres'});
        const hardware = page.getByRole('heading', {name:'Matériel révision C'});
        const historical = page.waitForResponse(response => response.url().endsWith('/api/settings/rp2040') && response.ok());
        await navigation.getByRole('button', {name:/bouton/i}).click();
        assert.equal((await (await historical).json()).result.profile, 'historical');
        await page.getByText('Protections matérielles conservées').waitFor();
        assert.equal(await hardware.count(), 0);

        state = {profile:'revision-c', connected:true, hardware_fresh:true, firmware:'0.1.0', protocol:1,
                 session:42, settings:initial, pwm:65, flags:3, millivolts:3950, centipercent:7130,
                 turns:8, presses:3, pi_errors:0, mcu_errors:0, reopens:1};
        await navigation.getByRole('button', {name:'Général', exact:true}).click();
        await navigation.getByRole('button', {name:/bouton/i}).click();
        await hardware.waitFor();
        await page.getByText('Batterie 71.3 % · 3950 mV').waitFor();
        assert.equal(await page.getByText('Protections matérielles conservées').isVisible(), false);
        await page.getByLabel('Luminosité OLED', {exact:true}).fill('200');
        await page.getByRole('button', {name:'Appliquer au RP2040'}).click();
        await page.getByText('Réglages enregistrés sur le RP2040.').waitFor();
        assert.deepEqual(post, {session:42, previous:initial, values:[0, 65, 200, 0, 45, 70, 40, 3, 15, 5]});
        assert.deepEqual(errors, []);
        console.log('Web: historique, télémétrie révision C et synchronisation des réglages OK');
    } finally {
        await closeBrowser(browser);
    }
}

main().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
