import { useEffect, useRef, useState } from 'react'
import { ArrowLeft, ArrowRight, BookOpen, FileText, Search } from 'lucide-react'
import { api, ApiError, type Catalog, type Detail } from './api'
import { Failure, LawCover, lawTitles, Loading, Official } from './ui'

export function libraryUrl(code?: string, n?: string, id?: string, version?: string) {
  return (
    '#/' +
    ['library', code, n, id, version]
      .filter(Boolean)
      .map((v) => encodeURIComponent(v!))
      .join('/')
  )
}
const normalize = (s: string) => s.normalize('NFC').toLocaleLowerCase('vi').trim()
export function Library({ catalog, parts }: { catalog: Catalog; parts: string[] }) {
  const [code, n, chunk, version] = parts
  const [filter, setFilter] = useState('')
  const [detail, setDetail] = useState<Detail | null>(null)
  const [error, setError] = useState<Error | null>(null)
  const [attempt, refresh] = useState(0)
  const selected = useRef<HTMLElement>(null)
  const law = catalog.documents.find((d) => d.code === code)
  useEffect(() => {
    setDetail(null)
    setError(null)
    if (!code || !n) return
    const controller = new AbortController()
    api
      .article(code, n, controller.signal, version)
      .then((d) => {
        if (!controller.signal.aborted) setDetail(d)
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(e)
      })
    return () => controller.abort()
  }, [code, n, attempt, version])
  useEffect(() => {
    if (detail && chunk) selected.current?.scrollIntoView({ block: 'center' })
  }, [detail, chunk])
  const search = (
    <label className="searchbox">
      <Search size={17} />
      <input
        value={filter}
        onChange={(e) => setFilter(e.target.value)}
        placeholder="Tìm tên, số hiệu hoặc số điều…"
        aria-label="Tìm văn bản hoặc điều"
      />
    </label>
  )
  if (code && !law)
    return (
      <div className="page-body">
        <Failure error={new ApiError('http_404')} />
        <a href="#/library">Về thư viện</a>
      </div>
    )
  if (law && n)
    return (
      <div className="page-body reader">
        <a className="back" href={libraryUrl(code)}>
          <ArrowLeft size={15} /> Danh sách điều
        </a>
        {error ? (
          <Failure error={error} retry={() => refresh((a) => a + 1)} />
        ) : !detail || detail.law_code !== code || detail.article.number !== n ? (
          <Loading>Đang mở điều khoản…</Loading>
        ) : (
          <>
            <p className="kicker">{law.name}</p>
            <h1>
              Điều {n}. {detail.article.title}
            </h1>
            <p className="muted">
              {[detail.article.chapter, detail.article.section].filter(Boolean).join(' / ')}
            </p>
            <Official url={law.official_url} />
            {detail.passages.map((p) => (
              <section
                key={p.chunk_id}
                ref={p.chunk_id === chunk ? selected : undefined}
                className={'passage ' + (p.chunk_id === chunk ? 'selected' : '')}
              >
                <h3>{p.header}</h3>
                {p.clause_head && !p.text.startsWith(p.clause_head) && (
                  <p className="muted">{p.clause_head}</p>
                )}
                <p>{p.text}</p>
              </section>
            ))}
          </>
        )}
      </div>
    )
  if (law) {
    const articles = law.articles.filter((a) =>
      normalize('Điều ' + a.number + ' ' + a.title + ' ' + a.chapter + ' ' + a.section).includes(
        normalize(filter),
      ),
    )
    return (
      <div className="page-body">
        <a href="#/library" className="back">
          <ArrowLeft size={15} /> Thư viện
        </a>
        <p className="kicker">{law.name}</p>
        <h1>{lawTitles[law.code] ?? law.name}</h1>
        <div className="reader-meta">
          {law.articles.length} điều <Official url={law.official_url} />
        </div>
        {search}
        {law.effective_from && (
          <details className="version">
            <summary>Mốc hiệu lực trong metadata</summary>
            <p>{law.effective_from} · Bản chụp chưa đối chiếu đầy đủ văn bản ký và các sửa đổi.</p>
          </details>
        )}
        <div className="article-list">
          {articles.map((a) => (
            <a href={libraryUrl(code, a.number)} key={a.number}>
              <span>Điều {a.number}</span>
              <strong>{a.title}</strong>
              <ArrowRight size={16} />
            </a>
          ))}
        </div>
        {!articles.length && <p className="muted">Không có điều nào khớp từ khóa.</p>}
      </div>
    )
  }
  const term = normalize(filter)
  return (
    <div className="page-body">
      <p className="kicker">
        <BookOpen size={15} /> Kho tài liệu
      </p>
      <h1>Thư viện văn bản</h1>
      <p className="muted">Mở văn bản để đọc từng điều hoặc tìm nhanh theo tiêu đề điều khoản.</p>
      {search}
      <div className="books">
        {catalog.documents.map((d) => {
          const matches = d.articles.filter((a) =>
            normalize('Điều ' + a.number + ' ' + a.title).includes(term),
          )
          if (
            term &&
            !normalize(d.name + ' ' + lawTitles[d.code]).includes(term) &&
            !matches.length
          )
            return null
          return (
            <section className="book" key={d.code}>
              <a href={libraryUrl(d.code)}>
                <LawCover law={d} />
                <span>
                  <small>{d.name}</small>
                  <h2>{lawTitles[d.code] ?? d.name}</h2>
                  <small>{d.articles.length} điều</small>
                </span>
                <ArrowRight size={16} />
              </a>
              {term &&
                matches.slice(0, 8).map((a) => (
                  <a className="match" key={a.number} href={libraryUrl(d.code, a.number)}>
                    <FileText size={13} /> Điều {a.number}. {a.title}
                  </a>
                ))}
            </section>
          )
        })}
      </div>
      {term &&
        !catalog.documents.some(
          (d) =>
            normalize(d.name + ' ' + lawTitles[d.code]).includes(term) ||
            d.articles.some((a) => normalize('Điều ' + a.number + ' ' + a.title).includes(term)),
        ) && <p>Không có kết quả phù hợp.</p>}
    </div>
  )
}
