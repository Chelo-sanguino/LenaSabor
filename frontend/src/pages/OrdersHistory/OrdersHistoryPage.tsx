import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  cancelFullOrder,
  fetchOrders,
  markOrderPrinted,
  openTicketPdf,
  type Order,
  type OrderChannel,
  type OrderStatus,
} from "../../api/orders";

interface OrdersHistoryPageProps {
  token: string;
  onEditOrderInPOS: (orderId: number) => void;
}

const currencyFormatter = new Intl.NumberFormat("es-BO", {
  style: "currency",
  currency: "BOB",
});

const STATUS_LABELS: Record<OrderStatus, string> = {
  open: "Abierta",
  pending_payment: "Por cobrar",
  paid: "Pagada",
  cancelled: "Cancelada",
};

const CHANNEL_LABELS: Record<OrderChannel, string> = {
  dine_in: "Para mesa",
  takeout: "Para recoger",
  delivery: "Delivery",
};

export function OrdersHistoryPage({ token, onEditOrderInPOS }: OrdersHistoryPageProps) {
  const queryClient = useQueryClient();
  const [historyError, setHistoryError] = useState<string | null>(null);

  const ordersQuery = useQuery({
    queryKey: ["orders"],
    queryFn: () => fetchOrders(token),
  });

  const printMutation = useMutation({
    mutationFn: (orderId: number) => markOrderPrinted(token, orderId),
    onSuccess: () => {
      setHistoryError(null);
      queryClient.invalidateQueries({ queryKey: ["orders"] });
    },
    onError: (err: Error) => setHistoryError(err.message),
  });

  const cancelMutation = useMutation({
    mutationFn: (vars: { orderId: number; reason: string }) =>
      cancelFullOrder(token, vars.orderId, vars.reason),
    onSuccess: () => {
      setHistoryError(null);
      queryClient.invalidateQueries({ queryKey: ["orders"] });
    },
    onError: (err: Error) => setHistoryError(err.message),
  });

  const handleCancelOrder = (order: Order) => {
    const reason = window.prompt(
      `Motivo obligatorio para cancelar la comanda #${order.id} (se enviará a reportes):`,
    );
    if (!reason || !reason.trim()) return;
    cancelMutation.mutate({ orderId: order.id, reason: reason.trim() });
  };

  // Ordenado del último al primero (más reciente primero)
  const orders = [...(ordersQuery.data ?? [])].sort((a, b) => b.id - a.id);

  return (
    <section className="status-card">
      <h2>Historial de Comandas (último a primero)</h2>
      {historyError && <p className="status-error">{historyError}</p>}
      {ordersQuery.isLoading && <p>Cargando historial...</p>}
      {ordersQuery.isError && <p className="status-error">No se pudo cargar el historial.</p>}

      {!ordersQuery.isLoading && orders.length === 0 && (
        <p className="muted-text">Aún no hay comandas registradas.</p>
      )}

      {orders.length > 0 && (
        <div className="history-list">
          {orders.map((order) => {
            const canEditOrIncrease =
              order.status === "open" || order.status === "pending_payment";
            const canCancel = order.status !== "paid" && order.status !== "cancelled";

            return (
              <article key={order.id} className="history-card">
                <div className="history-header">
                  <div>
                    <strong>Comanda #{order.id}</strong> · {CHANNEL_LABELS[order.channel]}
                    {order.table_label ? ` (${order.table_label})` : ""}
                    <div className="muted-text">
                      {new Date(order.created_at).toLocaleString("es-BO")}
                    </div>
                  </div>

                  <div className="history-badges">
                    <span className="role-badge">{STATUS_LABELS[order.status]}</span>
                    <span className={order.printed_at ? "badge-printed" : "badge-unprinted"}>
                      {order.printed_at ? "Impresa" : "Sin imprimir"}
                    </span>
                    <strong>{currencyFormatter.format(Number(order.total))}</strong>
                  </div>
                </div>

                {order.items.length > 0 && (
                  <ul className="history-items">
                    {order.items.map((item) => (
                      <li
                        key={item.id}
                        className={item.status === "cancelled" ? "cancelled-text" : ""}
                      >
                        {item.quantity} × {item.product_name_snapshot} (
                        {currencyFormatter.format(Number(item.subtotal))})
                      </li>
                    ))}
                  </ul>
                )}

                {order.cancel_reason && (
                  <p className="status-error">
                    Motivo de cancelación: {order.cancel_reason}
                  </p>
                )}

                {order.edits.length > 0 && (
                  <div className="audit-box">
                    <strong>Auditoría de ítems:</strong>
                    <ul>
                      {order.edits.map((edit) => (
                        <li key={edit.id}>
                          {edit.action}: {edit.reason}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="history-actions">
                  {canEditOrIncrease && (
                    <button
                      type="button"
                      className="btn-primary btn-sm"
                      title="Abrir esta comanda en el POS para editar o aumentar productos"
                      onClick={() => onEditOrderInPOS(order.id)}
                    >
                      Editar / Aumentar en POS
                    </button>
                  )}
                  {order.status === "paid" && (
                    <button
                      type="button"
                      className="btn-primary btn-sm"
                      title="Descargar o ver ticket PDF de 80mm"
                      onClick={() => void openTicketPdf(token, order.id)}
                    >
                      Ver Ticket PDF
                    </button>
                  )}
                  <button
                    type="button"
                    className="btn-secondary btn-sm"
                    title="Marcar comanda como impresa"
                    onClick={() => printMutation.mutate(order.id)}
                  >
                    {order.printed_at ? "Reimprimir (marcar)" : "Marcar impresa"}
                  </button>
                  {canCancel && (
                    <button
                      type="button"
                      className="btn-secondary btn-sm"
                      title="Cancelar comanda completa con motivo obligatorio"
                      onClick={() => handleCancelOrder(order)}
                    >
                      Cancelar comanda
                    </button>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
