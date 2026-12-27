import { expect, test } from '@playwright/test';

/**
 * Full UI flow E2E test covering:
 * - Home console landing
 * - Manager login & dashboard pagination
 * - Rubrics YAML editor & validation
 * - Question bank view
 * - Candidate unique session entry & mic-check UI
 *
 * Requires running frontend + backend (seeded manager account).
 */
test('manager login, dashboard, rubrics, questions, and candidate entry flow', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByText('Multimodal AI Interview Intelligence')).toBeVisible();

  await page.getByRole('link', { name: /Manager Sign In/i }).click();
  await page.fill('#email', process.env.E2E_MANAGER_EMAIL || 'manager@hireiq.local');
  await page.fill('#password', process.env.E2E_MANAGER_PASSWORD || 'ChangeMeNow!123');
  await page.getByRole('button', { name: /Sign In/i }).click();

  await expect(page.getByRole('heading', { name: 'Candidate Evaluations' })).toBeVisible();

  // Navigate to YAML Rubric Builder
  await page.getByRole('link', { name: 'Rubrics' }).click();
  await expect(page.getByRole('heading', { name: 'YAML Rubric Builder' })).toBeVisible();
  await page.getByRole('button', { name: 'Validate YAML' }).click();
  await expect(page.getByText(/YAML rubric schema valid/i)).toBeVisible();

  // Navigate to Question Bank
  await page.getByRole('link', { name: 'Question Bank' }).click();
  await expect(page.getByRole('heading', { name: 'Question Bank' })).toBeVisible();

  // Invite a candidate from Dashboard and open their unique interview link
  await page.getByRole('link', { name: 'Candidates' }).click();
  await page.getByRole('button', { name: /\+ Invite Candidate/i }).click();
  await page.fill('input[required]', 'Playwright Test Candidate');
  await page.fill('input[type="email"]', 'pw.candidate@example.com');
  await page.getByRole('button', { name: 'Generate One-Time Link' }).click();

  const linkText = await page.locator('code').first().textContent();
  expect(linkText).toContain('/interview/');
  const token = linkText!.split('/interview/')[1].trim();

  await page.goto(`/interview/${token}`);
  await expect(page.getByText(/PREFLIGHT:\/\/MIC_CHECK/i)).toBeVisible();
  await page.getByRole('button', { name: /Enable & Test Microphone/i }).click();
  await page.getByRole('button', { name: /Begin Interview/i }).click();
  await expect(page.getByText(/QUESTION 1/i)).toBeVisible();
  await expect(page.getByText(/PIPELINE:\/\/LIVE_STATUS/i)).toBeVisible();
});
