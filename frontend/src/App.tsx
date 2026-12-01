import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

import { createTask, getSummary, getTasks, updateTaskStatus } from './api'
import type { StatusFilter, Summary, Task, TaskStatus } from './types'

const statusLabels: Record<TaskStatus, string> = {
  pending: 'Pending',
  in_progress: 'In progress',
  done: 'Done',
}

type DashboardData = {
  filter: StatusFilter
  tasks: Task[]
  summary: Summary
}

type DashboardState =
  | { kind: 'loading' | 'error'; data: DashboardData | null }
  | { kind: 'success'; data: DashboardData }

function SummaryTotals({ summary }: { summary: Summary }) {
  const total = summary.pending + summary.in_progress + summary.done

  return (
    <section aria-labelledby="summary-heading">
      <h2 id="summary-heading">All tasks</h2>
      <p>Total tasks: {total}</p>
      <ul className="totals">
        {(Object.keys(statusLabels) as TaskStatus[]).map((status) => (
          <li key={status}>
            <strong>{summary[status]}</strong>
            <span>{statusLabels[status]}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}

function StatusSelector({
  value,
  onChange,
}: {
  value: StatusFilter
  onChange: (value: StatusFilter) => void
}) {
  return (
    <div className="filter">
      <label htmlFor="status-filter">Show tasks</label>
      <select
        id="status-filter"
        value={value}
        onChange={(event) => onChange(event.target.value as StatusFilter)}
      >
        <option value="all">All statuses</option>
        <option value="pending">Pending</option>
        <option value="in_progress">In progress</option>
        <option value="done">Done</option>
      </select>
    </div>
  )
}

function CreateTaskForm({
  busy,
  onCreate,
}: {
  busy: boolean
  onCreate: (title: string) => Promise<boolean>
}) {
  const [title, setTitle] = useState('')
  const [validationError, setValidationError] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()

    const cleaned = title.trim()
    if (!cleaned) {
      setValidationError('Enter a task title.')
      return
    }

    setValidationError('')
    const created = await onCreate(cleaned)
    if (created) {
      setTitle('')
    }
  }

  return (
    <section aria-labelledby="create-heading">
      <h2 id="create-heading">Create a task</h2>
      <form onSubmit={handleSubmit}>
        <label htmlFor="task-title">Task title</label>
        <input
          id="task-title"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          disabled={busy}
        />
        <button type="submit" disabled={busy}>
          {busy ? 'Saving…' : 'Create task'}
        </button>
      </form>
      {validationError && <p role="alert">{validationError}</p>}
    </section>
  )
}

function TaskList({
  tasks,
  busy,
  onStatusChange,
}: {
  tasks: Task[]
  busy: boolean
  onStatusChange: (taskId: number, status: TaskStatus) => void
}) {
  if (tasks.length === 0) {
    return <p>No tasks match this filter.</p>
  }

  return (
    <ul className="task-list">
      {tasks.map((task) => (
        <li key={task.id}>
          <span>{task.title}</span>
          <label>
            Status for {task.title}{' '}
            <select
              value={task.status}
              disabled={busy}
              onChange={(event) =>
                onStatusChange(task.id, event.target.value as TaskStatus)
              }
            >
              {(Object.keys(statusLabels) as TaskStatus[]).map((status) => (
                <option key={status} value={status}>
                  {statusLabels[status]}
                </option>
              ))}
            </select>
          </label>
        </li>
      ))}
    </ul>
  )
}

function App() {
  const [filter, setFilter] = useState<StatusFilter>('all')
  const [dashboard, setDashboard] = useState<DashboardState>({
    kind: 'loading',
    data: null,
  })
  const [refresh, setRefresh] = useState(0)
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState('')
  const [createdTitle, setCreatedTitle] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()

    async function loadDashboard() {
      try {
        const [tasks, summary] = await Promise.all([
          getTasks(filter, controller.signal),
          getSummary(controller.signal),
        ])

        if (!controller.signal.aborted) {
          setDashboard({ kind: 'success', data: { filter, tasks, summary } })
        }
      } catch {
        if (!controller.signal.aborted) {
          setDashboard((current) => ({ kind: 'error', data: current.data }))
        }
      }
    }

    void loadDashboard()
    return () => controller.abort()
  }, [filter, refresh])

  function markDashboardLoading() {
    setDashboard((current) => ({ kind: 'loading', data: current.data }))
  }

  function changeFilter(nextFilter: StatusFilter) {
    if (nextFilter === filter) return

    markDashboardLoading()
    setFilter(nextFilter)
  }

  function refreshDashboard() {
    markDashboardLoading()
    setRefresh((current) => current + 1)
  }

  async function handleCreate(title: string): Promise<boolean> {
    setBusy(true)
    setActionError('')
    setCreatedTitle(null)

    try {
      const task = await createTask(title)
      setCreatedTitle(task.title)
      refreshDashboard()
      return true
    } catch {
      setActionError('Could not create the task. Please try again.')
      return false
    } finally {
      setBusy(false)
    }
  }

  async function handleStatusChange(taskId: number, status: TaskStatus) {
    setBusy(true)
    setActionError('')

    try {
      await updateTaskStatus(taskId, status)
      refreshDashboard()
    } catch {
      setActionError('Could not update the task. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main>
      <header>
        <p className="eyebrow">Stationery business</p>
        <h1>Workflow tracker</h1>
        <p>Keep an eye on current work.</p>
      </header>

      <CreateTaskForm busy={busy} onCreate={handleCreate} />
      {createdTitle !== null && <p role="status">Created “{createdTitle}”.</p>}
      {actionError && <p role="alert">{actionError}</p>}

      <StatusSelector value={filter} onChange={changeFilter} />

      {dashboard.kind === 'loading' && (
        <p role="status">
          {dashboard.data ? 'Refreshing dashboard…' : 'Loading tasks…'}
        </p>
      )}

      {dashboard.kind === 'error' && (
        <div>
          <p role="alert">
            {dashboard.data
              ? 'Could not refresh the dashboard. The tasks and totals shown may be out of date.'
              : 'Could not load the dashboard. Check that the API is running.'}
          </p>
          <p>
            {createdTitle !== null
              ? 'Retry reloads the dashboard without creating the task again.'
              : 'Retry reloads the dashboard.'}
          </p>
          <button type="button" onClick={refreshDashboard}>
            Retry
          </button>
        </div>
      )}

      {dashboard.data && (
        <>
          <SummaryTotals summary={dashboard.data.summary} />
          <section aria-labelledby="tasks-heading">
            <h2 id="tasks-heading">Tasks</h2>
            {dashboard.data.filter !== filter && (
              <p>
                Showing the last loaded filter:{' '}
                {dashboard.data.filter === 'all'
                  ? 'All statuses'
                  : statusLabels[dashboard.data.filter]}.
              </p>
            )}
            <TaskList
              tasks={dashboard.data.tasks}
              busy={busy || dashboard.kind !== 'success'}
              onStatusChange={(taskId, status) => {
                void handleStatusChange(taskId, status)
              }}
            />
          </section>
        </>
      )}
    </main>
  )
}

export default App
