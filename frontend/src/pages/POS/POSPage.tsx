import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchProducts, type Product } from "../../api/catalog";
import {
  addOrderItem,
  cancelOrderItem,
  createOrder,
  fetchOrders,
  removeOpenOrderItem,
  transitionOrderStatus,
  updateOrderItemQty,
  type Order,
  type OrderChannel,
  type OrderStatus,
} from "../../api/orders";

interface POSPageProps {
  token: string;
  selectedOrderId: number | null;
  onSelectOrderId: (orderId: number | null) => void;
}

const currencyFormatter = new Intl.NumberFormat("es-BO", {
  style: "currency",
  currency: "BOB",
});

const STATUS_LABELS: Record<OrderStatus, string> = {
  open: "Abierta",
  sent_to_kitchen: "En cocina",
  ready: "Lista",
  delivered: "Entregada",
  paid: "Pagada",
  cancelled: "Cancelada",
};

const CHANNEL_LABELS: Record<OrderChannel, string> = {
  dine_in: "Mesa",
  takeout: "Para llevar",
  delivery: "Delivery",
};

export function POSPage({ token, selectedOrderId, onSelectOrderId }: POSPageProps) {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [onlyBeverages, setOnlyBeverages] = useState(false);
  const [newChannel, setNewChannel] = useState<OrderChannel>("dine_in");
  const [newTableLabel, setNewTableLabel] = useState("");
  const [posError, setPosError] = useState<string | null>(null);

  const productsQuery = useQuery({
    queryKey: ["pos-products", search, onlyBeverages],
    queryFn: () => fetchProducts(token, { q: search, onlyBeverages }),
  });

  const ordersQuery = useQuery({
    queryKey: ["orders"],
    queryFn: () => fetchOrders(token),
  });

  const orders = ordersQuery.data ?? [];
  const activeOrder: Order | null =
    orders.find((o) => o.id === selectedOrderId) ?? orders[0] ?? null;

  const syncOrder = (updated: Order) => {
    setPosError(null);
    onSelectOrderId(updated.id);
    queryClient.invalidateQueries({ queryKey: ["orders"] });
  };

  const createOrderMutation = useMutation({
    mutationFn: () =>
      createOrder(token, {
        channel: newChannel,
        table_label: newTableLabel.trim() || undefined,
      }),
    onSuccess: (created) => {
      setNewTableLabel("");
      syncOrder(created);
    },
    onError: (err: Error) => setPosError(err.message),
  });

  const addItemMutation = useMutation({
    mutationFn: async (product: Product) => {
      let targetOrderId = activeOrder?.id;
      if (
        !activeOrder ||
        (activeOrder.status !== "open" && activeOrder.status !== "sent_to_kitchen")
      ) {
        const created = await createOrder(token, { channel: newChannel });
        targetOrderId = created.id;
      }
      return addOrderItem(token, targetOrderId!, { product_id: product.id, quantity: 1 });
    },
    onSuccess: syncOrder,
    onError: (err: Error) => setPosError(err.message),
  });

  const updateQtyMutation = useMutation({
    mutationFn: (vars: { orderId: number; itemId: number; quantity: number }) =>
      updateOrderItemQty(token, vars.orderId, vars.itemId, vars.quantity),
    onSuccess: syncOrder,
    onError: (err: Error) => setPosError(err.message),
  });

  const removeItemMutation = useMutation({
    mutationFn: (vars: { orderId: number; itemId: number }) =>
      removeOpenOrderItem(token, vars.orderId, vars.itemId),
    onSuccess: syncOrder,
    onError: (err: Error) => setPosError(err.message),
  });

  const cancelItemMutation = useMutation({
    mutationFn: (vars: { orderId: number; itemId: number; reason: string }) =>
      cancelOrderItem(token, vars.orderId, vars.itemId, vars.reason),
    onSuccess: syncOrder,
    onError: (err: Error) => setPosError(err.message),
  });

  const statusMutation = useMutation({
    mutationFn: (vars: { orderId: number; status: OrderStatus }) =>
      transitionOrderStatus(token, vars.orderId, vars.status),
    onSuccess: syncOrder,
    onError: (err: Error) => setPosError(err.message),
  });

  const handleNewOrder = (e: FormEvent) => {
    e.preventDefault();
    createOrderMutation.mutate();
  };

  const handleCancelItem = (orderId: number, itemId: number, name: string) => {
    const reason = window.prompt(`Motivo obligatorio para cancelar "${name}":`);
    if (!reason || !reason.trim()) return;
    cancelItemMutation.mutate({ orderId, itemId, reason: reason.trim() });
  };

  const products = productsQuery.data ?? [];

  return (
    <div className="pos-grid">
      <section className="status-card pos-catalog">
        <h2>Productos disponibles</h2>
        <div className="catalog-filters">
          <input
            type="search"
            className="search-input"
            placeholder="Buscar en POS..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <label className="checkbox-inline">
            <input
              type="checkbox"
              checked={onlyBeverages}
              onChange={(e) => setOnlyBeverages(e.target.checked)}
            />
            <span>Solo bebidas</span>
          </label>
        </div>

        <div className="pos-products-grid">
          {products.map((product) => (
            <button
              key={product.id}
              type="button"
              className="pos-product-tile"
              title={`Agregar ${product.name} al carrito`}
              onClick={() => addItemMutation.mutate(product)}
            >
              <strong>{product.name}</strong>
              <span className="muted-text">{product.is_beverage ? "Bebida" : "Plato"}</span>
              <span className="pos-price">{currencyFormatter.format(Number(product.price))}</span>
            </button>
          ))}
        </div>
      </section>

      <section className="status-card pos-cart">
        <h2>Carrito / Comanda</h2>

        <form onSubmit={handleNewOrder} className="inline-form">
          <select
            aria-label="Canal de venta"
            value={newChannel}
            onChange={(e) => setNewChannel(e.target.value as OrderChannel)}
          >
            <option value="dine_in">Mesa</option>
            <option value="takeout">Para llevar</option>
            <option value="delivery">Delivery</option>
          </select>
          <input
            type="text"
            placeholder="Mesa o referencia..."
            value={newTableLabel}
            onChange={(e) => setNewTableLabel(e.target.value)}
          />
          <button
            type="submit"
            className="btn-primary btn-sm"
            title="Crear nueva comanda vacía"
          >
            Nueva comanda
          </button>
        </form>

        {orders.length > 0 && (
          <div className="order-selector">
            <label className="form-field">
              <span>Comanda activa</span>
              <select
                value={activeOrder?.id ?? ""}
                onChange={(e) => onSelectOrderId(Number(e.target.value))}
              >
                {orders.map((order) => (
                  <option key={order.id} value={order.id}>
                    #{order.id} · {CHANNEL_LABELS[order.channel]}
                    {order.table_label ? ` (${order.table_label})` : ""} ·{" "}
                    {STATUS_LABELS[order.status]}
                  </option>
                ))}
              </select>
            </label>
          </div>
        )}

        {posError && <p className="status-error">{posError}</p>}

        {!activeOrder ? (
          <p className="muted-text">Crea una comanda o haz clic en un producto para empezar.</p>
        ) : (
          <div className="cart-detail">
            <div className="cart-meta">
              <span>
                Orden <strong>#{activeOrder.id}</strong>
              </span>
              <span className="role-badge">{STATUS_LABELS[activeOrder.status]}</span>
            </div>

            {activeOrder.items.length === 0 ? (
              <p className="muted-text">El carrito está vacío.</p>
            ) : (
              <ul className="cart-items-list">
                {activeOrder.items.map((item) => {
                  const isCancelled = item.status === "cancelled";
                  return (
                    <li
                      key={item.id}
                      className={isCancelled ? "cart-item cancelled" : "cart-item"}
                    >
                      <div>
                        <strong>{item.product_name_snapshot}</strong>
                        <div className="muted-text">
                          {item.quantity} ×{" "}
                          {currencyFormatter.format(Number(item.unit_price_snapshot))} ={" "}
                          {currencyFormatter.format(Number(item.subtotal))}
                        </div>
                      </div>

                      {!isCancelled && activeOrder.status === "open" && (
                        <div className="cart-item-actions">
                          <button
                            type="button"
                            className="btn-secondary btn-sm"
                            title="Disminuir cantidad"
                            disabled={item.quantity <= 1}
                            onClick={() =>
                              updateQtyMutation.mutate({
                                orderId: activeOrder.id,
                                itemId: item.id,
                                quantity: item.quantity - 1,
                              })
                            }
                          >
                            -
                          </button>
                          <button
                            type="button"
                            className="btn-secondary btn-sm"
                            title="Aumentar cantidad"
                            onClick={() =>
                              updateQtyMutation.mutate({
                                orderId: activeOrder.id,
                                itemId: item.id,
                                quantity: item.quantity + 1,
                              })
                            }
                          >
                            +
                          </button>
                          <button
                            type="button"
                            className="btn-secondary btn-sm"
                            title="Quitar ítem del carrito"
                            onClick={() =>
                              removeItemMutation.mutate({
                                orderId: activeOrder.id,
                                itemId: item.id,
                              })
                            }
                          >
                            Quitar
                          </button>
                        </div>
                      )}

                      {!isCancelled &&
                        activeOrder.status !== "open" &&
                        activeOrder.status !== "paid" &&
                        activeOrder.status !== "cancelled" && (
                          <button
                            type="button"
                            className="btn-secondary btn-sm"
                            title="Cancelar ítem con motivo obligatorio"
                            onClick={() =>
                              handleCancelItem(
                                activeOrder.id,
                                item.id,
                                item.product_name_snapshot,
                              )
                            }
                          >
                            Cancelar ítem
                          </button>
                        )}
                    </li>
                  );
                })}
              </ul>
            )}

            <div className="cart-total">
              <span>Total:</span>
              <strong>{currencyFormatter.format(Number(activeOrder.total))}</strong>
            </div>

            <div className="cart-status-actions">
              {activeOrder.status === "open" && (
                <button
                  type="button"
                  className="btn-primary btn-sm"
                  title="Enviar comanda a cocina"
                  onClick={() =>
                    statusMutation.mutate({
                      orderId: activeOrder.id,
                      status: "sent_to_kitchen",
                    })
                  }
                >
                  Enviar a cocina
                </button>
              )}
              {activeOrder.status === "sent_to_kitchen" && (
                <button
                  type="button"
                  className="btn-primary btn-sm"
                  title="Marcar comanda como lista"
                  onClick={() =>
                    statusMutation.mutate({ orderId: activeOrder.id, status: "ready" })
                  }
                >
                  Marcar lista
                </button>
              )}
              {activeOrder.status === "ready" && (
                <button
                  type="button"
                  className="btn-primary btn-sm"
                  title="Marcar comanda como entregada"
                  onClick={() =>
                    statusMutation.mutate({ orderId: activeOrder.id, status: "delivered" })
                  }
                >
                  Entregar
                </button>
              )}
              {(activeOrder.status === "open" || activeOrder.status === "delivered") && (
                <button
                  type="button"
                  className="btn-primary btn-sm"
                  title="Marcar orden como pagada"
                  onClick={() =>
                    statusMutation.mutate({ orderId: activeOrder.id, status: "paid" })
                  }
                >
                  Cobrar / Pagada
                </button>
              )}
            </div>

            {activeOrder.edits.length > 0 && (
              <div className="audit-box">
                <h3>Auditoría de ediciones</h3>
                <ul>
                  {activeOrder.edits.map((edit) => (
                    <li key={edit.id}>
                      <strong>{edit.action}</strong>: {edit.reason}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
