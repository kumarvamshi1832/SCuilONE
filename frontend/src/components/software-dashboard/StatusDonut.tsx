/**
 * Status donut of the Software dashboard. Kept in its own file so the dashboard can load it
 * lazily: the chart library is large, and the figures should not wait for it.
 */
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from "recharts";

interface StatusDonutProps {
  data: { name: string; count: number; color: string }[];
  /** Plural record name used in the tooltip, e.g. "Projects". */
  noun: string;
  /** Ring colour when there are no records. */
  emptyColor: string;
  onSelect: (status: string) => void;
}

export default function StatusDonut({ data, noun, emptyColor, onSelect }: StatusDonutProps) {
  const slices = data.filter((d) => d.count > 0);
  const hasData = slices.length > 0;

  return (
    <ResponsiveContainer width="100%" height={170}>
      <PieChart>
        <Tooltip
          content={({ active, payload }) => {
            if (active && payload && payload.length) {
              const entry = payload[0]?.payload;
              if (!entry || !entry.name) return null;
              return (
                <div className="sw-chart-custom-tooltip">
                  <div className="sw-tooltip-header">
                    <span className="sw-tooltip-dot" style={{ backgroundColor: entry.color }} />
                    <span className="sw-tooltip-title">{entry.name}</span>
                  </div>
                  <div className="sw-tooltip-count">
                    {entry.count} {noun}
                  </div>
                  <div className="sw-tooltip-hint">Click to view {entry.name} {noun} &rarr;</div>
                </div>
              );
            }
            return null;
          }}
        />
        <Pie
          data={hasData ? slices : [{ name: "No Data", count: 1, color: emptyColor }]}
          dataKey="count"
          nameKey="name"
          innerRadius={55}
          outerRadius={75}
          paddingAngle={hasData ? 3 : 0}
          stroke="none"
          cursor={hasData ? "pointer" : "default"}
          onClick={(entry) => {
            if (hasData && entry && entry.name) {
              onSelect(String(entry.name));
            }
          }}
        >
          {hasData ? (
            slices.map((entry) => (
              <Cell
                key={entry.name}
                fill={entry.color}
                cursor="pointer"
                style={{ cursor: "pointer", outline: "none", transition: "opacity 0.15s ease" }}
                onClick={() => onSelect(entry.name)}
              />
            ))
          ) : (
            <Cell fill={emptyColor} />
          )}
        </Pie>
      </PieChart>
    </ResponsiveContainer>
  );
}
