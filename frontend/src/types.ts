export type TaskStatus = 'pending' | 'in_progress' | 'done'

export type Task = {
  id: number
  title: string
  status: TaskStatus
}

export type Summary = Record<TaskStatus, number>

export type StatusFilter = 'all' | TaskStatus