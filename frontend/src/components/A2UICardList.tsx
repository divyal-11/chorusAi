import { useState } from "react";
import type { UiCardData } from "../hooks/useVoiceAgent";

interface A2UICardListProps {
  cards: UiCardData[];
  disabled: boolean;
  onCardAction: (payload: {
    card_id: string;
    card_title: string;
    action_label: string;
    item_text?: string;
    checked?: boolean;
  }) => void;
  onDismissCard: (cardId: string) => void;
}

const CARD_TYPE_LABELS: Record<UiCardData["card_type"], string> = {
  info: "Info",
  checklist: "Checklist",
  steps: "Steps",
};

export function A2UICardList({
  cards,
  disabled,
  onCardAction,
  onDismissCard,
}: A2UICardListProps) {
  const [checkedMap, setCheckedMap] = useState<Record<string, boolean>>({});

  if (cards.length === 0) {
    return null;
  }

  return (
    <aside className="a2ui-dock" aria-label="Interactive agent cards">
      {cards.map((card) => (
        <article key={card.card_id} className="a2ui-card">
          <div className="a2ui-card-head">
            <div className="a2ui-card-head-row">
              <span className="a2ui-badge">
                {CARD_TYPE_LABELS[card.card_type]}
              </span>
              <button
                type="button"
                className="a2ui-dismiss"
                aria-label={`Dismiss ${card.title}`}
                onClick={() => onDismissCard(card.card_id)}
              >
                <svg
                  width="14"
                  height="14"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                >
                  <path
                    d="M6 18L18 6M6 6l12 12"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </button>
            </div>
            <h3>{card.title}</h3>
            {card.subtitle && <p className="a2ui-subtitle">{card.subtitle}</p>}
          </div>

          {card.card_type === "checklist" ? (
            <ul className="a2ui-checklist">
              {card.items.map((item, idx) => {
                const key = `${card.card_id}:${idx}`;
                const checked = Boolean(checkedMap[key]);
                return (
                  <li key={key}>
                    <label>
                      <input
                        type="checkbox"
                        checked={checked}
                        disabled={disabled}
                        onChange={(e) => {
                          const nextChecked = e.target.checked;
                          setCheckedMap((prev) => ({
                            ...prev,
                            [key]: nextChecked,
                          }));
                          onCardAction({
                            card_id: card.card_id,
                            card_title: card.title,
                            action_label: nextChecked
                              ? "check_item"
                              : "uncheck_item",
                            item_text: item,
                            checked: nextChecked,
                          });
                        }}
                      />
                      <span className={checked ? "checked-text" : ""}>
                        {item}
                      </span>
                    </label>
                  </li>
                );
              })}
            </ul>
          ) : card.card_type === "steps" ? (
            <ol className="a2ui-steps">
              {card.items.map((item, idx) => (
                <li key={`${card.card_id}:${idx}`}>{item}</li>
              ))}
            </ol>
          ) : (
            <ul className="a2ui-info-list">
              {card.items.map((item, idx) => (
                <li key={`${card.card_id}:${idx}`}>{item}</li>
              ))}
            </ul>
          )}

          {card.actions.length > 0 && (
            <div className="a2ui-actions">
              {card.actions.map((act) => (
                <button
                  key={act.id}
                  type="button"
                  className="a2ui-action-btn"
                  disabled={disabled}
                  onClick={() =>
                    onCardAction({
                      card_id: card.card_id,
                      card_title: card.title,
                      action_label: act.label,
                      item_text: act.prompt || act.label,
                    })
                  }
                >
                  {act.label}
                </button>
              ))}
            </div>
          )}
        </article>
      ))}
    </aside>
  );
}
