import type { GstState } from "../../types/softwareTax";

interface Props {
  id: string;
  states: GstState[];
  value: string;
  disabled?: boolean;
  onChange: (code: string) => void;
}

/** Indian GST state / union territory picker, filled from GET /api/v1/software-tax/state-codes. */
export default function GstStateSelector({ id, states, value, disabled, onChange }: Props) {
  return (
    <select id={id} className="sw-form-select" value={value} disabled={disabled || states.length === 0} onChange={(e) => onChange(e.target.value)} required>
      <option value="">{states.length === 0 ? "State list unavailable" : "Select a state"}</option>
      {states.map((state) => (
        <option key={state.code} value={state.code}>
          {state.code} — {state.name}
        </option>
      ))}
    </select>
  );
}
