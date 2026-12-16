import type { ReactNode } from "react";
import type { UserRole } from "../api/auth";
import { LoginPage } from "../pages/Login/LoginPage";

interface AuthGuardProps {
  isAuthenticated: boolean;
  isLoading: boolean;
  userRole: UserRole | null;
  allowedRoles?: UserRole[];
  onLogin: (email: string, password: string) => Promise<void>;
  children: ReactNode;
}

export function AuthGuard({
  isAuthenticated,
  isLoading,
  userRole,
  allowedRoles,
  onLogin,
  children,
}: AuthGuardProps) {
  if (isLoading) {
    return (
      <main className="app-shell">
        <p>Verificando sesión...</p>
      </main>
    );
  }

  if (!isAuthenticated) {
    return <LoginPage onLogin={onLogin} />;
  }

  if (allowedRoles && userRole && !allowedRoles.includes(userRole)) {
    return (
      <main className="app-shell">
        <section className="status-card">
          <h2>Acceso denegado</h2>
          <p className="status-error">No tienes permisos para ver esta sección.</p>
        </section>
      </main>
    );
  }

  return <>{children}</>;
}
