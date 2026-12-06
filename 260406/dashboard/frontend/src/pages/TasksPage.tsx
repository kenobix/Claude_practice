import { useEffect, useState } from 'react'
import { getTasks, getTaskLabels, createTask, updateTask } from '../api/tasks'
import TaskCard from '../components/TaskCard'
import type { Task, Priority } from '../types'

const STATUS_OPTIONS = ['', 'todo', 'in_progress', 'done'] as const
const PRIORITY_OPTIONS = ['', 'high', 'medium', 'low'] as const

interface NewTaskForm {
  title: string
  description: string
  label: string
  priority: Priority
  due_date: string
}

const defaultForm: NewTaskForm = {
  title: '',
  description: '',
  label: '',
  priority: 'medium',
  due_date: '',
}

export default function TasksPage() {
  const [tasks, setTasks] = useState<Task[]>([])
  const [filterStatus, setFilterStatus] = useState('')
  const [filterPriority, setFilterPriority] = useState('')
  const [query, setQuery] = useState('')
  const [label, setLabel] = useState('')
  const [labels, setLabels] = useState<string[]>([])
  const [revision, setRevision] = useState(0)
  const [latestCreatedId, setLatestCreatedId] = useState<number>()
  const [error, setError] = useState('')
  const [labelError, setLabelError] = useState(false)
  const [loading, setLoading] = useState(true)
  const [showModal, setShowModal] = useState(false)
  const [form, setForm] = useState<NewTaskForm>(defaultForm)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setError('')
    getTasks({ status: filterStatus, priority: filterPriority, q: query, label }, controller.signal)
      .then((rows) => {
        if (!controller.signal.aborted) setTasks(rows)
      })
      .catch(() => {
        if (!controller.signal.aborted) setError('Couldn’t load tasks.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [filterStatus, filterPriority, query, label, revision])

  useEffect(() => {
    const controller = new AbortController()
    getTaskLabels(controller.signal).then(
      (options) => {
        if (controller.signal.aborted) return
        setLabels(options)
        setLabelError(false)
        setLabel((selected) => {
          const key = selected.normalize('NFKC').toLowerCase()
          return options.find((option) => option.normalize('NFKC').toLowerCase() === key) ?? ''
        })
      },
      () => {
        if (!controller.signal.aborted) setLabelError(true)
      },
    )
    return () => controller.abort()
  }, [revision])

  const handleStatusToggle = async (updated: Task) => {
    try {
      await updateTask(updated.id, { status: updated.status })
      setRevision((value) => value + 1)
    } catch {
      alert('Failed to update task')
    }
  }

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!form.title.trim()) return
    setSaving(true)
    try {
      const created = await createTask({
        title: form.title.trim(),
        description: form.description.trim(),
        label: form.label.trim() || null,
        priority: form.priority,
        due_date: form.due_date || null,
        status: 'todo',
      })
      setLatestCreatedId(created.id)
      setRevision((value) => value + 1)
      setForm(defaultForm)
      setShowModal(false)
    } catch {
      alert('Failed to create task')
    } finally {
      setSaving(false)
    }
  }

  const newest = tasks.find((task) => task.id === latestCreatedId)
  const visibleTasks = newest ? [newest, ...tasks.filter((task) => task !== newest)] : tasks

  return (
    <div className="max-w-4xl mx-auto pb-20 lg:pb-0">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Tasks</h1>
        <button
          onClick={() => setShowModal(true)}
          className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-indigo-700 transition-colors"
        >
          + New Task
        </button>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap gap-3 mb-5">
        <input
          type="search"
          aria-label="Search tasks"
          placeholder="Search tasks"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="min-w-0 max-w-full text-sm border border-gray-300 rounded-lg px-3 py-2 bg-white"
        />
        <select
          aria-label="Filter by tag"
          value={label}
          onChange={(e) => setLabel(e.target.value)}
          className="min-w-0 max-w-full text-sm border border-gray-300 rounded-lg px-3 py-2 bg-white"
        >
          <option value="">All tags</option>
          {labels.map((value) => <option key={value} value={value}>{value}</option>)}
        </select>
        <select
          aria-label="Filter by status"
          value={filterStatus}
          onChange={(e) => setFilterStatus(e.target.value)}
          className="text-sm border border-gray-300 rounded-lg px-3 py-2 bg-white focus:outline-none focus:ring-2 focus:ring-indigo-400"
        >
          {STATUS_OPTIONS.map((s) => (
            <option key={s} value={s}>{s === '' ? 'All Statuses' : s.replace('_', ' ')}</option>
          ))}
        </select>
        <select
          aria-label="Filter by priority"
          value={filterPriority}
          onChange={(e) => setFilterPriority(e.target.value)}
          className="text-sm border border-gray-300 rounded-lg px-3 py-2 bg-white focus:outline-none focus:ring-2 focus:ring-indigo-400"
        >
          {PRIORITY_OPTIONS.map((p) => (
            <option key={p} value={p}>{p === '' ? 'All Priorities' : p}</option>
          ))}
        </select>
      </div>

      {labelError && <p role="alert">Couldn’t load tags.</p>}
      {error ? <p role="alert">{error}</p> : loading ? (
        <div className="text-center text-gray-400 py-16">Loading...</div>
      ) : tasks.length === 0 ? (
        <div className="text-center text-gray-400 py-16 bg-white rounded-xl border border-gray-200">
          No tasks found
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {visibleTasks.map((task) => (
            <TaskCard
              key={task.id}
              task={task}
              onStatusToggle={handleStatusToggle}
            />
          ))}
        </div>
      )}

      {/* New Task Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-50 p-4">
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-md">
            <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200">
              <h2 className="text-lg font-semibold text-gray-900">New Task</h2>
              <button onClick={() => setShowModal(false)} className="text-gray-400 hover:text-gray-600 text-xl">✕</button>
            </div>
            <form onSubmit={handleCreate} className="p-6 space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Title *</label>
                <input
                  type="text"
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-400"
                  required
                  autoFocus
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Label</label>
                <input
                  type="text"
                  value={form.label}
                  onChange={(e) => setForm({ ...form, label: e.target.value })}
                  placeholder="e.g. Work, Personal, Side Project..."
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-400"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Memo</label>
                <textarea
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-400 resize-none"
                  rows={3}
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Priority</label>
                  <select
                    value={form.priority}
                    onChange={(e) => setForm({ ...form, priority: e.target.value as Priority })}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-400"
                  >
                    <option value="high">High</option>
                    <option value="medium">Medium</option>
                    <option value="low">Low</option>
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Due Date</label>
                  <input
                    type="date"
                    value={form.due_date}
                    onChange={(e) => setForm({ ...form, due_date: e.target.value })}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-400"
                  />
                </div>
              </div>
              <div className="flex justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="px-4 py-2 text-sm text-gray-600 hover:text-gray-900"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="bg-indigo-600 text-white px-5 py-2 rounded-lg text-sm font-semibold hover:bg-indigo-700 disabled:opacity-50 transition-colors"
                >
                  {saving ? 'Creating...' : 'Create'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
