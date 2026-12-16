import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { checkBackendHealth } from "./api/health";
import { AuthGuard } from "./components/AuthGuard";
import { useAuth } from "./hooks/useAuth";
import { CatalogPage } from "./pages/Catalog/CatalogPage";
import { OrdersHistoryPage } from "./pages/OrdersHistory/OrdersHistoryPage";
import { POSPage } from "./pages/POS/POSPage";

type ActiveTab = "pos" | "history" | "catalog" | "status";

export default function App() {
  const { user, isAuthenticated, isLoading, login, logout } = useAuth();
  const [activeTab, setActiveTab] = useState<ActiveTab>("pos");
  const [selectedOrderId, setSelectedOrderId] = useState<number | null>(null);
  const token = localStorage.getItem("lena_sabor_access_token") ?? "";

  const healthQuery = useQuery({
    queryKey: ["backend-health"],
    queryFn: checkBackendHealth,
    retry: 1,
    enabled: isAuthenticated,
  });

  const handleEditOrderInPOS = (orderId: number) => {
    setSelectedOrderId(orderId);
    setActiveTab("pos");
  };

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
            <button
              type="button"
              className="btn-secondary"
              title="Cerrar sesión actual"
              onClick={logout}
            >
              Cerrar sesión
            </button>
          </div>
        </header>

        <nav className="nav-tabs">
          <button
            type="button"
            title="Ir al punto de venta con carrito"
            className={activeTab === "pos" ? "nav-tab active" : "nav-tab"}
            onClick={() => setActiveTab("pos")}
          >
            POS / Carrito
          </button>
          <button
            type="button"
            title="Ver historial de comandas de último a primero"
            className={activeTab === "history" ? "nav-tab active" : "nav-tab"}
            onClick={() => setActiveTab("history")}
          >
            Historial
          </button>
          <button
            type="button"
            title="Gestionar catálogo de productos"
            className={activeTab === "catalog" ? "nav-tab active" : "nav-tab"}
            onClick={() => setActiveTab("catalog")}
          >
            Catálogo
          </button>
          <button
            type="button"
            title="Ver estado de salud del backend"
            className={activeTab === "status" ? "nav-tab active" : "nav-tab"}
            onClick={() => setActiveTab("status")}
          >
            Estado del Sistema
          </button>
        </nav>

        {activeTab === "pos" && user && (
          <POSPage
            token={token}
            selectedOrderId={selectedOrderId}
            onSelectOrderId={setSelectedOrderId}
          />
        )}
        {activeTab === "history" && user && (
          <OrdersHistoryPage token={token} onEditOrderInPOS={handleEditOrderInPOS} />
        )}
        {activeTab === "catalog" && user && <CatalogPage token={token} role={user.role} />}

        {activeTab === "status" && (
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
        )}
      </main>
    </AuthGuard>
  );
}
