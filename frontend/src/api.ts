import type { StatusFilter, Summary, Task } from './types'

async function getJson<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(path, { signal })

  if (!response.ok) {
    throw new Error(`Request failed with status ${response.status}`)
  }

  return (await response.json()) as T
}

export function getTasks(
  filter: StatusFilter,
  signal: AbortSignal,
): Promise<Task[]> {
  const query = filter === 'all' ? '' : `?status=${encodeURIComponent(filter)}`
  return getJson<Task[]>(`/api/tasks${query}`, signal)
}

export function getSummary(signal: AbortSignal): Promise<Summary> {
  return getJson<Summary>('/api/summary', signal)
}

async function sendJson<T>(
  path: string,
  method: 'POST' | 'PATCH',
  body: object,
): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })

  if (!response.ok) {
    throw new Error(`Request failed with status ${response.status}`)
  }

  return (await response.json()) as T
}

export function createTask(title: string): Promise<Task> {
  return sendJson<Task>('/api/tasks', 'POST', { title })
}

export function updateTaskStatus(
  taskId: number,
  status: Task['status'],
): Promise<Task> {
  return sendJson<Task>(`/api/tasks/${taskId}`, 'PATCH', { status })
}