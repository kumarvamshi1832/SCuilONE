/**
 * Lazy-loaded Recharts area/line trend for the Software dashboard Revenue Trend card.
 */
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";

export interface RevenueTrendPoint {
  label: string;
  amount: number;
  dealsCount: number;
}

interface RevenueTrendChartProps {
  data: RevenueTrendPoint[];
  isDark: boolean;
}

const INR_FULL = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

function formatCompactINR(val: number): string {
  if (!val) return "₹0";
  const abs = Math.abs(val);
  if (abs >= 10_000_000) return `₹${(val / 10_000_000).toFixed(1).replace(/\.0$/, "")}Cr`;
  if (abs >= 100_000) return `₹${(val / 100_000).toFixed(1).replace(/\.0$/, "")}L`;
  if (abs >= 1_000) return `₹${(val / 1_000).toFixed(0)}K`;
  return `₹${Math.round(val)}`;
}

export default function RevenueTrendChart({ data, isDark }: RevenueTrendChartProps) {
  const strokeColor = isDark ? "#38bdf8" : "#2563eb";
  const gridStroke = isDark ? "rgba(148, 163, 184, 0.14)" : "rgba(148, 163, 184, 0.28)";
  const tickColor = isDark ? "#8b9bb4" : "#64748b";

  return (
    <ResponsiveContainer width="100%" height={155}>
      <AreaChart data={data} margin={{ top: 8, right: 10, left: -12, bottom: 0 }}>
        <defs>
          <linearGradient id="swRevenueAreaGradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={strokeColor} stopOpacity={isDark ? 0.36 : 0.24} />
            <stop offset="100%" stopColor={strokeColor} stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke={gridStroke} strokeDasharray="3 3" vertical={false} />
        <XAxis
          dataKey="label"
          axisLine={false}
          tickLine={false}
          tick={{ fill: tickColor, fontSize: 11 }}
          dy={4}
        />
        <YAxis
          axisLine={false}
          tickLine={false}
          tick={{ fill: tickColor, fontSize: 11 }}
          tickFormatter={formatCompactINR}
          width={52}
        />
        <Tooltip
          content={({ active, payload }) => {
            if (active && payload && payload.length) {
              const point = payload[0]?.payload as RevenueTrendPoint | undefined;
              if (!point) return null;
              return (
                <div className="sw-chart-custom-tooltip">
                  <div className="sw-tooltip-header">
                    <span className="sw-tooltip-dot" style={{ backgroundColor: strokeColor }} />
                    <span className="sw-tooltip-title">{point.label}</span>
                  </div>
                  <div className="sw-tooltip-count">{INR_FULL.format(point.amount)}</div>
                  <div className="sw-tooltip-hint">
                    {point.dealsCount} won {point.dealsCount === 1 ? "deal" : "deals"}
                  </div>
                </div>
              );
            }
            return null;
          }}
        />
        <Area
          type="monotone"
          dataKey="amount"
          stroke={strokeColor}
          strokeWidth={2.5}
          fill="url(#swRevenueAreaGradient)"
          dot={{ r: 3.5, fill: isDark ? "#0b1329" : "#ffffff", stroke: strokeColor, strokeWidth: 2 }}
          activeDot={{ r: 5.5, fill: strokeColor, stroke: "#ffffff", strokeWidth: 2 }}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
