import { useEffect, useRef, type ReactNode } from 'react'
import { AlertCircle, ArrowUpRight, BookOpen, ChevronRight, LoaderCircle, X } from 'lucide-react'
import { ApiError, errorText, type Law } from './api'

export const modeNames = { search: 'Tra cứu', linear: 'Hỏi đáp', bounded: 'Trợ lý tác tử' }
export const navNames = {
  assistant: 'Trợ lý pháp luật',
  library: 'Thư viện văn bản',
  practice: 'Luyện tập',
}
export type Page = keyof typeof navNames
export const lawTitles: Record<string, string> = {
  'L35-2024-QH15': 'Luật Đường bộ',
  'L36-2024-QH15': 'Luật Trật tự, an toàn giao thông đường bộ',
  'ND168-2024': 'Nghị định về xử phạt vi phạm giao thông đường bộ',
}
export function LawCover({ law }: { law: Law }) {
  const digits = law.name.match(/\d+/)?.[0]
  return (
    <span className={'cover cover-' + law.code.split('-')[0]} aria-hidden="true">
      <BookOpen size={12} />
      <b>{digits}</b>
    </span>
  )
}
export function LawRow({ law, onClick }: { law: Law; onClick: () => void }) {
  return (
    <button className="law-row" onClick={onClick}>
      <LawCover law={law} />
      <span>
        <strong>{lawTitles[law.code] ?? law.name}</strong>
        <small>{law.name.replace(/^(Luật|Nghị định) số /, '')}</small>
      </span>
      <ChevronRight size={14} />
    </button>
  )
}
export function Failure({ error, retry }: { error: unknown; retry?: () => void }) {
  return (
    <div className="failure" role="alert">
      <AlertCircle size={17} />
      <div>
        {errorText(error)}
        {error instanceof ApiError && error.requestId && (
          <small>Mã yêu cầu · {error.requestId}</small>
        )}
        {retry && (
          <button className="link" onClick={retry}>
            Thử lại
          </button>
        )}
      </div>
    </div>
  )
}
export function Loading({ children }: { children: ReactNode }) {
  return (
    <p className="loading" role="status">
      <LoaderCircle size={16} className="spin" />
      {children}
    </p>
  )
}
export function Official({ url }: { url: string }) {
  return (
    <a className="link" href={url} target="_blank" rel="noreferrer">
      Nguồn chính thức <ArrowUpRight size={14} />
    </a>
  )
}
export function Dialog({
  title,
  onClose,
  children,
}: {
  title: string
  onClose: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const d = ref.current
    d?.showModal()
    return () => d?.close()
  }, [])
  return (
    <dialog
      ref={ref}
      className="dialog"
      onCancel={onClose}
      aria-label={title}
      onClick={(e) => {
        if (e.target === ref.current) onClose()
      }}
    >
      <div className="dialog-head">
        <h2>{title}</h2>
        <button aria-label="Đóng" className="icon" onClick={onClose}>
          <X size={19} />
        </button>
      </div>
      {children}
    </dialog>
  )
}
