import { chromium, expect } from '@playwright/test';
import { test, before, after } from 'node:test';
import { randomUUID } from 'node:crypto';
import { readFileSync } from 'node:fs';

const catalog = JSON.parse(readFileSync(new URL('../../backend/recallquest/catalog.json', import.meta.url), 'utf-8'));
const terms = new Map(catalog.flatMap(topic => topic.items.map(item => [item.concept, item.definition])));

let browser;
before(async () => {
  browser = await chromium.launch({ channel: process.env.RECALLQUEST_BROWSER_CHANNEL });
});
after(async () => { await browser?.close(); });

async function scenario(callback) {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
    baseURL: process.env.RECALLQUEST_BASE_URL || 'http://127.0.0.1:5173',
  });
  try {
    const page = await context.newPage();
    page.setDefaultTimeout(8000);
    await callback(page);
  } finally {
    await context.close();
  }
}

test('registers, onboards, practices, studies the curve and deletes personal data', () => scenario(async page => {
  await page.goto('/');
  await page.getByRole('button', { name: 'New here? Create an account' }).click();
  await page.getByLabel('Name').fill('Avery');
  await page.getByLabel('Email').fill(`${randomUUID()}@example.test`);
  await page.getByLabel('Password').fill('testing-practice-password');
  await page.getByRole('button', { name: 'Create account', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Make RecallQuest yours' })).toBeVisible();
  await page.getByLabel('Daily budget (minutes)').fill('5');
  await page.getByLabel('Reduce motion').check();
  await page.getByRole('button', { name: 'Open study plan' }).click();
  await expect(page.getByRole('heading', { name: 'Welcome back, Avery.' })).toBeVisible();

  await page.getByRole('button', { name: 'Start next quest' }).click();
  await expect(page.getByRole('heading', { name: 'Match each term to its definition.' })).toBeVisible();
  for (const label of await page.locator('.match-row > label').allTextContents()) {
    await page.getByLabel(label, { exact: true }).selectOption(terms.get(label));
  }
  await page.getByRole('button', { name: 'Check answer' }).click();
  await expect(page.getByText('Correct!', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Try an unaided baseline check' }).click();
  await expect(page.getByText('Baseline Check · Level 3')).toBeVisible();
  await page.getByLabel('Your answer').fill('int');
  await page.getByRole('button', { name: 'Check answer' }).click();
  await page.getByRole('button', { name: 'Back to study plan' }).click();
  await page.getByRole('link', { name: 'Memory lab' }).click();
  await expect(page.getByText(/estimated recall/i).first()).toBeVisible();
  await page.getByRole('link', { name: 'Memory map' }).click();
  await page.getByLabel('Filter topics or concepts').fill('integer');
  await expect(page.getByRole('button', { name: /Integer/ })).toBeVisible();
  await page.getByRole('link', { name: 'Settings' }).click();
  await expect(page.getByLabel('Reduce motion')).toBeChecked();
  await page.getByLabel('Subject', { exact: true }).selectOption('dsa');
  await page.getByRole('button', { name: 'Save settings' }).click();
  await expect(page.locator('.topbar')).toContainText('Data Structures and Algorithms (DSA)');
  await page.getByRole('link', { name: 'Today' }).click();
  await expect(page.getByRole('heading', { name: 'Array', exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Memory map' }).click();
  await expect(page.getByRole('heading', { name: 'Trees and graphs' })).toBeVisible();
  await page.getByRole('link', { name: 'Progress' }).click();
  await expect(page.getByRole('columnheader', { name: 'Accuracy / exercise' })).toBeVisible();
  await expect(page.getByText('Personalized HLR confusion matrix · Exercise counts')).toBeVisible();
  await page.getByLabel('Model to inspect').selectOption('Logistic regression');
  await expect(page.getByText('Logistic regression confusion matrix · Exercise counts')).toBeVisible();
  await page.getByRole('link', { name: 'Settings' }).click();
  await expect(page.getByLabel('Subject', { exact: true })).toHaveValue('dsa');
  page.once('dialog', dialog => dialog.accept());
  await page.getByRole('button', { name: 'Delete account' }).click();
  await expect(page.getByRole('heading', { name: 'Welcome to RecallQuest' })).toBeVisible();
}));

test('compares synthetic profiles, opens the lab and checks narrow-screen navigation', () => scenario(async page => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Maya · Demo' }).click();
  await expect(page.getByRole('heading', { name: 'Welcome back, Maya.' })).toBeVisible();
  await expect(page.getByText(/Memory Match|Recall Rush|Fill the Gap|Sequence Master/).first()).toBeVisible();
  if (process.env.RECALLQUEST_SCREENSHOTS) {
    await page.screenshot({ path: '../docs/screenshots/dashboard.png' });
  }
  await page.getByRole('link', { name: 'Memory lab' }).click();
  await page.getByLabel('Concept', { exact: true }).selectOption('values-1');
  const maya = page.locator('.curve-stats strong');
  await expect(maya).toContainText('estimated recall');
  const mayaEstimate = await maya.innerText();
  if (process.env.RECALLQUEST_SCREENSHOTS) {
    await page.screenshot({ path: '../docs/screenshots/memory-lab.png' });
  }
  await page.getByRole('button', { name: 'Sign out' }).click();
  await page.getByRole('button', { name: 'Dev · Demo' }).click();
  await expect(page.getByRole('heading', { name: 'Welcome back, Dev.' })).toBeVisible();
  await page.getByRole('link', { name: 'Memory lab' }).click();
  await page.getByLabel('Concept', { exact: true }).selectOption('values-1');
  await expect(page.locator('.curve-stats strong')).not.toHaveText(mayaEstimate);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole('link', { name: 'Progress' }).click();
  await expect(page.getByRole('heading', { name: 'Prediction benchmark' })).toBeVisible();
  await expect(page.getByRole('row', { name: /Personalized HLR/ })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.getByRole('link', { name: 'Today' }).click();
  await expect(page.getByRole('heading', { name: 'Welcome back, Dev.' })).toBeVisible();
  if (process.env.RECALLQUEST_SCREENSHOTS) {
    await page.screenshot({ path: '../docs/screenshots/mobile.png' });
  }
}));
