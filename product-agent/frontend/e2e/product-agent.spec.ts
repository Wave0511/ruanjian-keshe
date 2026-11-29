import { test, expect } from '@playwright/test';

test('real manual retrieval, source image, persisted history and responsive layouts', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.goto('/');
  await expect(page.getByRole('heading', { name: '产品问答', exact: true })).toBeVisible();
  await page.getByRole('button', { name: '运行设置', exact: true }).click();
  await page.getByLabel('回答方式').selectOption('extractive');
  await page.getByRole('button', { name: '产品问答', exact: true }).click();
  const select = page.getByLabel('产品手册', { exact: true });
  await expect(select.locator('option').filter({ hasText: 'TP-LINK' })).toHaveCount(1);
  const doc = await select.locator('option').filter({ hasText: 'TP-LINK' }).getAttribute('value');
  await select.selectOption(doc!);
  await page.getByLabel('输入问题').fill('如何设置无线名称和无线密码？');
  await page.getByRole('button', { name: '发送问题' }).click();
  await expect(page.locator('.answer-card')).toBeVisible({ timeout: 120000 });
  await expect(page.locator('.answer-status')).toHaveText('手册原文');
  await expect(page.locator('.source-card').first()).toContainText('TP-LINK');
  await page.locator('.source-image').first().click();
  await expect(page.getByRole('dialog').locator('img')).toBeVisible();
  await page.getByRole('button', { name: '关闭图片', exact: true }).click();
  await page.screenshot({ path: 'test-results/desktop-chat.png', fullPage: true });
  for (const width of [1440, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 950 });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    expect(overflow, `Overflow at ${width}`).toBeFalsy();
    await page.screenshot({ path: `test-results/chat-${width}.png`, fullPage: true });
  }
  await page.getByRole('button', { name: '运行记录', exact: true }).click();
  await expect(page.locator('.run-item').first()).toContainText('如何设置无线名称');
  await page.reload();
  await page.getByRole('button', { name: '运行记录', exact: true }).click();
  await expect(page.locator('.run-item').first()).toContainText('如何设置无线名称');
  await page.getByRole('button', { name: '文档知识库', exact: true }).click();
  await page.getByLabel('搜索手册').fill('TP-LINK');
  await expect(page.locator('.manual-row')).toHaveCount(1);
  await page.getByRole('button', { name: '检查片段' }).click();
  await expect(page.locator('.preview-panel')).toContainText('解析预览');
  await page.screenshot({ path: 'test-results/knowledge-mobile.png', fullPage: true });
  expect(errors).toEqual([]);
});

test('batch import dialog and official/demo separation', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: '文档知识库', exact: true }).click();
  await page.getByRole('button', { name: '导入手册', exact: true }).click();
  await expect(page.getByRole('dialog')).toContainText('导入到正式资料');
  await page.getByRole('button', { name: '取消', exact: true }).click();
  await page.getByLabel('资料空间').selectOption('demo');
  await expect(page.locator('.notice').first()).toContainText('虚构示例');
  await expect(page.locator('.manual-row').filter({ hasText: 'TP-LINK' })).toHaveCount(0);
  await page.getByLabel('资料空间').selectOption('official');
  await expect(page.locator('.manual-row').filter({ hasText: 'TP-LINK' })).toHaveCount(1);
});

test('local model answers a real Roborock question with verified illustrations', async ({ page }) => {
  test.setTimeout(180000);
  await page.goto('/');
  const select = page.getByLabel('产品手册', { exact: true });
  const option = select.locator('option').filter({ hasText: '石头' });
  await expect(option).toHaveCount(1);
  await select.selectOption((await option.getAttribute('value'))!);
  await page.getByLabel('输入问题').fill('怎样连接石头 APP？');
  await page.getByRole('button', { name: '发送问题' }).click();
  await expect(page.locator('.answer-card')).toBeVisible({ timeout: 150000 });
  await expect(page.locator('.answer-status')).toHaveText(/模型回答|已回退原文/);
  await expect(page.locator('.answer-text')).toContainText('扫码连接');
  await expect(page.locator('.answer-text')).toContainText('2.4');
  await expect(page.locator('.source-card').first()).toContainText('打开上盖');
  await expect(page.locator('.question-bubble')).toBeInViewport();
  await page.screenshot({ path: 'test-results/local-model-desktop.png', fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: 'test-results/local-model-mobile.png', fullPage: true });
});
