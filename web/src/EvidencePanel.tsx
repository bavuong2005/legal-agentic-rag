import { ArrowRight, BookMarked, Files, Info, LibraryBig, PanelRightClose } from 'lucide-react'
import { type Catalog, type Evidence } from './api'
import { type Turn } from './Assistant'
import { Failure, LawRow, Loading, Official } from './ui'
import { libraryUrl } from './Library'

export interface Selection {
  turn: Turn
  id: string
  quote?: string
}
function Quote({ e, match }: { e: Evidence; match?: string }) {
  const at = match ? e.quote.indexOf(match) : -1
  return (
    <blockquote>
      {at >= 0 && match ? (
        <>
          {e.quote.slice(0, at)}
          <mark>{match}</mark>
          {e.quote.slice(at + match.length)}
        </>
      ) : (
        <>
          {match && (
            <p>
              Trích dẫn đã đối chiếu · <mark>{match}</mark>
            </p>
          )}
          {e.quote}
        </>
      )}
    </blockquote>
  )
}
interface Props {
  catalog: Catalog | null
  error: Error | null
  reload: () => void
  selection: Selection | null
  turn?: Turn
  select: (s: Selection) => void
  openChunk: (id: string, version: string) => void
  close: () => void
}
export function EvidencePanel({
  catalog,
  error,
  reload,
  turn,
  selection,
  select,
  openChunk,
  close,
}: Props) {
  const r = turn?.result
  return (
    <>
      <div className="panel-title">
        <span className="panel-emblem">
          <BookMarked size={18} />
        </span>
        <h2>Sổ căn cứ</h2>
        <button className="icon" onClick={close} aria-label="Thu gọn sổ căn cứ">
          <PanelRightClose size={17} />
        </button>
      </div>
      <div className="panel-content">
        {r?.evidence.length ? (
          <section>
            <h3>
              Căn cứ của lượt trả lời <span className="count">{r.evidence.length}</span>
            </h3>
            <div className="evidence-list">
              {r.evidence.map((e, i) => {
                const active = selection?.id === e.chunk_id
                return (
                  <div key={e.chunk_id} className={'evidence ' + (active ? 'chosen' : '')}>
                    <button
                      aria-expanded={active}
                      onClick={() => select({ turn: turn!, id: active ? '' : e.chunk_id })}
                    >
                      <span className="ref-index">{i + 1}</span>
                      <strong>{e.citation}</strong>
                    </button>
                    {active && (
                      <>
                        <Quote e={e} match={selection?.quote} />
                        <button
                          className="link"
                          onClick={() => openChunk(e.chunk_id, e.corpus_version)}
                        >
                          Đọc điều khoản <ArrowRight size={13} />
                        </button>
                        <Official url={e.official_url} />
                      </>
                    )}
                  </div>
                )
              })}
            </div>
          </section>
        ) : (
          <div className="empty-evidence">
            <div className="paper-icon">
              <Files size={28} strokeWidth={1.35} />
            </div>
            <strong>{r ? 'Lượt này chưa có căn cứ' : 'Chưa có căn cứ được chọn'}</strong>
            <p>
              {r
                ? 'Chọn một lượt có kết quả để xem trích dẫn.'
                : 'Căn cứ và trích đoạn sẽ xuất hiện ở đây khi bạn tra cứu.'}
            </p>
          </div>
        )}
        <div className="shelf">
          <div className="section-caption">
            <LibraryBig size={16} />
            <h3>Văn bản trong thư viện</h3>
          </div>
          {error ? (
            <Failure error={error} retry={reload} />
          ) : catalog ? (
            catalog.documents.map((l) => (
              <LawRow
                key={l.code}
                law={l}
                onClick={() => {
                  location.hash = libraryUrl(l.code)
                  closeOnMobile(close)
                }}
              />
            ))
          ) : (
            <Loading>Đang tải văn bản…</Loading>
          )}
          <a href="#/library" className="link" onClick={() => closeOnMobile(close)}>
            Mở thư viện <ArrowRight size={14} />
          </a>
        </div>
        <div className="scope">
          <Info size={16} />
          <div>
            <strong>Phạm vi đối chiếu</strong>
            <p>
              Tra cứu trên bản chụp dữ liệu. Hãy kiểm tra văn bản gốc và các sửa đổi khi áp dụng
              theo ngày.
            </p>
          </div>
        </div>
        {catalog && (
          <details className="version">
            <summary>Phiên dữ liệu</summary>
            <code>{r?.corpus_version ?? catalog.corpus_version}</code>
          </details>
        )}
      </div>
    </>
  )
}
function closeOnMobile(close: () => void) {
  if (window.matchMedia('(max-width: 1150px)').matches) close()
}
