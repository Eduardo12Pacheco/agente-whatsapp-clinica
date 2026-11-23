import { Navigate, useLocation } from "react-router";

import { AppShell } from "@/components/AppShell";
import { Skeleton } from "@/components/Skeleton";

import { useAuth } from "@/lib/auth";

/** Auth guard: sends anonymous visitors to `/login` and remembers the target. */
export function RequireAuth({ children }: { children?: React.ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) {
    return (
      <div className="p-8">
        <Skeleton lines={4} />
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  return children ?? <AppShell />;
}
