import { and, eq, sql } from 'drizzle-orm';
import { Hono } from 'hono';
import db from '../db/index.js';
import { tasks, time_logs } from '../db/schema.js';

const router = new Hono();
const DAY_MS = 86_400_000;
const JST_MS = 9 * 3_600_000;

function dateInJst(instant: number): string {
  return new Date(instant + JST_MS).toISOString().split('T')[0];
}

function reportPeriod(date: string, period: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || date < '0001-01-01') {
    return null;
  }
  const midnight = Date.parse(date + 'T00:00:00+09:00');
  if (!Number.isFinite(midnight) || dateInJst(midnight) !== date) return null;
  const weekday = new Date(midnight + JST_MS).getUTCDay();
  const count = period === 'week' ? 7 : 1;
  const start = midnight - (period === 'week' ? (weekday + 6) % 7 * DAY_MS : 0);
  const end = start + count * DAY_MS;
  if (dateInJst(end).length !== 10) return null;
  return { start, end, count };
}

function storedInstant(value: string): number {
  // SQLite interprets timestamp values without an offset as UTC.
  const iso = value.replace(' ', 'T');
  return Date.parse(/(?:Z|[+-]\d{2}:\d{2})$/i.test(iso) ? iso : iso + 'Z');
}

// GET /api/reports?period=day|week&date=YYYY-MM-DD
router.get('/', (c) => {
  const period = c.req.query('period') ?? 'day';
  const date = c.req.query('date') ?? dateInJst(Date.now());
  if (period !== 'day' && period !== 'week') {
    return c.json({ error: 'period must be day or week' }, 400);
  }
  const span = reportPeriod(date, period);
  if (!span) return c.json({ error: 'date must be a valid YYYY-MM-DD date' }, 400);

  const startISO = new Date(span.start).toISOString();
  const endISO = new Date(span.end).toISOString();
  const report = db.transaction((tx) => {
    // julianday compares instants even when existing rows include different UTC offsets.
    const completions = tx.select({ completed_at: tasks.completed_at }).from(tasks).where(and(
      eq(tasks.status, 'done'),
      sql`julianday(${tasks.completed_at}) >= julianday(${startISO})`,
      sql`julianday(${tasks.completed_at}) < julianday(${endISO})`,
    )).all();
    const logs = tx.select({
      started_at: time_logs.started_at,
      stopped_at: time_logs.stopped_at,
      duration_seconds: time_logs.duration_seconds,
    }).from(time_logs).where(and(
      sql`julianday(${time_logs.started_at}) < julianday(${endISO})`,
      sql`julianday(${time_logs.stopped_at}) > julianday(${startISO})`,
    )).all();

    const days = Array.from({ length: span.count }, (_, index) => ({
      date: dateInJst(span.start + index * DAY_MS),
      completed_count: 0,
      total_seconds: 0,
    }));
    for (const completion of completions) {
      const day = Math.floor((storedInstant(completion.completed_at ?? '') - span.start) / DAY_MS);
      if (days[day]) days[day].completed_count++;
    }

    for (const log of logs) {
      const start = storedInstant(log.started_at);
      const end = storedInstant(log.stopped_at ?? '');
      const duration = log.duration_seconds;
      if (!Number.isFinite(start) || !Number.isFinite(end) || end <= start ||
          duration === null || !Number.isSafeInteger(duration) || duration < 0) continue;
      const allocatedUntil = (boundary: number) => {
        if (boundary <= start) return 0;
        if (boundary >= end) return duration;
        return Number(BigInt(duration) * BigInt(boundary - start) / BigInt(end - start));
      };
      // Differences of cumulative integer allocations conserve the saved duration.
      for (const [index, day] of days.entries()) {
        const boundary = span.start + index * DAY_MS;
        day.total_seconds += allocatedUntil(boundary + DAY_MS) - allocatedUntil(boundary);
      }
    }
    return days;
  });

  return c.json({
    period,
    time_zone: 'Asia/Tokyo',
    start_date: dateInJst(span.start),
    end_date_exclusive: dateInJst(span.end),
    completed_count: report.reduce((sum, day) => sum + day.completed_count, 0),
    total_seconds: report.reduce((sum, day) => sum + day.total_seconds, 0),
    days: report,
  });
});

export default router;
