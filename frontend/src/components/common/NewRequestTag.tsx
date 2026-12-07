import { isRecentlyReceived } from "../../utils/requestOrdering";
import "./NewRequestTag.css";

/** "New" marker for a request received in the last 24 hours; renders nothing otherwise. */
export default function NewRequestTag({ createdAt, show = true }: { createdAt: string | null | undefined; show?: boolean }) {
  if (!show || !isRecentlyReceived(createdAt)) return null;
  return (
    <span className="request-new-tag" title="Received in the last 24 hours">
      New
    </span>
  );
}
