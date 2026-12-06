import { useEffect, useState } from 'react'
import { getReport } from '../api/reports'
import type { Period, Report } from '../api/reports'

function todayInJst() {
  return new Date(Date.now() + 9 * 3_600_000).toISOString().slice(0, 10)
}

function duration(seconds: number) {
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor(seconds / 60) % 60
  return `${hours}h ${minutes}m ${seconds % 60}s`
}

export default function ReportsPage() {
  const [period, setPeriod] = useState<Period>('day')
  const [date, setDate] = useState(todayInJst)
  const [result, setResult] = useState<{ period: Period; date: string; report: Report | null }>()

  useEffect(() => {
    if (!date) return
    const controller = new AbortController()
    getReport(period, date, controller.signal).then(
      (report) => {
        if (!controller.signal.aborted) setResult({ period, date, report })
      },
      () => {
        if (!controller.signal.aborted) setResult({ period, date, report: null })
      },
    )
    return () => controller.abort()
  }, [period, date])

  const current = result?.period === period && result.date === date ? result : undefined
  const report = current?.report
  return (
    <div className="max-w-4xl mx-auto pb-20 lg:pb-0">
      <h1 className="text-2xl font-bold text-gray-900 mb-6">Reports</h1>
      <div className="flex flex-wrap gap-3 mb-5">
        <label className="text-sm font-medium">
          Period
          <select
            value={period}
            onChange={(e) => { setResult(undefined); setPeriod(e.target.value as Period) }}
            className="block mt-1 border border-gray-300 rounded-lg px-3 py-2 bg-white"
          >
            <option value="day">Daily</option>
            <option value="week">Weekly (Monday–Sunday)</option>
          </select>
        </label>
        <label className="text-sm font-medium">
          Date (JST)
          <input
            type="date"
            value={date}
            onChange={(e) => { setResult(undefined); setDate(e.target.value) }}
            className="block mt-1 border border-gray-300 rounded-lg px-3 py-2 bg-white"
          />
        </label>
      </div>
      {!date && <p role="status">Choose a report date.</p>}
      {date && !current && <p role="status">Loading report…</p>}
      {current && !report && <p role="alert">Couldn’t load the report.</p>}
      {report && (
        <section className="p-4 bg-white border border-gray-200 rounded-xl">
          <h2 className="text-lg font-semibold mb-2">
            {report.start_date}{report.period === 'week' && ` – ${report.days[report.days.length - 1].date}`}
          </h2>
          <p className="mb-4">{report.completed_count} completed · {duration(report.total_seconds)} logged</p>
          <table className="w-full text-sm text-left">
            <thead>
              <tr className="border-b">
                <th scope="col">Date</th>
                <th scope="col">Completed</th>
                <th scope="col">Time logged</th>
              </tr>
            </thead>
            <tbody>
              {report.days.map((day) => (
                <tr key={day.date} className="border-b last:border-0">
                  <th scope="row" className="py-2 font-medium">{day.date}</th>
                  <td>{day.completed_count}</td>
                  <td>{duration(day.total_seconds)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  )
}
