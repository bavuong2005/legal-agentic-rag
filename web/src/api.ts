export type Mode = 'search' | 'linear' | 'bounded'
export type Status =
  | 'search_results'
  | 'answered'
  | 'clarify'
  | 'insufficient_evidence'
  | 'out_of_scope'
  | 'unavailable'
export interface Evidence {
  chunk_id: string
  provision_id: string
  corpus_version: string
  citation: string
  official_url: string
  quote: string
  score: number
  stage_ranks: Record<string, number>
}
export interface Result {
  request_id: string
  status: Status
  text: string
  corpus_version: string
  claims: { text: string; supports: { chunk_id: string; quote: string }[] }[]
  evidence: Evidence[]
  error_code: string | null
  metrics: {
    total_ms?: number
    retrieval_passes?: Record<string, string[]>[]
    before_packing?: string[]
    sent_ids?: string[]
    retrieval_calls?: number
    usage?: unknown[]
  }
}
export interface Message {
  role: 'user' | 'assistant'
  content: string
}
export interface Query {
  question: string
  mode: Mode
  k: number
  history: Message[]
}
export interface Article {
  number: string
  title: string
  chapter: string
  section: string
}
export interface Law {
  code: string
  name: string
  official_url: string
  effective_from: string | null
  review_status: string
  articles: Article[]
}
export interface Catalog {
  corpus_version: string
  documents: Law[]
}
export interface Detail {
  article: Article
  law_code: string
  passages: {
    chunk_id: string
    citation: string
    header: string
    text: string
    clause_head: string
    quote: string
  }[]
}
export interface QuizItem {
  corpus_version: string
  question: string
  options: Record<string, string>
  correct_answer: string
  explanation: string
  chunk_id: string
  citation: string
}
export class ApiError extends Error {
  constructor(
    public code: string,
    public requestId?: string,
  ) {
    super(code)
  }
}
async function request<T>(path: string, payload?: unknown, signal?: AbortSignal): Promise<T> {
  const timeout = AbortSignal.timeout(60000)
  try {
    const response = await fetch('/api/v1/' + path, {
      method: payload === undefined ? 'GET' : 'POST',
      headers: payload === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: payload === undefined ? undefined : JSON.stringify(payload),
      signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    })
    if (!response.ok) {
      const body = await response.json().catch(() => ({}))
      // A failed generation can still carry real retrieval evidence and timings.
      if (path === 'query' && body.status === 'unavailable' && Array.isArray(body.evidence))
        return body as T
      throw new ApiError(body.error_code || 'http_' + response.status, body.request_id)
    }
    return (await response.json()) as T
  } catch (err) {
    if (err instanceof ApiError || signal?.aborted) throw err
    throw new ApiError(timeout.aborted ? 'deadline_exceeded' : 'network')
  }
}
const snapshot = (version?: string) => (version ? '?version=' + encodeURIComponent(version) : '')
export const api = {
  catalog: (signal?: AbortSignal) => request<Catalog>('documents', undefined, signal),
  query: (q: Query) => request<Result>('query', q),
  article: (law: string, n: string, signal?: AbortSignal, version?: string) =>
    request<Detail>(
      'documents/' + encodeURIComponent(law) + '/' + encodeURIComponent(n) + snapshot(version),
      undefined,
      signal,
    ),
  locate: (id: string, version: string) =>
    request<{ law_code: string; article_no: string }>(
      'passages/' + encodeURIComponent(id) + snapshot(version),
    ),
  quiz: (topic: string, num_questions: number, random_mode: boolean) =>
    request<QuizItem[]>('quiz', { topic, num_questions, random_mode }),
}
export function errorText(error: unknown): string {
  const code = error instanceof ApiError ? error.code : ''
  if (code === 'http_409')
    return 'Căn cứ thuộc phiên dữ liệu khác. Hãy tra cứu lại trong thư viện hiện tại.'
  if (code.endsWith('429')) return 'Đã chạm giới hạn yêu cầu. Hãy đợi trước khi thử lại.'
  if (['deadline_exceeded', 'provider_http_408', 'provider_http_504', 'http_504'].includes(code))
    return 'Yêu cầu đã quá thời gian chờ. Bạn có thể thử lại hoặc chuyển sang tra cứu.'
  if (code === 'network') return 'Mất kết nối với máy chủ. Hãy kiểm tra mạng và trạng thái API.'
  if (
    [
      'provider_not_configured',
      'missing_dependency',
      'provider_http_401',
      'provider_http_403',
      'provider_http_404',
    ].includes(code)
  )
    return 'Dịch vụ sinh chưa sẵn sàng. Kiểm tra model, API key và extra ở máy chủ; chế độ tra cứu vẫn dùng được.'
  if (code === 'http_404') return 'Không tìm thấy căn cứ trong phiên dữ liệu này.'
  if (code === 'http_422')
    return 'Dữ liệu gửi lên chưa hợp lệ. Hãy kiểm tra câu hỏi và các tùy chọn.'
  if (code.includes('invalid_quiz') || code === 'truncated_output')
    return 'Model trả kết quả chưa đầy đủ hoặc sai cấu trúc. Hãy thử với yêu cầu ngắn hơn.'
  return 'Máy chủ chưa thể hoàn tất yêu cầu. Hãy thử lại sau.'
}
