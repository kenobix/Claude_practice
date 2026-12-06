import client from './client'

export type Period = 'day' | 'week'

interface DailyTotals {
  date: string
  completed_count: number
  total_seconds: number
}

export interface Report {
  period: Period
  time_zone: string
  start_date: string
  end_date_exclusive: string
  completed_count: number
  total_seconds: number
  days: DailyTotals[]
}

export async function getReport(period: Period, date: string, signal: AbortSignal): Promise<Report> {
  const res = await client.get<Report>('/api/reports', { params: { period, date }, signal })
  return res.data
}
