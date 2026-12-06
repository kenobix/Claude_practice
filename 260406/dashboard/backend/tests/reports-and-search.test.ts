import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import { Hono } from 'hono';
import { eq } from 'drizzle-orm';

process.env.DB_PATH = ':memory:';
const { default: db } = await import('../src/db/index.js');
const { projects, tasks, time_logs } = await import('../src/db/schema.js');
const { default: reports } = await import('../src/routes/reports.js');
const { default: taskRoutes } = await import('../src/routes/tasks.js');
const { default: timeLogRoutes } = await import('../src/routes/timelogs.js');
const app = new Hono().route('/api/reports', reports).route('/api/tasks', taskRoutes)
  .route('/api/timelogs', timeLogRoutes);

async function get(path: string) {
  const response = await app.request(path);
  assert.equal(response.status, 200);
  return response.json();
}

async function send(path: string, method: 'POST' | 'PUT', data = {}, status = 200) {
  const response = await app.request(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  });
  assert.equal(response.status, status);
  return response.json();
}

const created = '2026-12-01T02:00:00.000Z';

test('JST reports use half-open dates, Monday weeks, and consistent seconds', async () => {
  const before = await get('/api/reports?date=2026-12-07');
  assert.deepEqual(before.days, [{ date: '2026-12-07', completed_count: 0, total_seconds: 0 }]);
  assert.equal(before.time_zone, 'Asia/Tokyo');
  for (const query of ['date=2026-02-29', 'date=2026-04-31', 'date=26-12-07', 'period=month', 'date=']) {
    assert.equal((await app.request('/api/reports?' + query)).status, 400, query);
  }
  assert.equal((await get('/api/reports?date=2024-02-29')).days.length, 1);

  const base = { status: 'done' as const, created_at: created, updated_at: created };
  const [item] = db.insert(tasks).values([
    { ...base, title: 'Sunday finish', completed_at: '2026-12-06T14:59:59.999Z' },
    { ...base, title: 'Monday finish', completed_at: '2026-12-06T15:00:00.000Z' },
    { ...base, title: 'Finish with offset', completed_at: '2026-12-08T00:00:00+09:00' },
    { ...base, title: 'Next week finish', completed_at: '2026-12-14T00:00:00+09:00' },
    { ...base, title: 'Reopened', status: 'todo', completed_at: '2026-12-08T08:00:00+09:00' },
  ]).returning().all();
  db.insert(time_logs).values([
    { task_id: item.id, started_at: '2026-12-06T14:59:55.000Z', stopped_at: '2026-12-07T00:00:05+09:00', duration_seconds: 9 },
    { task_id: item.id, started_at: '2026-12-07 14:59:59.500', stopped_at: '2026-12-07T15:00:01.500Z', duration_seconds: 2 },
    { task_id: item.id, started_at: '2026-12-08T00:10:00+09:00', stopped_at: '2026-12-08T00:11:00+09:00', duration_seconds: 60 },
    { task_id: item.id, started_at: '2026-12-08T00:00:00+09:00' },
    { task_id: item.id, started_at: '2026-12-14T00:00:00+09:00', stopped_at: '2026-12-14T00:00:07+09:00', duration_seconds: 7 },
  ]).run();

  const sunday = await get('/api/reports?date=2026-12-06');
  const monday = await get('/api/reports?date=2026-12-07');
  const tuesday = await get('/api/reports?date=2026-12-08');
  assert.deepEqual([sunday, monday, tuesday].map((v) => [v.completed_count, v.total_seconds]),
    [[1, 4], [1, 5], [1, 62]]);
  const week = await get('/api/reports?period=week&date=2026-12-13');
  assert.deepEqual([week.start_date, week.end_date_exclusive], ['2026-12-07', '2026-12-14']);
  assert.equal(week.days.length, 7);
  assert.equal(week.completed_count, 2);
  assert.equal(week.total_seconds, 67);
  assert.equal(week.total_seconds, week.days.reduce((sum: number, day: { total_seconds: number }) => sum + day.total_seconds, 0));
  const newYear = await get('/api/reports?period=week&date=2027-01-01');
  assert.deepEqual([newYear.days[0].date, newYear.days[6].date], ['2026-12-28', '2027-01-03']);

  const currentDate = new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10);
  assert.equal((await get('/api/reports')).start_date, currentDate);
  db.delete(time_logs).run();
  db.delete(tasks).run();
});

test('text and label combine with existing filters and current mutations', async () => {
  const [project] = db.insert(projects).values({ name: 'Synthetic', created_at: created, updated_at: created }).returning().all();
  const wanted = await send('/api/tasks', 'POST', {
    title: 'ＡＸ-100 調査', description: 'logs 50%_done', label: ' Work, Internal ',
    project_id: project.id, priority: 'high',
  }, 201);
  const other = await send('/api/tasks', 'POST', {
    title: 'AX-100 調査', description: 'logs 50X_done', label: 'work, internal', priority: 'low',
  }, 201);
  await send('/api/tasks', 'POST', { title: 'Independent task' }, 201);

  assert.deepEqual(await get('/api/tasks/labels'), ['Work, Internal']);
  const query = new URLSearchParams({
    q: ' ax-100   50%_ ', label: 'WORK, INTERNAL', status: 'todo', priority: 'high',
    project_id: String(project.id),
  });
  const path = '/api/tasks?' + query;
  assert.deepEqual((await get(path)).map((task: { id: number }) => task.id), [wanted.id]);
  assert.deepEqual(await get('/api/tasks?label=work'), []);
  assert.deepEqual(await get('/api/tasks?q=AX-100+missing'), []);
  assert.equal((await get('/api/tasks?q=+++')).length, 3);
  assert.equal((await get('/api/tasks?status=todo&priority=low'))[0].id, other.id);

  await send(`/api/tasks/${wanted.id}/timer/start`, 'POST', {}, 201);
  assert.deepEqual(await get(path), []);
  const stop = await send(`/api/tasks/${wanted.id}/timer/stop`, 'POST');
  assert.equal(stop.log.task_id, wanted.id);
  assert.ok(stop.duration_seconds >= 0);
  assert.deepEqual(await get('/api/timelogs?task_id=' + wanted.id), [stop.log]);
  await send(`/api/tasks/${wanted.id}`, 'PUT', { status: 'done' });
  assert.equal((await get('/api/reports')).completed_count, 1);
  await send(`/api/tasks/${wanted.id}`, 'PUT', { status: 'todo', label: 'Personal' });
  assert.equal((await get('/api/reports')).completed_count, 0);
  assert.deepEqual(await get('/api/tasks?label=personal'), [(await db.select().from(tasks).where(eq(tasks.id, wanted.id)).get())]);
});
