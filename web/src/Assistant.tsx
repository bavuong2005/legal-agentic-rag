import { useEffect, useRef, useState } from 'react'
import Markdown from 'react-markdown'
import {
  ArrowDownLeft,
  ArrowRight,
  ArrowUp,
  Bike,
  BookOpen,
  Check,
  ChevronRight,
  Code2,
  Copy,
  CornerDownLeft,
  FileText,
  ListFilter,
  MessageSquareText,
  Route,
  ScanSearch,
  Search,
  SlidersHorizontal,
} from 'lucide-react'
import { ApiError, type Evidence, type Mode, type Query, type Result } from './api'
import { Dialog, Failure, Loading, modeNames } from './ui'

export interface Turn {
  id: string
  query: Query
  result?: Result
  error?: Error
}
export interface Chat {
  id: string
  turns: Turn[]
}
export type Cite = (turn: Turn, id: string, quote?: string) => void
const suggestions = [
  {
    icon: Route,
    title: 'Phạm vi của Luật Đường bộ',
    text: 'Điều 1 Luật Đường bộ quy định phạm vi điều chỉnh như thế nào?',
  },
  {
    icon: Bike,
    title: 'Quy định về tín hiệu đèn',
    text: 'Người điều khiển xe máy cần chấp hành đèn tín hiệu giao thông như thế nào?',
  },
  {
    icon: BookOpen,
    title: 'Kết cấu hạ tầng đường bộ',
    text: 'Khoản 4 Điều 2 Luật Đường bộ định nghĩa kết cấu hạ tầng đường bộ thế nào?',
  },
]
const statusNames: Record<Result['status'], string> = {
  search_results: 'Kết quả tra cứu',
  answered: 'Trả lời có căn cứ',
  clarify: 'Cần thêm thông tin',
  insufficient_evidence: 'Chưa đủ căn cứ',
  out_of_scope: 'Ngoài phạm vi',
  unavailable: 'Dịch vụ chưa sẵn sàng',
}
function cleanExcerpt(e: Evidence) {
  return (
    e.quote
      .split('\n')
      .filter((s) => !s.startsWith('['))
      .join(' ') || e.quote
  )
}
function RichText({ text }: { text: string }) {
  return (
    <Markdown
      skipHtml
      components={{ a: ({ children }) => <span>{children}</span>, img: () => null }}
    >
      {text}
    </Markdown>
  )
}
function TurnView({
  turn,
  onCite,
  onInspect,
  retry,
  onFollow,
}: {
  turn: Turn
  onCite: Cite
  onInspect: (t: Turn) => void
  retry: () => void
  onFollow: (text: string) => void
}) {
  const [copied, setCopied] = useState(false)
  const [copyFail, setCopyFail] = useState(false)
  const r = turn.result
  return (
    <article className="turn">
      <div className="user-msg">
        <span>Bạn</span>
        <p>{turn.query.question}</p>
      </div>
      {turn.error ? (
        <Failure error={turn.error} retry={retry} />
      ) : !r ? (
        <Loading>
          {turn.query.mode === 'search'
            ? 'Đang tra cứu văn bản…'
            : 'Đang xử lý câu hỏi và kiểm tra căn cứ…'}
        </Loading>
      ) : (
        <div className="answer">
          <div className="answer-by">
            <img src="/mark.svg" alt="" />
            <strong>RoadLawQA</strong>
            <span className="status">{statusNames[r.status]}</span>
          </div>
          {r.claims.length ? (
            r.claims.map((c, i) => (
              <div className="claim" key={i}>
                <RichText text={c.text} />
                <div className="refs">
                  {c.supports.map((s, j) => {
                    const n = r.evidence.findIndex((e) => e.chunk_id === s.chunk_id)
                    return n < 0 ? null : (
                      <button
                        key={j}
                        aria-label={'Xem căn cứ ' + (n + 1)}
                        onClick={() => onCite(turn, s.chunk_id, s.quote)}
                      >
                        <FileText size={12} />
                        {n + 1}
                      </button>
                    )
                  })}
                </div>
              </div>
            ))
          ) : r.status === 'unavailable' ? (
            <Failure
              error={new ApiError(r.error_code ?? 'unavailable', r.request_id)}
              retry={retry}
            />
          ) : (
            <RichText text={r.text} />
          )}
          {r.status === 'search_results' && (
            <div className="result-list">
              {r.evidence.map((e, i) => (
                <button key={e.chunk_id} onClick={() => onCite(turn, e.chunk_id)}>
                  <span className="ref-index">{i + 1}</span>
                  <span>
                    <strong>{e.citation}</strong>
                    <small>{cleanExcerpt(e)}</small>
                  </span>
                  <ChevronRight size={16} />
                </button>
              ))}
            </div>
          )}
          {r.status === 'search_results' && !r.evidence.length && (
            <p className="muted">Hãy thử tên văn bản, số điều hoặc một cụm từ khác.</p>
          )}
          <div className="actions">
            <button
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(
                    [r.text, ...r.evidence.map((e) => e.citation + ' — ' + e.official_url)].join(
                      '\n',
                    ),
                  )
                  setCopied(true)
                  setCopyFail(false)
                } catch {
                  setCopyFail(true)
                }
              }}
            >
              {copied ? <Check size={14} /> : <Copy size={14} />}{' '}
              {copied ? 'Đã sao chép' : 'Sao chép'}
            </button>
            <button onClick={() => onInspect(turn)}>
              <Code2 size={15} /> Inspector
            </button>
          </div>
          {copyFail && (
            <small role="alert">
              Trình duyệt chưa cho phép sao chép. Bạn có thể chọn văn bản và sao chép thủ công.
            </small>
          )}
          {r.evidence[0] && (
            <button
              className="follow"
              onClick={() => onFollow('Giải thích nội dung ' + r.evidence[0].citation)}
            >
              <ArrowDownLeft size={14} /> Hỏi tiếp về căn cứ đầu tiên
            </button>
          )}
        </div>
      )}
    </article>
  )
}
export function Inspector({ turn, onClose }: { turn: Turn; onClose: () => void }) {
  const r = turn.result!
  return (
    <Dialog title="Inspector" onClose={onClose}>
      <p className="muted">Thông tin thực thi của lượt đã chọn.</p>
      <dl className="facts">
        <dt>Truy vấn</dt>
        <dd>{turn.query.question}</dd>
        <dt>Chế độ</dt>
        <dd>{modeNames[turn.query.mode]}</dd>
        <dt>Trạng thái</dt>
        <dd>{r.status}</dd>
        <dt>Request ID</dt>
        <dd>{r.request_id}</dd>
        <dt>Phiên corpus</dt>
        <dd>{r.corpus_version}</dd>
        {r.metrics.total_ms != null && (
          <>
            <dt>Thời gian trong service</dt>
            <dd>{r.metrics.total_ms.toFixed(1)} ms</dd>
          </>
        )}
      </dl>
      {r.metrics.retrieval_passes?.map((pass, index) => (
        <section className="trace-pass" key={index}>
          <h3>Lượt truy hồi {index + 1}</h3>
          {Object.entries(pass).map(([stage, ids]) => (
            <details key={stage}>
              <summary>
                {stage} · {ids.length} đoạn
              </summary>
              {ids.length ? (
                <ol>
                  {ids.map((id) => (
                    <li key={id}>
                      <code>{id}</code>
                    </li>
                  ))}
                </ol>
              ) : (
                <small>Không có ID ở bước này.</small>
              )}
            </details>
          ))}
        </section>
      ))}
      {Object.entries(r.metrics)
        .filter(([k]) => k !== 'total_ms' && k !== 'retrieval_passes')
        .map(([k, v]) => (
          <details key={k}>
            <summary>{k}</summary>
            <pre>{JSON.stringify(v, null, 2)}</pre>
          </details>
        ))}
    </Dialog>
  )
}
interface Props {
  chat: Chat
  mode: Mode
  k: number
  onMode: (m: Mode) => void
  onSettings: () => void
  send: (text: string) => void
  retry: (t: Turn) => void
  onCite: Cite
  onInspect: (t: Turn) => void
}
export function Assistant({
  chat,
  mode,
  k,
  onMode,
  onSettings,
  send,
  retry,
  onCite,
  onInspect,
}: Props) {
  const [draft, setDraft] = useState('')
  const input = useRef<HTMLTextAreaElement>(null)
  const end = useRef<HTMLDivElement>(null)
  const last = chat.turns.at(-1)
  const busy = !!last && !last.result && !last.error
  useEffect(() => {
    if (last) end.current?.scrollIntoView({ block: 'nearest' })
  }, [last])
  function submit() {
    if (!busy && draft.trim()) {
      send(draft.trim())
      setDraft('')
    }
  }
  const composer = (
    <form
      className="composer"
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <label className="sr" htmlFor="question">
        Câu hỏi pháp luật
      </label>
      <textarea
        id="question"
        ref={input}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        placeholder="Nhập câu hỏi hoặc viện dẫn điều, khoản…"
        maxLength={2000}
        rows={2}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault()
            submit()
          }
        }}
      />
      <div className="composer-bar">
        <div className="select-pill">
          <ListFilter size={14} />
          <select
            aria-label="Chế độ trả lời"
            value={mode}
            onChange={(e) => onMode(e.target.value as Mode)}
          >
            {Object.entries(modeNames).map(([v, n]) => (
              <option value={v} key={v}>
                {n}
              </option>
            ))}
          </select>
        </div>
        <button
          type="button"
          className="icon adjust"
          onClick={onSettings}
          aria-label={'Cài đặt, tối đa ' + k + ' căn cứ'}
        >
          <SlidersHorizontal size={16} />
        </button>
        <span className="enter-hint">
          <CornerDownLeft size={12} /> Enter để gửi
        </span>
        <button className="send" aria-label="Gửi câu hỏi" disabled={busy || !draft.trim()}>
          <ArrowUp size={19} />
        </button>
      </div>
    </form>
  )
  return (
    <section className={'assistant ' + (last ? 'has-turns' : '')}>
      {!last ? (
        <>
          <div className="masthead">
            <div className="mast-inner">
              <div className="mast-label">
                <BookOpen size={15} /> Pháp luật giao thông Việt Nam
              </div>
              <h1>Trợ lý pháp luật</h1>
              <p>
                Tra cứu điều khoản và đối chiếu căn cứ
                <br className="wide-only" /> từ văn bản gốc.
              </p>
            </div>
          </div>
          <div className="desk">
            <h2>Bạn muốn tra cứu điều gì?</h2>
            {composer}
            <div className="section-caption">
              <MessageSquareText size={16} />
              <h3>Câu hỏi gợi ý</h3>
            </div>
            <div className="suggestions">
              {suggestions.map(({ icon: Icon, title, text }) => (
                <button key={title} onClick={() => send(text)}>
                  <span className="tile-icon">
                    <Icon size={19} />
                  </span>
                  <span>{title}</span>
                  <ArrowRight size={15} />
                </button>
              ))}
            </div>
          </div>
        </>
      ) : (
        <>
          <div className="conversation">
            <div className="conversation-title">
              <ScanSearch size={18} />
              <h1>Phiên tra cứu</h1>
            </div>
            {chat.turns.map((t) => (
              <TurnView
                key={t.id}
                turn={t}
                onCite={onCite}
                onInspect={onInspect}
                retry={() => retry(t)}
                onFollow={(text) => {
                  setDraft(text)
                  input.current?.focus()
                }}
              />
            ))}
            <div ref={end} />
          </div>
          <div className="chat-dock">{composer}</div>
        </>
      )}
      {!last && (
        <div className="desk-note">
          <Search size={14} />
          <span>Tra cứu theo nội dung, số hiệu văn bản hoặc điều khoản.</span>
        </div>
      )}
    </section>
  )
}
