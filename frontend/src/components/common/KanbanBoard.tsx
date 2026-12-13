import { useState } from "react";
import "./KanbanBoard.css";

export interface KanbanColumnConfig {
  key: string;
  label: string;
  color?: string;
  summaryText?: string;
}

export interface KanbanCardItem {
  id: string;
  columnKey: string;
  title: string;
  subtitle?: string;
  badgeText?: string;
  badgeTone?: "hot" | "warm" | "cold" | "high" | "medium" | "low" | "green" | "default";
  valueText?: string;
  ownerName?: string;
  dateText?: string;
}

interface KanbanBoardProps {
  columns: KanbanColumnConfig[];
  items: KanbanCardItem[];
  canMove?: boolean;
  onMoveCard: (itemId: string, targetColumnKey: string) => Promise<void> | void;
  onCardClick?: (itemId: string) => void;
  emptyColumnText?: string;
}

export function ViewModeToggle({
  mode,
  onChange,
}: {
  mode: "table" | "board";
  onChange: (next: "table" | "board") => void;
}) {
  return (
    <div className="crm-view-toggle" role="group" aria-label="View mode">
      <button
        type="button"
        className={`crm-view-toggle-btn ${mode === "table" ? "active" : ""}`}
        onClick={() => onChange("table")}
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="14" height="14">
          <line x1="8" y1="6" x2="21" y2="6" />
          <line x1="8" y1="12" x2="21" y2="12" />
          <line x1="8" y1="18" x2="21" y2="18" />
          <line x1="3" y1="6" x2="3.01" y2="6" />
          <line x1="3" y1="12" x2="3.01" y2="12" />
          <line x1="3" y1="18" x2="3.01" y2="18" />
        </svg>
        Table
      </button>
      <button
        type="button"
        className={`crm-view-toggle-btn ${mode === "board" ? "active" : ""}`}
        onClick={() => onChange("board")}
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" width="14" height="14">
          <rect x="3" y="3" width="5" height="18" rx="1" />
          <rect x="10" y="3" width="5" height="12" rx="1" />
          <rect x="17" y="3" width="4" height="15" rx="1" />
        </svg>
        Kanban
      </button>
    </div>
  );
}

export function KanbanBoard({
  columns,
  items,
  canMove = true,
  onMoveCard,
  onCardClick,
  emptyColumnText = "Drop items here",
}: KanbanBoardProps) {
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const [dragOverCol, setDragOverCol] = useState<string | null>(null);

  const handleDrop = async (e: React.DragEvent, targetKey: string) => {
    const id = draggingId || e.dataTransfer.getData("text/plain");
    setDraggingId(null);
    setDragOverCol(null);
    if (!id || !canMove) return;
    const item = items.find((i) => i.id === id);
    if (!item || item.columnKey === targetKey) return;
    await onMoveCard(id, targetKey);
  };

  return (
    <div className="crm-kanban-board">
      {columns.map((col) => {
        const colItems = items.filter((item) => item.columnKey === col.key);
        const isOver = dragOverCol === col.key;

        return (
          <div
            key={col.key}
            className={`crm-kanban-column ${isOver ? "drag-over" : ""}`}
            onDragOver={(e) => {
              if (!canMove) return;
              e.preventDefault();
              if (dragOverCol !== col.key) setDragOverCol(col.key);
            }}
            onDragLeave={(e) => {
              if (dragOverCol === col.key && !e.currentTarget.contains(e.relatedTarget as Node)) {
                setDragOverCol(null);
              }
            }}
            onDrop={(e) => {
              e.preventDefault();
              void handleDrop(e, col.key);
            }}
          >
            <div className="crm-kanban-col-header">
              <div className="crm-kanban-col-title-wrap">
                <span
                  className="crm-kanban-col-dot"
                  style={{ background: col.color || "#3b82f6" }}
                />
                <span className="crm-kanban-col-title" title={col.label}>
                  {col.label}
                </span>
                <span className="crm-kanban-col-count">{colItems.length}</span>
              </div>
              {col.summaryText && (
                <span className="crm-kanban-col-summary">{col.summaryText}</span>
              )}
            </div>

            <div className="crm-kanban-cards">
              {colItems.length === 0 ? (
                <div className="crm-kanban-empty">{emptyColumnText}</div>
              ) : (
                colItems.map((card) => (
                  <div
                    key={card.id}
                    className={`crm-kanban-card ${draggingId === card.id ? "dragging" : ""}`}
                    draggable={canMove}
                    tabIndex={onCardClick ? 0 : undefined}
                    role={onCardClick ? "button" : undefined}
                    onDragStart={(e) => {
                      setDraggingId(card.id);
                      e.dataTransfer.effectAllowed = "move";
                      e.dataTransfer.setData("text/plain", card.id);
                    }}
                    onDragEnd={() => {
                      setDraggingId(null);
                      setDragOverCol(null);
                    }}
                    onClick={() => onCardClick?.(card.id)}
                    onKeyDown={(e) => {
                      if (onCardClick && (e.key === "Enter" || e.key === " ")) {
                        e.preventDefault();
                        onCardClick(card.id);
                      }
                    }}
                  >
                    <div className="crm-kanban-card-top">
                      <span className="crm-kanban-card-title">{card.title}</span>
                      {card.badgeText && (
                        <span className={`crm-kanban-card-badge ${card.badgeTone || "default"}`}>
                          {card.badgeText}
                        </span>
                      )}
                    </div>

                    {card.subtitle && (
                      <div className="crm-kanban-card-sub" title={card.subtitle}>
                        {card.subtitle}
                      </div>
                    )}

                    {(card.valueText || card.ownerName || card.dateText) && (
                      <div className="crm-kanban-card-meta">
                        <div className="crm-kanban-card-meta-left">
                          {card.valueText && (
                            <span className="crm-kanban-card-value">{card.valueText}</span>
                          )}
                          {card.dateText && (
                            <span className="crm-kanban-card-date">{card.dateText}</span>
                          )}
                        </div>
                        {card.ownerName && (
                          <span className="crm-kanban-card-owner" title={card.ownerName}>
                            <span className="crm-kanban-owner-dot">
                              {card.ownerName.charAt(0).toUpperCase()}
                            </span>
                            {card.ownerName}
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
