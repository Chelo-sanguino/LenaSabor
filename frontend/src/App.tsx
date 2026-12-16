import { useQuery } from "@tanstack/react-query";
import { checkBackendHealth } from "./api/health";
import { AuthGuard } from "./components/AuthGuard";
import { useAuth } from "./hooks/useAuth";

export default function App() {
  const { user, isAuthenticated, isLoading, login, logout } = useAuth();
  const healthQuery = useQuery({
    queryKey: ["backend-health"],
    queryFn: checkBackendHealth,
    retry: 1,
    enabled: isAuthenticated,
  });

  return (
    <AuthGuard
      isAuthenticated={isAuthenticated}
      isLoading={isLoading}
      userRole={user?.role ?? null}
      onLogin={login}
    >
      <main className="app-shell">
        <header className="app-header topbar">
          <div>
            <h1>Leña y Sabor — POS Multi-Sucursal</h1>
            <p>
              Sucursal: <strong>{user?.branch_name}</strong> · Rol:{" "}
              <span className="role-badge">{user?.role}</span>
            </p>
          </div>
          <div className="topbar-actions">
            <span className="user-name">{user?.full_name}</span>
            <button type="button" className="btn-secondary" onClick={logout}>
              Cerrar sesión
            </button>
          </div>
        </header>

        <section className="status-card">
          <h2>Estado del Sistema</h2>
          {healthQuery.isLoading && <p>Conectando con la API...</p>}
          {healthQuery.isError && (
            <p className="status-error">No se pudo conectar con el backend.</p>
          )}
          {healthQuery.data && (
            <p className="status-ok">
              API operativa: <strong>{healthQuery.data.status}</strong>
            </p>
          )}
        </section>
      </main>
    </AuthGuard>
  );
}
