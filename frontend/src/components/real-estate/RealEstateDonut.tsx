/**
 * Lazy-loaded Recharts Donut for Property Status & Leads by Source on the Real Estate dashboard.
 */
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from "recharts";

export interface RealEstateDonutSlice {
  name: string;
  count: number;
  color: string;
  pct?: string;
}

interface RealEstateDonutProps {
  data: RealEstateDonutSlice[];
  noun: string;
  emptyColor: string;
  onSelect?: (name: string) => void;
}

export default function RealEstateDonut({
  data,
  noun,
  emptyColor,
  onSelect,
}: RealEstateDonutProps) {
  const slices = data.filter((d) => d.count > 0);
  const hasData = slices.length > 0;

  return (
    <ResponsiveContainer width="100%" height={168}>
      <PieChart>
        <Tooltip
          content={({ active, payload }) => {
            if (active && payload && payload.length) {
              const entry = payload[0]?.payload as RealEstateDonutSlice | undefined;
              if (!entry || !entry.name || entry.name === "No Data") return null;
              return (
                <div className="re-chart-tooltip">
                  <div className="re-tooltip-row">
                    <span className="re-tooltip-dot" style={{ backgroundColor: entry.color }} />
                    <span className="re-tooltip-title">{entry.name}</span>
                  </div>
                  <div className="re-tooltip-count">
                    {entry.count} {noun}
                    {entry.pct ? ` (${entry.pct}%)` : ""}
                  </div>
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
          innerRadius={52}
          outerRadius={72}
          paddingAngle={hasData ? 3 : 0}
          stroke="none"
          cursor={hasData && onSelect ? "pointer" : "default"}
          onClick={(entry) => {
            if (hasData && onSelect && entry?.name) {
              onSelect(String(entry.name));
            }
          }}
        >
          {hasData ? (
            slices.map((entry) => (
              <Cell
                key={entry.name}
                fill={entry.color}
                style={{ cursor: onSelect ? "pointer" : "default", outline: "none" }}
                onClick={() => onSelect?.(entry.name)}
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
