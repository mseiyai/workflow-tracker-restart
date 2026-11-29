import { useEffect, useState } from 'react'

import { getSummary, getTasks } from './api'
import type { StatusFilter, Summary, Task, TaskStatus } from './types'

const statusLabels: Record<TaskStatus, string> = {
  pending: 'Pending',
  in_progress: 'In progress',
  done: 'Done',
}

type DashboardData = {
  tasks: Task[]
  summary: Summary
}

type DashboardState =
  | { kind: 'loading' }
  | { kind: 'error'; message: string }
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

function TaskList({ tasks }: { tasks: Task[] }) {
  if (tasks.length === 0) {
    return <p>No tasks match this filter.</p>
  }

  return (
    <ul className="task-list">
      {tasks.map((task) => (
        <li key={task.id}>
          <span>{task.title}</span>
          <span className="status">{statusLabels[task.status]}</span>
        </li>
      ))}
    </ul>
  )
}

function App() {
  const [filter, setFilter] = useState<StatusFilter>('all')
  const [dashboard, setDashboard] = useState<DashboardState>({
    kind: 'loading',
  })

  useEffect(() => {
    const controller = new AbortController()

    async function loadDashboard() {
      setDashboard({ kind: 'loading' })

      try {
        const [tasks, summary] = await Promise.all([
          getTasks(filter, controller.signal),
          getSummary(controller.signal),
        ])

        if (!controller.signal.aborted) {
          setDashboard({ kind: 'success', data: { tasks, summary } })
        }
      } catch {
        if (!controller.signal.aborted) {
          setDashboard({
            kind: 'error',
            message: 'Could not load the dashboard. Check that the API is running.',
          })
        }
      }
    }

    void loadDashboard()

    return () => controller.abort()
  }, [filter])

  return (
    <main>
      <header>
        <p className="eyebrow">Stationery business</p>
        <h1>Workflow tracker</h1>
        <p>Keep an eye on current work.</p>
      </header>

      <StatusSelector value={filter} onChange={setFilter} />

      {dashboard.kind === 'loading' && <p role="status">Loading tasks…</p>}

      {dashboard.kind === 'error' && (
        <p role="alert">{dashboard.message}</p>
      )}

      {dashboard.kind === 'success' && (
        <>
          <SummaryTotals summary={dashboard.data.summary} />
          <section aria-labelledby="tasks-heading">
            <h2 id="tasks-heading">Tasks</h2>
            <TaskList tasks={dashboard.data.tasks} />
          </section>
        </>
      )}
    </main>
  )
}

export default App