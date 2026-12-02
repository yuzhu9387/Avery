import { Link } from "react-router-dom";

import type { Task } from "../../api/types";
import { errorMessage } from "../../api/client";
import { FieldCell } from "../../components/taskBoard/FieldCell";
import { FieldError } from "../../components/taskBoard/FieldError";
import { useUpdateTask } from "../../hooks/useTasks";
import type { BoardContext } from "../../lib/taskBoard/derive";
import type { BoardField } from "../../lib/taskBoard/fields";

/** One task row: the title cell (completion circle + link) then one cell per column.
 *  A plain `div` row so the drag layer (Task 16) can tag it with its own attributes. */
export function ListRow({
  task,
  columns,
  ctx,
  template,
}: {
  task: Task;
  columns: BoardField[];
  ctx: BoardContext;
  /** The shared `grid-template-columns`, so every row lines up with the header. */
  template: string;
}) {
  const update = useUpdateTask();
  const done = task.status === "done";
  return (
    <div
      role="row"
      className="grid items-center border-b border-line"
      style={{ gridTemplateColumns: template }}
    >
      <div className="sticky left-0 z-10 min-w-0 bg-surface px-2 py-1">
        <div className="flex items-center gap-2">
          <button
            type="button"
            aria-label={
              done ? `Mark ${task.name} not done` : `Mark ${task.name} done`
            }
            aria-pressed={done}
            disabled={update.isPending}
            onClick={() =>
              update.mutate({
                id: task.id,
                body: { status: done ? "todo" : "done" },
              })
            }
            className="flex size-5 shrink-0 items-center justify-center rounded-full border text-[11px] leading-none"
            style={
              done
                ? {
                    background: "var(--pass)",
                    borderColor: "var(--pass)",
                    color: "var(--surface-raised)",
                  }
                : { borderColor: "var(--line-strong)" }
            }
          >
            {done ? "✓" : ""}
          </button>
          <Link
            to={`/tasks/${task.id}`}
            className={`min-w-0 flex-1 truncate text-sm hover:underline ${
              done ? "text-ink-faint line-through" : "text-ink"
            }`}
          >
            {task.name}
          </Link>
        </div>
        <FieldError
          message={update.error ? errorMessage(update.error) : null}
        />
      </div>
      {columns.map((field) => (
        <div key={field.key} className={`min-w-0 ${done ? "opacity-60" : ""}`}>
          <FieldCell task={task} field={field} ctx={ctx} />
        </div>
      ))}
    </div>
  );
}
