import { expect, test } from '@playwright/test'

test('domain outcomes keep their own labels and allow a contextual follow-up', async ({ page }) => {
  const states = ['clarify', 'out_of_scope', 'insufficient_evidence']
  const requests: { history: { role: string; content: string }[] }[] = []
  await page.route('**/api/v1/query', async (route) => {
    const status = states[requests.length]
    requests.push(route.request().postDataJSON())
    await route.fulfill({
      json: {
        request_id: 'ui-test',
        status,
        text: 'Thông điệp kiểm thử ' + status,
        corpus_version: 'test',
        evidence: [],
        claims: [],
        metrics: {},
        error_code: null,
      },
    })
  })
  await page.goto('/')
  for (const [i, expected] of ['Cần thêm thông tin', 'Ngoài phạm vi', 'Chưa đủ căn cứ'].entries()) {
    await page.getByLabel('Câu hỏi pháp luật').fill('Câu kiểm thử ' + i)
    await page.getByLabel('Câu hỏi pháp luật').press('Enter')
    await expect(page.locator('.turn').last().locator('.status')).toHaveText(expected)
  }
  expect(requests[1].history.map((m) => m.role)).toEqual(['user', 'assistant'])
  expect(requests[2].history).toHaveLength(4)
})

test('search, citation, article, inspector and erase use the real API', async ({ page }) => {
  await page.goto('/')
  await page
    .getByRole('textbox', { name: 'Câu hỏi pháp luật' })
    .fill('Khoản 4 Điều 2 Luật Đường bộ')
  await page.getByRole('button', { name: 'Gửi câu hỏi' }).click()
  await page.locator('.result-list button').first().click()
  await expect(page.locator('.evidence.chosen')).toContainText('khoản 4 Điều 2')
  await page.getByRole('button', { name: 'Đọc điều khoản' }).click()
  await expect(page.locator('.passage.selected')).toContainText('Kết cấu hạ tầng')
  await page.getByRole('link', { name: 'Trợ lý pháp luật' }).click()
  await page.getByRole('button', { name: 'Inspector' }).click()
  await expect(page.getByRole('dialog')).toContainText('search_results')
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'Cuộc trò chuyện mới' }).click()
  await expect(page.getByText('Bạn muốn tra cứu điều gì?')).toBeVisible()
  await page.locator('.history button').first().click()
  await expect(page.locator('.result-list')).toBeVisible()
  await page.getByRole('button', { name: 'Cài đặt', exact: true }).click()
  await page.getByRole('button', { name: 'Xóa tất cả hội thoại' }).click()
  await page.getByRole('button', { name: 'Xác nhận xóa' }).click()
  await expect(page.locator('.history button')).toHaveCount(0)
})

test('mobile navigation, theme, scope guard and document search', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByRole('button', { name: 'Bật giao diện tối' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.getByLabel('Chế độ trả lời').selectOption('bounded')
  await page.getByLabel('Câu hỏi pháp luật').fill('Luật mới nhất hôm nay là gì?')
  await page.getByLabel('Câu hỏi pháp luật').press('Enter')
  await expect(page.locator('.answer')).toContainText('Chưa đủ căn cứ')
  await page.getByRole('button', { name: 'Căn cứ', exact: true }).click()
  await expect(page.getByRole('dialog')).toContainText('Lượt này chưa có căn cứ')
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'Mở điều hướng' }).click()
  await page.getByRole('link', { name: 'Thư viện văn bản' }).click()
  await page.getByLabel('Tìm văn bản hoặc điều').fill('Điều 1')
  await page.locator('.match').first().click()
  await expect(page.locator('.passage').first()).toBeVisible()
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
    .toBe(true)
})

test('quiz interaction after a controlled provider response', async ({ page }) => {
  // Only this test replaces quiz generation. The passage navigation uses the live corpus.
  const catalog = await (await page.request.get('/api/v1/documents')).json()
  await page.route('**/api/v1/quiz', (r) =>
    r.fulfill({
      json: [
        {
          question: 'Câu kiểm thử giao diện',
          options: { A: 'Một', B: 'Hai', C: 'Ba', D: 'Bốn' },
          correct_answer: 'B',
          explanation: 'Giải thích kiểm thử',
          chunk_id: 'luatso-35-2024-QH15_D2_K4',
          citation: 'khoản 4 Điều 2',
          corpus_version: catalog.corpus_version,
        },
      ],
    }),
  )
  await page.goto('/#/practice')
  await page.getByLabel('Chủ đề').fill('giao thông')
  await page.getByRole('button', { name: 'Tạo đề', exact: true }).click()
  await page.getByRole('button', { name: 'B Hai' }).click()
  await expect(page.locator('.explain')).toContainText('Giải thích kiểm thử')
  await page.locator('.explain button').click()
  await expect(page.locator('.passage.selected')).toBeVisible()
  await page.getByRole('link', { name: 'Luyện tập', exact: true }).click()
  await page.getByRole('button', { name: 'Xem kết quả' }).click()
  await expect(page.locator('.score')).toHaveText('1 / 1')
})

test('rate limit is actionable and retry reuses the real query', async ({ page }) => {
  await page.route(
    '**/api/v1/query',
    (r) =>
      r.fulfill({
        status: 429,
        json: { error_code: 'provider_http_429', request_id: 'test-only' },
      }),
    { times: 1 },
  )
  await page.goto('/')
  await page.getByRole('button', { name: 'Phạm vi của Luật Đường bộ' }).click()
  await expect(page.getByRole('alert')).toContainText('giới hạn')
  await page.getByRole('button', { name: 'Thử lại' }).click()
  await expect(page.locator('.result-list button').first()).toBeVisible()
  await expect(page.locator('.turn')).toHaveCount(1)
})
