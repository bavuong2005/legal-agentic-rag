import { expect, test } from '@playwright/test'

test('opt-in Gemini: claim citation, quiz grading and legal source', async ({ page }) => {
  test.skip(process.env.ROADLAW_LIVE !== '1', 'Uses hosted generation; opt in explicitly.')
  test.setTimeout(120000)
  await page.goto('/')
  await page.getByLabel('Chế độ trả lời').selectOption('linear')
  await page
    .getByLabel('Câu hỏi pháp luật')
    .fill('Khoản 4 Điều 2 Luật Đường bộ định nghĩa kết cấu hạ tầng đường bộ như thế nào?')
  await page.getByRole('button', { name: 'Gửi câu hỏi' }).click()
  await page
    .getByRole('button', { name: /^Xem căn cứ/ })
    .first()
    .click({ timeout: 55000 })
  await expect(page.locator('.evidence.chosen blockquote')).toBeVisible()
  await page.getByRole('link', { name: 'Luyện tập', exact: true }).click()
  await page.getByLabel('Chủ đề').fill('đèn tín hiệu giao thông')
  await page.getByLabel('Số câu hỏi').fill('1')
  await page.getByRole('button', { name: 'Tạo đề', exact: true }).click()
  await page.locator('.options button').first().click({ timeout: 55000 })
  await expect(page.locator('.explain')).toBeVisible()
  await page.locator('.explain button').click()
  await expect(page.locator('.passage.selected')).toBeVisible()
  await page.getByRole('link', { name: 'Luyện tập', exact: true }).click()
  await page.getByRole('button', { name: 'Xem kết quả' }).click()
  await expect(page.locator('.score')).toHaveText(/[01] \/ 1/)
})
