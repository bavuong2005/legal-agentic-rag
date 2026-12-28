import { useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  BookOpen,
  Bookmark,
  Check,
  ChevronRight,
  GraduationCap,
  History,
  Menu,
  MessageSquare,
  Moon,
  PanelRightOpen,
  Plus,
  Scale,
  Settings2,
  Sun,
  Trash2,
} from 'lucide-react'
import { api, type Catalog, type Message, type Mode, type Query } from './api'
import { Assistant, Inspector, type Chat, type Turn } from './Assistant'
import { EvidencePanel, type Selection } from './EvidencePanel'
import { Library, libraryUrl } from './Library'
import { Practice } from './Practice'
import { Dialog, Failure, Loading, modeNames, navNames, type Page } from './ui'

const newChat = (): Chat => ({ id: crypto.randomUUID(), turns: [] })
function route() {
  try {
    return location.hash.replace(/^#\/?/, '').split('/').map(decodeURIComponent)
  } catch {
    return ['assistant']
  }
}
function useMatch(query: string) {
  const [matches, set] = useState(() => matchMedia(query).matches)
  useEffect(() => {
    const mq = matchMedia(query)
    const change = () => set(mq.matches)
    mq.addEventListener('change', change)
    return () => mq.removeEventListener('change', change)
  }, [query])
  return matches
}
export function App() {
  const [path, setPath] = useState(route)
  const page: Page = path[0] === 'library' || path[0] === 'practice' ? path[0] : 'assistant'
  const [chats, setChats] = useState<Chat[]>(() => [newChat()]),
    [active, setActive] = useState(chats[0].id)
  const chat = chats.find((c) => c.id === active)!
  const [catalog, setCatalog] = useState<Catalog | null>(null),
    [catalogError, setCatalogError] = useState<Error | null>(null),
    [attempt, setAttempt] = useState(0)
  const [mode, setMode] = useState<Mode>('search'),
    [k, setK] = useState(5),
    [settings, showSettings] = useState(false),
    [clear, confirmClear] = useState(false)
  const [dark, setDark] = useState(() => document.documentElement.dataset.theme === 'dark')
  const [navOpen, setNavOpen] = useState(false),
    [collapsed, collapse] = useState(false),
    [drawer, setDrawer] = useState(false)
  const mobile = useMatch('(max-width: 760px)'),
    compact = useMatch('(max-width: 1150px)')
  const [selection, select] = useState<Selection | null>(null),
    [inspect, setInspect] = useState<Turn | null>(null),
    [linkError, setLinkError] = useState<Error | null>(null)
  const pending = useRef(new Set<string>())
  useEffect(() => {
    const fn = () => {
      setPath(route())
      setNavOpen(false)
      setDrawer(false)
      setLinkError(null)
    }
    window.addEventListener('hashchange', fn)
    return () => window.removeEventListener('hashchange', fn)
  }, [])
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    try {
      localStorage.setItem('roadlaw.theme', dark ? 'dark' : 'light')
    } catch {
      /* optional preference */
    }
  }, [dark])
  useEffect(() => {
    const c = new AbortController()
    setCatalogError(null)
    api
      .catalog(c.signal)
      .then((data) => {
        if (!c.signal.aborted) setCatalog(data)
      })
      .catch((e) => {
        if (!c.signal.aborted) setCatalogError(e)
      })
    return () => c.abort()
  }, [attempt])
  function jump(id: string) {
    setActive(id)
    select(null)
    location.hash = '/assistant'
    setNavOpen(false)
  }
  function create() {
    const c = newChat()
    setChats((current) => [c, ...current.filter((x) => x.turns.length)])
    jump(c.id)
  }
  function erase() {
    const c = newChat()
    setChats([c])
    jump(c.id)
    confirmClear(false)
    showSettings(false)
    setInspect(null)
  }
  function patchTurn(chatId: string, tid: string, data: Partial<Turn>) {
    setChats((all) =>
      all.map((c) =>
        c.id === chatId
          ? { ...c, turns: c.turns.map((t) => (t.id === tid ? { ...t, ...data } : t)) }
          : c,
      ),
    )
  }
  async function execute(q: Query, retryId?: string) {
    const chatId = chat.id
    if (pending.current.has(chatId)) return
    pending.current.add(chatId)
    select(null)
    const turn = { id: retryId ?? crypto.randomUUID(), query: q }
    if (retryId) patchTurn(chatId, retryId, { error: undefined, result: undefined })
    else
      setChats((all) => all.map((c) => (c.id === chatId ? { ...c, turns: [...c.turns, turn] } : c)))
    try {
      patchTurn(chatId, turn.id, { result: await api.query(q) })
    } catch (e) {
      patchTurn(chatId, turn.id, { error: e as Error })
    } finally {
      pending.current.delete(chatId)
    }
  }
  function send(question: string) {
    const history: Message[] = chat.turns
      .flatMap((t) =>
        t.result
          ? [
              { role: 'user' as const, content: t.query.question },
              { role: 'assistant' as const, content: t.result.text.slice(0, 2000) },
            ]
          : [],
      )
      .slice(-8)
    void execute({ question, mode, k, history })
  }
  async function openChunk(id: string, version: string) {
    try {
      const l = await api.locate(id, version)
      location.hash = libraryUrl(l.law_code, l.article_no, id, version)
      setDrawer(false)
    } catch (e) {
      setLinkError(e as Error)
    }
  }
  const latest = chat.turns.at(-1)
  const chosen = selection && chat.turns.some((t) => t.id === selection.turn.id) ? selection : null
  const panel = (
    <EvidencePanel
      catalog={catalog}
      error={catalogError}
      reload={() => setAttempt((a) => a + 1)}
      selection={chosen}
      turn={chosen?.turn ?? latest}
      select={select}
      openChunk={openChunk}
      close={() => {
        if (compact) setDrawer(false)
        else collapse(true)
      }}
    />
  )
  const navigation = (
    <>
      <div className="brand">
        <img src="/mark.svg" alt="" />
        <div>
          RoadLaw<span>QA</span>
          <small>Legal workspace</small>
        </div>
      </div>
      <button className="new-chat" onClick={create}>
        <Plus size={17} /> Cuộc trò chuyện mới
      </button>
      <div className="nav-label">Không gian làm việc</div>
      <nav aria-label="Điều hướng chính">
        {(
          [
            ['assistant', MessageSquare],
            ['library', BookOpen],
            ['practice', GraduationCap],
          ] as const
        ).map(([id, Icon]) => (
          <a
            href={'#/' + id}
            onClick={() => setNavOpen(false)}
            aria-current={page === id ? 'page' : undefined}
            className={page === id ? 'active' : ''}
            key={id}
          >
            <Icon size={18} />
            {navNames[id]}
          </a>
        ))}
      </nav>
      <div className="history">
        <div className="nav-label">
          <History size={13} /> Lịch sử hội thoại
        </div>
        {chats.filter((c) => c.turns.length).length ? (
          chats
            .filter((c) => c.turns.length)
            .map((c) => (
              <button
                className={active === c.id ? 'current' : ''}
                onClick={() => jump(c.id)}
                key={c.id}
              >
                <MessageSquare size={13} />
                <span>{c.turns[0].query.question}</span>
              </button>
            ))
        ) : (
          <small>Chưa có cuộc trò chuyện.</small>
        )}
      </div>
      <button
        className="settings-link"
        onClick={() => {
          showSettings(true)
          setNavOpen(false)
        }}
      >
        <Settings2 size={17} /> Cài đặt
      </button>
    </>
  )
  return (
    <div className="shell">
      <a
        href="#main"
        className="skip"
        onClick={(e) => {
          e.preventDefault()
          document.getElementById('main')?.focus()
        }}
      >
        Đến nội dung chính
      </a>
      {!mobile && <aside className="sidebar">{navigation}</aside>}
      <div className="work">
        <header className="topbar">
          {mobile && (
            <button className="icon" aria-label="Mở điều hướng" onClick={() => setNavOpen(true)}>
              <Menu size={20} />
            </button>
          )}
          <div className="crumb">
            <Scale size={17} />
            <span>Workspace</span>
            <ChevronRight size={13} />
            <strong>{navNames[page]}</strong>
          </div>
          <div className="top-actions">
            <button
              className="icon"
              aria-label={dark ? 'Bật giao diện sáng' : 'Bật giao diện tối'}
              onClick={() => setDark(!dark)}
            >
              {dark ? <Sun size={18} /> : <Moon size={18} />}
            </button>
            {page === 'assistant' && (compact || collapsed) && (
              <button
                className="quiet"
                onClick={() => (compact ? setDrawer(true) : collapse(false))}
              >
                <PanelRightOpen size={16} /> Căn cứ
              </button>
            )}
          </div>
        </header>
        <div className="columns">
          <main id="main" tabIndex={-1}>
            {page === 'assistant' && (
              <Assistant
                key={chat.id}
                chat={chat}
                mode={mode}
                k={k}
                onMode={setMode}
                onSettings={() => showSettings(true)}
                send={send}
                retry={(t) => void execute(t.query, t.id === latest?.id ? t.id : undefined)}
                onInspect={setInspect}
                onCite={(turn, id, quote) => {
                  select({ turn, id, quote })
                  if (compact) setDrawer(true)
                  else collapse(false)
                }}
              />
            )}
            {page === 'library' &&
              (catalogError ? (
                <Failure error={catalogError} retry={() => setAttempt((a) => a + 1)} />
              ) : catalog ? (
                <Library key={path[1] ?? 'root'} catalog={catalog} parts={path.slice(1)} />
              ) : (
                <Loading>Đang tải thư viện…</Loading>
              ))}
            <div hidden={page !== 'practice'}>
              <Practice openChunk={openChunk} />
            </div>
          </main>
          {page === 'assistant' && !compact && !collapsed && (
            <aside className="evidence-panel">{panel}</aside>
          )}
        </div>
        <footer>
          <span>
            <Bookmark size={12} /> RoadLawQA
          </span>
          <span>Không gian nghiên cứu luật giao thông</span>
        </footer>
      </div>
      {mobile && navOpen && (
        <Dialog title="Điều hướng" onClose={() => setNavOpen(false)}>
          <div className="mobile-nav">{navigation}</div>
        </Dialog>
      )}
      {compact && drawer && (
        <Dialog title="Căn cứ pháp lý" onClose={() => setDrawer(false)}>
          {panel}
        </Dialog>
      )}
      {inspect && <Inspector turn={inspect} onClose={() => setInspect(null)} />}
      {linkError && (
        <Dialog title="Mở căn cứ" onClose={() => setLinkError(null)}>
          <Failure error={linkError} />
        </Dialog>
      )}
      {settings && (
        <Dialog
          title="Cài đặt workspace"
          onClose={() => {
            showSettings(false)
            confirmClear(false)
          }}
        >
          <div className="settings-form">
            <label>
              Chế độ trả lời
              <select value={mode} onChange={(e) => setMode(e.target.value as Mode)}>
                {Object.entries(modeNames).map(([v, n]) => (
                  <option value={v} key={v}>
                    {n}
                  </option>
                ))}
              </select>
            </label>
            <p className="muted">
              Tra cứu trả về đoạn gốc. Hỏi đáp và trợ lý tác tử dùng model cấu hình trên máy chủ.
            </p>
            <label>
              Số căn cứ tối đa · {k}
              <input
                type="range"
                min={1}
                max={15}
                value={k}
                onChange={(e) => setK(Number(e.target.value))}
              />
            </label>
            <hr />
            <h3>Dữ liệu hội thoại</h3>
            <p className="muted">
              Hội thoại nằm trong bộ nhớ của tab và mất khi tải lại. Khi gửi câu hỏi, tối đa 8 tin
              nhắn gần nhất được chuyển tới máy chủ. Chế độ sinh có thể gửi nội dung tới Gemini.
            </p>
            {clear ? (
              <div className="row">
                <button className="danger" onClick={erase}>
                  <Check size={15} /> Xác nhận xóa
                </button>
                <button className="quiet" onClick={() => confirmClear(false)}>
                  Giữ lại
                </button>
              </div>
            ) : (
              <button className="quiet" onClick={() => confirmClear(true)}>
                <Trash2 size={14} /> Xóa tất cả hội thoại
              </button>
            )}
            <button
              className="primary"
              onClick={() => {
                showSettings(false)
                confirmClear(false)
              }}
            >
              Hoàn tất <ArrowRight size={15} />
            </button>
          </div>
        </Dialog>
      )}
    </div>
  )
}
