import { useState } from 'react'
import { ArrowLeft, ArrowRight, BookOpenCheck, Check, FileText, GraduationCap } from 'lucide-react'
import { api, type QuizItem } from './api'
import { Failure, Loading } from './ui'

export function Practice({ openChunk }: { openChunk: (id: string, version: string) => void }) {
  const [topic, setTopic] = useState(''),
    [count, setCount] = useState(3),
    [random, setRandom] = useState(false)
  const [busy, setBusy] = useState(false),
    [error, setError] = useState<Error | null>(null),
    [empty, setEmpty] = useState(false)
  const [items, setItems] = useState<QuizItem[]>([]),
    [answers, setAnswers] = useState<Record<number, string>>({}),
    [index, setIndex] = useState(0),
    [finished, finish] = useState(false)
  async function start() {
    if (busy || (!random && !topic.trim())) return
    setBusy(true)
    setError(null)
    setEmpty(false)
    try {
      const questions = await api.quiz(topic, count, random)
      setItems(questions)
      setAnswers({})
      setIndex(0)
      finish(false)
      setEmpty(!questions.length)
    } catch (e) {
      setError(e as Error)
    } finally {
      setBusy(false)
    }
  }
  const score = items.filter((q, i) => q.correct_answer === answers[i]).length
  const current = items[index],
    choice = answers[index]
  const feedback = (q: QuizItem) => (
    <div className="explain">
      <strong>Đáp án {q.correct_answer}</strong>
      <p>{q.explanation}</p>
      <button className="link" onClick={() => openChunk(q.chunk_id, q.corpus_version)}>
        <FileText size={14} />
        {q.citation}
      </button>
    </div>
  )
  return (
    <div className="page-body practice">
      <p className="kicker">
        <GraduationCap size={17} /> Kiến thức giao thông
      </p>
      <h1>Luyện tập</h1>
      {!items.length ? (
        <>
          <p className="muted">
            Tạo bài trắc nghiệm từ các căn cứ trong thư viện. Mỗi câu có đáp án, giải thích và nguồn
            để đọc lại.
          </p>
          <form
            className="surface quiz-form"
            onSubmit={(e) => {
              e.preventDefault()
              void start()
            }}
          >
            <h2>Tạo bài luyện tập</h2>
            <label>
              Chủ đề
              <input
                maxLength={2000}
                value={topic}
                disabled={random || busy}
                onChange={(e) => setTopic(e.target.value)}
                placeholder="Ví dụ: đèn tín hiệu giao thông"
              />
            </label>
            <label className="check">
              <input
                type="checkbox"
                checked={random}
                disabled={busy}
                onChange={(e) => setRandom(e.target.checked)}
              />{' '}
              Lấy căn cứ ngẫu nhiên từ thư viện
            </label>
            <label>
              Số câu hỏi
              <input
                type="number"
                min={1}
                max={20}
                value={count}
                disabled={busy}
                onChange={(e) => setCount(Number(e.target.value))}
              />
            </label>
            <button
              className="primary"
              disabled={busy || (!random && !topic.trim()) || count < 1 || count > 20}
            >
              <BookOpenCheck size={17} /> Tạo đề
            </button>
          </form>
          {busy && <Loading>Đang tạo và kiểm tra đề…</Loading>}
          {error && <Failure error={error} retry={() => void start()} />}{' '}
          {empty && <p role="status">Chưa tìm thấy căn cứ. Hãy đổi chủ đề hoặc chọn ngẫu nhiên.</p>}
        </>
      ) : finished ? (
        <div className="surface">
          <h2>Kết quả bài luyện tập</h2>
          <p className="score">
            {score} / {items.length}
          </p>
          <p>Số câu trả lời đúng</p>
          {items.map((q, i) => (
            <details key={q.question}>
              <summary>
                Câu {i + 1} · {answers[i] === q.correct_answer ? 'Đúng' : 'Chưa đúng'}
              </summary>
              <p>{q.question}</p>
              <p>
                Bạn chọn {answers[i]} · {q.options[answers[i]]}
              </p>
              {feedback(q)}
            </details>
          ))}
          <button className="primary" onClick={() => setItems([])}>
            Tạo bài mới
          </button>
        </div>
      ) : (
        <div className="surface">
          <div className="row spread">
            <strong>
              Câu {index + 1} / {items.length}
            </strong>
            <small>Đã làm {Object.keys(answers).length} câu</small>
          </div>
          <progress value={Object.keys(answers).length} max={items.length} />
          <h2>{current.question}</h2>
          <div className="options">
            {Object.entries(current.options).map(([key, value]) => (
              <button
                key={key}
                disabled={!!choice}
                className={
                  choice
                    ? key === current.correct_answer
                      ? 'correct'
                      : key === choice
                        ? 'incorrect'
                        : ''
                    : ''
                }
                onClick={() => setAnswers({ ...answers, [index]: key })}
              >
                <b>{key}</b>
                {value}
                {choice && key === current.correct_answer && <Check size={17} />}
              </button>
            ))}
          </div>
          {choice && feedback(current)}
          <div className="row spread">
            <button className="quiet" disabled={!index} onClick={() => setIndex(index - 1)}>
              <ArrowLeft size={15} /> Trước
            </button>
            <button
              className="primary"
              disabled={!choice}
              onClick={() => (index + 1 === items.length ? finish(true) : setIndex(index + 1))}
            >
              {index + 1 === items.length ? 'Xem kết quả' : 'Câu tiếp'} <ArrowRight size={15} />
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
