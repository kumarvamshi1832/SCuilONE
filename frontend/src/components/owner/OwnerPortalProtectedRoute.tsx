import { Navigate, Outlet, useLocation } from "react-router-dom";
import { isOwnerPortalAuthenticated } from "../../services/ownerPortalService";

export default function OwnerPortalProtectedRoute() {
  const location = useLocation();

  if (!isOwnerPortalAuthenticated()) {
    return (
      <Navigate
        to="/owner-portal/login"
        replace
        state={{ from: location.pathname + location.search }}
      />
    );
  }

  return <Outlet />;
}
