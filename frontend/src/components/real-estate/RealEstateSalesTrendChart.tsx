/**
 * Lazy-loaded Recharts multi-series trend for the Real Estate dashboard Sales Trend card.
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

export interface RealEstateTrendPoint {
  label: string;
  leads: number;
  bookings: number;
}

interface RealEstateSalesTrendChartProps {
  data: RealEstateTrendPoint[];
  isDark: boolean;
}

export default function RealEstateSalesTrendChart({
  data,
  isDark,
}: RealEstateSalesTrendChartProps) {
  const leadsStroke = isDark ? "#38bdf8" : "#2563eb";
  const bookingsStroke = isDark ? "#c084fc" : "#7c3aed";
  const gridStroke = isDark ? "rgba(148, 163, 184, 0.14)" : "rgba(148, 163, 184, 0.28)";
  const tickColor = isDark ? "#8b9bb4" : "#64748b";

  return (
    <ResponsiveContainer width="100%" height={175}>
      <AreaChart data={data} margin={{ top: 10, right: 10, left: -18, bottom: 0 }}>
        <defs>
          <linearGradient id="reLeadsGradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={leadsStroke} stopOpacity={isDark ? 0.34 : 0.22} />
            <stop offset="100%" stopColor={leadsStroke} stopOpacity={0.02} />
          </linearGradient>
          <linearGradient id="reBookingsGradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={bookingsStroke} stopOpacity={isDark ? 0.28 : 0.18} />
            <stop offset="100%" stopColor={bookingsStroke} stopOpacity={0.02} />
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
          allowDecimals={false}
          tick={{ fill: tickColor, fontSize: 11 }}
          width={38}
        />
        <Tooltip
          content={({ active, payload }) => {
            if (active && payload && payload.length) {
              const point = payload[0]?.payload as RealEstateTrendPoint | undefined;
              if (!point) return null;
              return (
                <div className="re-chart-tooltip">
                  <div className="re-tooltip-title">{point.label}</div>
                  <div className="re-tooltip-row">
                    <span className="re-tooltip-dot" style={{ backgroundColor: leadsStroke }} />
                    <span>Leads: <strong>{point.leads}</strong></span>
                  </div>
                  <div className="re-tooltip-row">
                    <span className="re-tooltip-dot" style={{ backgroundColor: bookingsStroke }} />
                    <span>Bookings: <strong>{point.bookings}</strong></span>
                  </div>
                </div>
              );
            }
            return null;
          }}
        />
        <Area
          type="monotone"
          dataKey="leads"
          stroke={leadsStroke}
          strokeWidth={2.5}
          fill="url(#reLeadsGradient)"
          dot={{ r: 3.5, fill: isDark ? "#0b1329" : "#ffffff", stroke: leadsStroke, strokeWidth: 2 }}
          activeDot={{ r: 5.5, fill: leadsStroke, stroke: "#ffffff", strokeWidth: 2 }}
        />
        <Area
          type="monotone"
          dataKey="bookings"
          stroke={bookingsStroke}
          strokeWidth={2.5}
          fill="url(#reBookingsGradient)"
          dot={{ r: 3.5, fill: isDark ? "#0b1329" : "#ffffff", stroke: bookingsStroke, strokeWidth: 2 }}
          activeDot={{ r: 5.5, fill: bookingsStroke, stroke: "#ffffff", strokeWidth: 2 }}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
