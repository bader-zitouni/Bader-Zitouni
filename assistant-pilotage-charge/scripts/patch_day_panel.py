from pathlib import Path

p = Path(__file__).resolve().parents[1] / "frontend" / "src" / "ui" / "DashboardLayout.tsx"
text = p.read_text(encoding="utf-8")
start = text.index("          {aiText && (")
end = text.index("          {aiLoading && !dayTimeline")
new_block = r'''          {dayTimeline && (
            <div className="ai-timeline">
              <div className="ai-timeline__day-head">
                <strong>{dayTimeline.weekday_label}</strong>
                <span className="muted">{dayTimeline.summary.display}</span>
              </div>
              {dayTimeline.timeline.map((entry, i) => {
                const srcLow = (entry.source || entry.kind).toLowerCase();
                const isGap = entry.kind !== "activity";
                return (
                  <div
                    key={i}
                    className={`ai-timeline__card ai-timeline__card--${srcLow} ai-timeline__card--${entry.kind}`}
                  >
                    <div className="ai-timeline__card-time">
                      {isGap && entry.end_time ? `${entry.time} – ${entry.end_time}` : entry.time}
                    </div>
                    <div className="ai-timeline__card-body">
                      {!isGap && entry.source && (
                        <span className={`ai-timeline__src ai-timeline__src--${srcLow}`}>
                          {SOURCE_LABEL[entry.source] ?? entry.source}
                        </span>
                      )}
                      {isGap && (
                        <span className="ai-timeline__src ai-timeline__src--predicted">
                          {entry.kind === "idle" ? "Untracked" : "Inferred"}
                        </span>
                      )}
                      <div className="ai-timeline__card-title">{entry.title}</div>
                      {entry.description && entry.description !== entry.title && (
                        <div className="ai-timeline__card-desc">{entry.description}</div>
                      )}
                      <div className="ai-timeline__card-meta">
                        <span className="pill">{entry.badge}</span>
                        {entry.project_key && <span className="pill">{entry.project_key}</span>}
                        {entry.issue_key && <span className="pill">{entry.issue_key}</span>}
                        <span className="pill">{entry.duration_minutes}min</span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
'''
text = text[:start] + new_block + text[end:]
old_skeleton = '{aiLoading && !dayTimeline && <motion.div className="ai-skeleton"><span /><span /><span /></motion.div>}'
new_skeleton = '{aiLoading && !dayTimeline && <div className="ai-skeleton"><span /><span /><span /></div>}'
text = text.replace(old_skeleton, new_skeleton, 1)
# Remove erroneous motion.div opening if any
text = text.replace('<motion.div className="ai-timeline">', '<div className="ai-timeline">', 1)
p.write_text(text, encoding="utf-8")
print("patched ok")
