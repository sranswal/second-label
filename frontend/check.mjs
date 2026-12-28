import { chromium } from 'playwright-core';
import assert from 'node:assert/strict';
const browser = await chromium.launch({
  channel: process.env.CHROME_CHANNEL || 'chrome',
  headless: true,
});
try {
  const page = await browser.newPage({
    viewport: { width: 1440, height: 940 },
    ...(process.env.SECOND_LABEL_TEST_PASSWORD
      ? {
          httpCredentials: {
            username: 'browser',
            password: process.env.SECOND_LABEL_TEST_PASSWORD,
            origin: 'http://127.0.0.1:8793',
          },
        }
      : {}),
  });
  page.setDefaultTimeout(12000);
  const errors = [];
  page.on('response', (response) => {
    if (response.status() === 429) errors.push('Rate limited during browser checks');
  });
  page.on('pageerror', (e) => errors.push(e.message));
  const origin = process.env.SECOND_LABEL_URL || 'http://127.0.0.1:8787';
  const open = async (path) => {
    await page.goto(origin + '/#' + path);
  };
  const see = async (s) => page.getByText(s, { exact: true }).first().waitFor();
  const shot = async (name) => page.screenshot({ path: '../data/' + name + '.png' });
  await open('overview');
  await page.locator('.stats strong').first().waitFor();
  await page.evaluate(() => document.fonts.ready);
  await shot('landing');
  await page.getByText('Open research studio').click();
  await see('66');
  await see('Withheld');
  await shot('study-steps');
  const search = async (field, query) => {
    await page.getByRole('button', { name: field }).click();
    const input = page.getByRole('combobox', { name: 'Search ' + field });
    await input.fill(query);
    return input;
  };
  const diagnosis = await search('Diagnosis · any date', 'chronic kidney');
  await page.getByRole('listbox').getByRole('option').first().waitFor();
  await shot('search');
  await diagnosis.fill('not a diagnosis');
  await page.getByText('No matches. Try another search.').waitFor();
  await diagnosis.fill('44054006');
  await diagnosis.press('Enter');
  const lab = await search('Lab measurement', 'hba1c');
  assert.equal(await page.getByRole('listbox').getByRole('option').count(), 1);
  await lab.fill('4548-4');
  await lab.press('Enter');
  await see('66');
  await page.getByText(/These patients.*metformin.*HbA1c/).waitFor();
  await page.getByRole('button', { name: 'Comparison' }).click();
  const comparison = page.getByRole('listbox');
  await comparison.waitFor();
  assert.equal(await page.getByRole('combobox').count(), 0);
  await comparison.press('ArrowDown');
  await comparison.press('Enter');
  await see('At least');
  await page.getByRole('button', { name: 'Run query' }).click();
  await see('Count withheld');
  await shot('studio');
  await page.getByLabel('Threshold').fill('1000');
  await page.getByRole('button', { name: 'Run query' }).click();
  await see('Count withheld');
  await open('medications');
  await page.getByText(/455 patients \(21.3%\)/).waitFor();
  await page.getByRole('button', { name: 'Also in the same product' }).click();
  assert.equal(await page.getByRole('combobox').count(), 0);
  await page.getByRole('option', { name: 'Oxycodone' }).click();
  await see('386 matching patients');
  await shot('meds');
  await page.getByText('Refine in research studio').click();
  await see('386');
  const partner = await search('Second ingredient in the same formulation', 'hydro');
  await partner.press('Escape');
  await see('386');
  const ingredient = await search('Active ingredient', 'metfor');
  await ingredient.press('Enter');
  await see('No restriction');
  await open('quality');
  await page.getByText('Run privacy check').click();
  await see('Passed · No count released');
  await open('privacy');
  await page.getByText('Run all checks').click();
  await page.getByText(/checks passed/).waitFor({ timeout: 60000 });
  assert.equal(await page.locator('.fail').count(), 0);
  assert((await page.locator('.ok').count()) >= 10);
  await page.getByText('Wrong unit', { exact: false }).last().click();
  await shot('privacy-lab');
  await open('insights');
  await see('723 of 826');
  await shot('insights');
  await page.getByText('Inspect the timeline').click();
  await see('130.7');
  await see('102.4');
  await page.getByText(/127 of 171/).waitFor();
  await shot('timeline');
  await page.getByRole('button', { name: 'Days on each side' }).click();
  await page.getByRole('option', { name: '180 days' }).click();
  await page.getByText(/37 patients had/).waitFor();
  await open('timeline/metformin/4548-4/%25/365');
  await see('Comparison withheld');
  await open('ask');
  const question = page.getByLabel('Research question');
  await question.fill(
    'How many adults with diabetes had HbA1c above 5.7% after starting metformin?',
  );
  await page.getByText('Review filters').click();
  const run = page.getByRole('button', { name: 'Run study' });
  await run.click();
  await see('66');
  await shot('ask');
  await question.fill('How many metformin users had HbA1c between 5 and 7?');
  await question.press('Enter');
  await run.click();
  await see('114');
  await question.fill('How many patients had a first-ever HbA1c between 5.7% and 6.4%?');
  await question.press('Enter');
  await run.click();
  await see('1,311');
  await question.fill(
    'How many patients with (diabetes or hypertension) and (metformin or lisinopril)?',
  );
  await question.press('Enter');
  await run.click();
  await see('888');
  await page.getByLabel('Filter logic').fill('1 AND NOT (3 OR 4)');
  assert(await run.isDisabled());
  await page.getByLabel('Filter logic').fill('1 AND (2 OR (3 AND NOT 4))');
  await run.click();
  await see('320');
  await question.fill('HbA1c between 7% and 5%');
  await question.press('Enter');
  await page
    .getByRole('alert')
    .filter({ hasText: /lower measurement/ })
    .waitFor();
  assert.equal(await run.count(), 0);
  await question.fill('How many patients started simvastatin after an LDL test?');
  await question.press('Enter');
  await page
    .locator('.review')
    .getByText(/before the first prescription/)
    .waitFor();
  await run.click();
  await see('305');
  for (const example of [/aged 35/, /within 90/]) {
    await question.fill('');
    await page.getByRole('button', { name: example }).click();
    await run.click();
    await page.locator('.ask .output').waitFor();
  }
  await question.fill('');
  await page.getByRole('button', { name: /both diabetes/ }).click();
  await run.click();
  await see('230');
  await page.getByRole('button', { name: 'Combine included filters' }).click();
  await page.getByRole('option', { name: /At least one/ }).click();
  await run.click();
  await see('1,278');
  await open('builder');
  await page.locator('.add-rules').getByText('Diagnosis').click();
  await (await search('Diagnosis on any date', '44054006')).press('Enter');
  await run.click();
  await see('382');
  await page.setViewportSize({ width: 390, height: 844 });
  await open('ask');
  await page.getByRole('button', { name: /above 5.7/ }).click();
  await run.click();
  await see('66');
  assert(
    await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
    'mobile Ask editor overflow',
  );
  await open('studio');
  const phoneSearch = await search('Diagnosis · any date', 'asthma');
  await phoneSearch.press('ArrowDown');
  await shot('search-phone');
  await phoneSearch.press('Enter');
  assert.match(await page.getByLabel('Diagnosis · any date').innerText(), /asthma/i);
  for (const route of [
    'ask',
    'builder',
    'privacy',
    'overview',
    'studio',
    'medications',
    'quality',
    'guide',
    'insights',
    'timeline',
  ]) {
    await open(route);
    if (route === 'timeline') await see('130.7');
    if (route === 'insights') await see('723 of 826');
    await page.waitForTimeout(300);
    assert(
      await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
      route + ' overflow',
    );
    if (route === 'overview') await shot('phone');
  }
  assert.deepEqual(errors, []);
  console.log('UI checks passed');
} finally {
  await browser.close();
}
