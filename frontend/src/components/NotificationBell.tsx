import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { errorMessage } from '../api/client'
import { qk } from '../api/keys'
import { listNotifications, markAllNotificationsRead } from '../api/notifications'
import { updateReminder } from '../api/reminders'
import type { AppNotification } from '../api/types'
import { formatLocal } from '../lib/datetime'
import { listenEscape } from '../lib/escapeClose'
import {
  badgeLabel,
  formatWhen,
  notificationHref,
  notificationRelative,
  unreadCount,
} from '../lib/reminders'
import { IconBell } from './icons'

/**
 * The bell beside the avatar. A notification is a delivered reminder (the sweep
 * marks it sent every minute); the badge counts the unread ones. The dropdown opens
 * upward, since the bell sits at the bottom of the sidebar.
 *
 * Render it inside a `relative` row: the dropdown positions against that row.
 *
 * `linkTo` is the sidebar's own link builder, so opening an event or task keeps the
 * calendar behind the panel on the week or month the user was looking at.
 */
export function NotificationBell({ linkTo }: { linkTo: (to: string) => string }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const anchorRef = useRef<HTMLDivElement>(null)
  // "in 15 min" goes stale while the dropdown sits open; tick it.
  const [now, setNow] = useState(() => new Date())

  const query = useQuery({
    queryKey: qk.notifications,
    queryFn: listNotifications,
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
  })
  const invalidate = () => queryClient.invalidateQueries({ queryKey: qk.notifications })
  const markRead = useMutation({
    mutationFn: (id: number) => updateReminder(id, { read: true }),
    onSuccess: invalidate,
  })
  const dismiss = useMutation({
    mutationFn: (id: number) => updateReminder(id, { dismissed_at: formatLocal(new Date()) }),
    onSuccess: invalidate,
  })
  const readAll = useMutation({ mutationFn: markAllNotificationsRead, onSuccess: invalidate })

  const close = useCallback(() => setOpen(false), [])

  useEffect(() => {
    if (!open) return
    setNow(new Date())
    const tick = window.setInterval(() => setNow(new Date()), 30_000)
    const onDown = (e: MouseEvent) => {
      if (!anchorRef.current?.contains(e.target as Node)) close()
    }
    document.addEventListener('mousedown', onDown)
    // On `document`, so Escape closes only this and not the overlay behind it.
    const offEscape = listenEscape(document, close)
    return () => {
      window.clearInterval(tick)
      document.removeEventListener('mousedown', onDown)
      offEscape()
    }
  }, [open, close])

  const items = query.data ?? []
  const unread = unreadCount(items)
  const badge = badgeLabel(unread)

  const openItem = (n: AppNotification) => {
    if (n.read_at === null) markRead.mutate(n.id)
    close()
    navigate(linkTo(notificationHref(n)))
  }

  const failure = markRead.error ?? dismiss.error ?? readAll.error

  return (
    // Deliberately not `relative`: the panel positions against the caller's row
    // (see CalendarSidebar), which is wider than the bell.
    <div ref={anchorRef} className="shrink-0">
      <button
        type="button"
        aria-label={unread > 0 ? `Notifications, ${unread} unread` : 'Notifications'}
        aria-haspopup="true"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className={`relative flex h-8 w-8 items-center justify-center rounded-full text-ink-muted transition-colors hover:bg-[var(--pale)]/50 hover:text-ink ${
          open ? 'bg-[var(--pale)] text-ink' : ''
        }`}
      >
        <IconBell />
        {badge && (
          <span
            aria-hidden
            className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full px-1 text-[10px] font-bold leading-none text-white"
            style={{ background: 'var(--over)' }}
          >
            {badge}
          </span>
        )}
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Notifications"
          // Opens upward from the sidebar's bottom edge and spans exactly the row:
          // anything wider pokes past the sidebar, where an open overlay panel
          // (Tasks, an event page) paints over it and swallows clicks.
          className="absolute bottom-full left-0 right-0 z-50 mb-2 overflow-hidden rounded-[10px] border border-line bg-surface shadow-lg"
        >
          <div className="flex items-center justify-between border-b border-line px-3 py-2">
            <span className="text-xs font-bold uppercase tracking-wide text-ink-faint">Notifications</span>
            <button
              type="button"
              disabled={unread === 0 || readAll.isPending}
              onClick={() => readAll.mutate()}
              className="text-xs text-ink-muted hover:text-ink disabled:opacity-40"
            >
              Mark all read
            </button>
          </div>

          {query.isError && <p className="px-3 py-3 text-xs text-ink-faint">Couldn't load notifications.</p>}
          {query.isSuccess && items.length === 0 && (
            <p className="px-3 py-3 text-sm text-ink-faint">No notifications.</p>
          )}

          {items.length > 0 && (
            <ul className="max-h-80 overflow-y-auto py-1">
              {items.map((n) => {
                const isUnread = n.read_at === null
                const when = formatWhen(n.target.start_at, n.target.timed)
                const relative = notificationRelative(n, now)
                return (
                  <li key={n.id} className="group flex items-start gap-1 px-1">
                    <button
                      type="button"
                      onClick={() => openItem(n)}
                      className="flex min-w-0 flex-1 items-start gap-2 rounded-[8px] px-2 py-1.5 text-left hover:bg-[var(--pale)]/50"
                    >
                      <span
                        aria-hidden
                        className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full"
                        style={{ background: isUnread ? 'var(--over)' : 'transparent' }}
                      />
                      <span className="flex min-w-0 flex-col">
                        <span
                          className={`truncate text-sm ${isUnread ? 'font-bold text-ink' : 'text-ink-muted'}`}
                          style={n.target.done ? { textDecoration: 'line-through' } : undefined}
                        >
                          {n.target.title || (n.target.kind === 'task' ? 'Untitled to-do' : 'Untitled event')}
                        </span>
                        <span className="truncate text-[11px] text-ink-faint">
                          {[when, relative].filter(Boolean).join(' · ')}
                          {n.target.done ? ' · done' : ''}
                        </span>
                      </span>
                    </button>
                    <button
                      type="button"
                      aria-label={`Dismiss: ${n.target.title}`}
                      disabled={dismiss.isPending}
                      onClick={() => dismiss.mutate(n.id)}
                      className="mt-1 shrink-0 rounded-full px-1.5 text-sm leading-5 text-ink-faint hover:bg-[var(--pale)] hover:text-ink"
                    >
                      ×
                    </button>
                  </li>
                )
              })}
            </ul>
          )}

          {failure && (
            <p className="border-t border-line px-3 py-2 text-xs" style={{ color: 'var(--over)' }}>
              {errorMessage(failure)}
            </p>
          )}
        </div>
      )}
    </div>
  )
}
