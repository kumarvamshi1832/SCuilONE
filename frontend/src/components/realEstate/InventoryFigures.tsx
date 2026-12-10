import React from "react";
import { formatInr } from "../../utils/money";
import "./realEstatePanels.css";

/** The inventory counts and verified-earnings fields shared by the building and project summaries. */
export interface InventoryFiguresData {
  total_units?: number;
  actual_units?: number;
  available: number;
  reserved: number;
  booked: number;
  sold: number;
  rented_or_leased: number;
  inactive: number;
  total_agreed_value: string;
  verified_sale_collected: string;
  verified_rental_collected: string;
  total_earned: string;
}

/** Renders the backend-computed figures exactly as returned (amounts are only formatted as INR, never recomputed). */
export const InventoryFigures: React.FC<{ data: InventoryFiguresData }> = ({ data }) => {
  const units = data.total_units ?? data.actual_units;
  return (
    <>
      <div className="re-stat-grid" aria-label="Inventory counts">
        {units !== undefined && (
          <div className="re-stat">
            <div className="re-stat-label">Total units</div>
            <div className="re-stat-value">{units}</div>
          </div>
        )}
        <div className="re-stat">
          <div className="re-stat-label">Available</div>
          <div className="re-stat-value">{data.available}</div>
        </div>
        <div className="re-stat">
          <div className="re-stat-label">Reserved</div>
          <div className="re-stat-value">{data.reserved}</div>
        </div>
        <div className="re-stat">
          <div className="re-stat-label">Booked</div>
          <div className="re-stat-value">{data.booked}</div>
        </div>
        <div className="re-stat">
          <div className="re-stat-label">Sold</div>
          <div className="re-stat-value">{data.sold}</div>
        </div>
        <div className="re-stat">
          <div className="re-stat-label">Rented / leased</div>
          <div className="re-stat-value">{data.rented_or_leased}</div>
        </div>
        <div className="re-stat">
          <div className="re-stat-label">Inactive</div>
          <div className="re-stat-value">{data.inactive}</div>
        </div>
      </div>
      <div className="re-stat-grid" style={{ marginTop: "var(--ui-sp-3)" }} aria-label="Verified earnings">
        <div className="re-stat">
          <div className="re-stat-label">Total agreed value</div>
          <div className="re-stat-value">{formatInr(data.total_agreed_value)}</div>
        </div>
        <div className="re-stat">
          <div className="re-stat-label">Verified sale collected</div>
          <div className="re-stat-value">{formatInr(data.verified_sale_collected)}</div>
        </div>
        <div className="re-stat">
          <div className="re-stat-label">Verified rental collected</div>
          <div className="re-stat-value">{formatInr(data.verified_rental_collected)}</div>
        </div>
        <div className="re-stat is-accent">
          <div className="re-stat-label">Total earned</div>
          <div className="re-stat-value">{formatInr(data.total_earned)}</div>
        </div>
      </div>
    </>
  );
};
