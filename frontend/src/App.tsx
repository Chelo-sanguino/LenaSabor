import { useQuery } from "@tanstack/react-query";
import { checkBackendHealth } from "./api/health";

export default function App() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["backend-health"],
    queryFn: checkBackendHealth,
    retry: 1,
  });

  return (
    <main className="app-shell">
      <header className="app-header">
        <h1>Leña y Sabor — POS Multi-Sucursal</h1>
        <p>Sistema de Punto de Venta, Inventario y Dashboard</p>
      </header>

      <section className="status-card">
        <h2>Estado del Backend</h2>
        {isLoading && <p>Conectando con la API...</p>}
        {isError && (
          <p className="status-error">
            No se pudo conectar con el backend. Verifica que Docker Compose esté activo.
          </p>
        )}
        {data && (
          <p className="status-ok">
            API operativa: <strong>{data.status}</strong>
          </p>
        )}
      </section>
    </main>
  );
}
