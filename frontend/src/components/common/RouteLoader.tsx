import "./RouteLoader.css";

interface RouteLoaderProps {
  /** Render inside a layout's content area instead of taking the whole screen. */
  inline?: boolean;
}

/** Suspense fallback shown while a route's code is being fetched. */
export default function RouteLoader({ inline = false }: RouteLoaderProps) {
  return (
    <div
      className={`route-loader${inline ? " route-loader--inline" : ""}`}
      role="status"
      aria-live="polite"
      aria-label="Loading"
    >
      <span className="route-loader-spinner" aria-hidden="true" />
    </div>
  );
}
