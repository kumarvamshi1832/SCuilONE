import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useVerifiedAuth } from "../layout/ProtectedRoute";
import { getIndustryConfig } from "../../config/industryConfig";
import { hasFeaturePermission } from "../../utils/modulePermissions";
import { getForecastSummary, isForecastSupported } from "../../services/forecastService";
import { getLeadLeaderboard, isLeadScoringSupported } from "../../services/leadScoringService";
import "../../pages/insights/CrmInsights.css";

interface Shortcut {
  key: string;
  label: string;
  to: string;
  note: string;
  value: string;
  /** True when the value is a live figure, false when it is the module name (not loaded). */
  isFigure: boolean;
}

const TILE_ICONS: Record<string, JSX.Element> = {
  forecast: <path d="M3 3v18h18M7 14l4-4 4 4 5-6" />,
  scoring: <path d="M12 2c1 3 4 4.5 4 8.5A4 4 0 0 1 8 10.5c0-1.5.5-2.5 1.5-3.5C9 10 11 10 11 8c0-2 1-4 1-6zM6 14a6 6 0 0 0 12 0" />,
  trash: <path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6M10 11v6M14 11v6" />,
};

const formatMoney = (value: number): string =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(value);

/**
 * Permission- and industry-aware shortcuts to Sales Forecast, Lead Scoring and Trash for the CRM
 * dashboards. A tile appears only when the industry configuration enables the module and the user
 * holds the matching permission. Live figures come from the real APIs; if one fails the tile still
 * works as a plain link.
 */
export default function InsightShortcuts() {
  const verified = useVerifiedAuth();
  const { industry: routeIndustry } = useParams();

  const industry =
    (verified?.kind === "crm" && verified.industrySlug) || routeIndustry || "";
  const modules = getIndustryConfig(industry).modules;
  const basePath = `/${industry}`;

  const access = useMemo(
    () => ({
      scoring: modules.includes("lead-scoring") && hasFeaturePermission("lead.view"),
      forecast: modules.includes("forecast") && hasFeaturePermission("forecast.view"),
      trash: modules.includes("trash") && hasFeaturePermission("trash.view"),
    }),
    [modules]
  );

  const [hotLeads, setHotLeads] = useState<string | null>(null);
  const [weighted, setWeighted] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    if (access.scoring && isLeadScoringSupported()) {
      getLeadLeaderboard({ label: "Hot", limit: 100 })
        .then((rows) => active && setHotLeads(rows.length >= 100 ? "100+" : String(rows.length)))
        .catch(() => undefined);
    }
    if (access.forecast && isForecastSupported()) {
      getForecastSummary({ months: 6 })
        .then((s) => active && setWeighted(formatMoney(s.totals.weighted_amount)))
        .catch(() => undefined);
    }
    return () => {
      active = false;
    };
  }, [access.scoring, access.forecast]);

  if (!industry) return null;

  const tiles: Shortcut[] = [];
  if (access.forecast) {
    tiles.push({
      key: "forecast",
      label: "Weighted forecast",
      to: `${basePath}/forecast`,
      value: weighted ?? "Sales Forecast",
      isFigure: weighted != null,
      note: "Open the Sales Forecast",
    });
  }
  if (access.scoring) {
    tiles.push({
      key: "scoring",
      label: "Hot leads",
      to: `${basePath}/lead-scoring`,
      value: hotLeads ?? "Lead Scoring",
      isFigure: hotLeads != null,
      note: "Open the Lead Scoring leaderboard",
    });
  }
  if (access.trash) {
    tiles.push({
      key: "trash",
      label: "Trash",
      to: `${basePath}/trash`,
      value: "Deleted records",
      isFigure: false,
      note: "Restore or permanently delete",
    });
  }

  if (tiles.length === 0) return null;

  return (
    <section className="ins-shortcuts" aria-label="Insights and data shortcuts">
      <h2>Insights &amp; data</h2>
      <div className="ins-shortcut-grid">
        {tiles.map((tile) => (
          <Link
            key={tile.key}
            to={tile.to}
            className={`ins-shortcut ins-shortcut--${tile.key}${tile.isFigure ? "" : " is-text"}`}
          >
            <span className="ins-shortcut-top">
              <span className="ins-shortcut-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
                  {TILE_ICONS[tile.key]}
                </svg>
              </span>
              <span className="ins-shortcut-label">{tile.label}</span>
            </span>
            <span className="ins-shortcut-value">{tile.value}</span>
            <span className="ins-shortcut-note">
              {tile.note}
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M5 12h14M13 6l6 6-6 6" />
              </svg>
            </span>
          </Link>
        ))}
      </div>
    </section>
  );
}
