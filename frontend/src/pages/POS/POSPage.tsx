import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchProducts, type Product } from "../../api/catalog";
import {
  addOrderItem,
  cancelOrderItem,
  createOrder,
  fetchOrders,
  openTicketPdf,
  payOrder,
  removeOpenOrderItem,
  transitionOrderStatus,
  updateOrderItemQty,
  type Order,
  type OrderChannel,
  type OrderStatus,
  type PaymentMethod,
} from "../../api/orders";

interface POSPageProps {
  token: string;
  selectedOrderId: number | null;
  onSelectOrderId: (orderId: number | null) => void;
}

interface DraftCartItem {
  product: Product;
  quantity: number;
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

export function POSPage({ token, selectedOrderId, onSelectOrderId }: POSPageProps) {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [onlyBeverages, setOnlyBeverages] = useState(false);

  // Carrito local (borrador): no consume número de comanda hasta confirmar
  const [draftItems, setDraftItems] = useState<DraftCartItem[]>([]);
  const [draftChannel, setDraftChannel] = useState<OrderChannel>("dine_in");
  const [draftTableLabel, setDraftTableLabel] = useState("");
  const [paymentMethod, setPaymentMethod] = useState<PaymentMethod>("cash");
  const [receivedAmount, setReceivedAmount] = useState("");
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
    selectedOrderId !== null ? (orders.find((o) => o.id === selectedOrderId) ?? null) : null;

  const syncOrder = (updated: Order) => {
    setPosError(null);
    onSelectOrderId(updated.id);
    queryClient.invalidateQueries({ queryKey: ["orders"] });
  };

  // Agregar producto: al carrito local si es pedido nuevo, o a la comanda si se está editando una
  const addExistingItemMutation = useMutation({
    mutationFn: (vars: { orderId: number; productId: number }) =>
      addOrderItem(token, vars.orderId, { product_id: vars.productId, quantity: 1 }),
    onSuccess: syncOrder,
    onError: (err: Error) => setPosError(err.message),
  });

  const handleProductClick = (product: Product) => {
    setPosError(null);
    if (activeOrder) {
      if (activeOrder.status !== "open" && activeOrder.status !== "pending_payment") {
        setPosError("Esta comanda ya está cerrada. Haz clic en 'Nuevo carrito' para otra venta.");
        return;
      }
      addExistingItemMutation.mutate({ orderId: activeOrder.id, productId: product.id });
      return;
    }

    setDraftItems((prev) => {
      const existing = prev.find((item) => item.product.id === product.id);
      if (existing) {
        return prev.map((item) =>
          item.product.id === product.id ? { ...item, quantity: item.quantity + 1 } : item,
        );
      }
      return [...prev, { product, quantity: 1 }];
    });
  };

  const updateDraftQty = (productId: number, delta: number) => {
    setDraftItems((prev) =>
      prev
        .map((item) =>
          item.product.id === productId ? { ...item, quantity: item.quantity + delta } : item,
        )
        .filter((item) => item.quantity > 0),
    );
  };

  const removeDraftItem = (productId: number) => {
    setDraftItems((prev) => prev.filter((item) => item.product.id !== productId));
  };

  const confirmDraftMutation = useMutation({
    mutationFn: async (vars: { targetStatus: "pending_payment" | "paid"; markPrinted: boolean }) => {
      if (draftItems.length === 0) {
        throw new Error("Agrega al menos un producto al carrito");
      }
      const created = await createOrder(token, {
        channel: draftChannel,
        table_label: draftTableLabel.trim() || undefined,
      });
      for (const item of draftItems) {
        await addOrderItem(token, created.id, {
          product_id: item.product.id,
          quantity: item.quantity,
        });
      }
      if (vars.targetStatus === "paid") {
        return payOrder(
          token,
          created.id,
          {
            method: paymentMethod,
            received_amount: receivedAmount.trim() || undefined,
          },
          crypto.randomUUID(),
        );
      }
      return transitionOrderStatus(token, created.id, vars.targetStatus, vars.markPrinted);
    },
    onSuccess: (created) => {
      setDraftItems([]);
      setDraftTableLabel("");
      setReceivedAmount("");
      onSelectOrderId(null);
      queryClient.invalidateQueries({ queryKey: ["orders"] });
      const printedMsg = created.printed_at ? " (impresa)" : "";
      setPosError(
        `Comanda #${created.id} registrada como ${STATUS_LABELS[created.status]}${printedMsg}.`,
      );
    },
    onError: (err: Error) => setPosError(err.message),
  });

  const payExistingMutation = useMutation({
    mutationFn: (orderId: number) =>
      payOrder(
        token,
        orderId,
        {
          method: paymentMethod,
          received_amount: receivedAmount.trim() || undefined,
        },
        crypto.randomUUID(),
      ),
    onSuccess: (updated) => {
      setReceivedAmount("");
      syncOrder(updated);
    },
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
    mutationFn: (vars: { orderId: number; status: OrderStatus; markPrinted?: boolean }) =>
      transitionOrderStatus(token, vars.orderId, vars.status, vars.markPrinted ?? false),
    onSuccess: syncOrder,
    onError: (err: Error) => setPosError(err.message),
  });

  const handleCancelItem = (orderId: number, itemId: number, name: string) => {
    const reason = window.prompt(`Motivo obligatorio para cancelar "${name}":`);
    if (!reason || !reason.trim()) return;
    cancelItemMutation.mutate({ orderId, itemId, reason: reason.trim() });
  };

  const draftTotal = draftItems.reduce(
    (acc, item) => acc + Number(item.product.price) * item.quantity,
    0,
  );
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
              onClick={() => handleProductClick(product)}
            >
              <strong>{product.name}</strong>
              <span className="muted-text">{product.is_beverage ? "Bebida" : "Plato"}</span>
              <span className="pos-price">{currencyFormatter.format(Number(product.price))}</span>
            </button>
          ))}
        </div>
      </section>

      <section className="status-card pos-cart">
        <div className="cart-meta">
          <h2>{activeOrder ? `Comanda #${activeOrder.id}` : "Carrito (Nuevo Pedido)"}</h2>
          {activeOrder && (
            <button
              type="button"
              className="btn-secondary btn-sm"
              title="Volver a un carrito limpio para un nuevo cliente"
              onClick={() => {
                onSelectOrderId(null);
                setPosError(null);
              }}
            >
              Nuevo carrito
            </button>
          )}
        </div>

        {posError && (
          <p className={posError.startsWith("Comanda #") ? "status-ok" : "status-error"}>
            {posError}
          </p>
        )}

        {!activeOrder ? (
          <div className="cart-detail">
            <div className="inline-form">
              <select
                aria-label="Canal de venta"
                value={draftChannel}
                onChange={(e) => setDraftChannel(e.target.value as OrderChannel)}
              >
                <option value="dine_in">Para mesa</option>
                <option value="takeout">Para recoger</option>
                <option value="delivery">Delivery</option>
              </select>
              <input
                type="text"
                placeholder="Mesa o referencia..."
                value={draftTableLabel}
                onChange={(e) => setDraftTableLabel(e.target.value)}
              />
            </div>

            {draftItems.length === 0 ? (
              <p className="muted-text">
                Haz clic en los productos para armar el carrito. El número de comanda se asignará al
                enviar a cocina o cobrar.
              </p>
            ) : (
              <>
                <ul className="cart-items-list">
                  {draftItems.map((item) => (
                    <li key={item.product.id} className="cart-item">
                      <div>
                        <strong>{item.product.name}</strong>
                        <div className="muted-text">
                          {item.quantity} × {currencyFormatter.format(Number(item.product.price))} ={" "}
                          {currencyFormatter.format(Number(item.product.price) * item.quantity)}
                        </div>
                      </div>
                      <div className="cart-item-actions">
                        <button
                          type="button"
                          className="btn-secondary btn-sm"
                          title="Disminuir cantidad"
                          onClick={() => updateDraftQty(item.product.id, -1)}
                        >
                          -
                        </button>
                        <button
                          type="button"
                          className="btn-secondary btn-sm"
                          title="Aumentar cantidad"
                          onClick={() => updateDraftQty(item.product.id, 1)}
                        >
                          +
                        </button>
                        <button
                          type="button"
                          className="btn-secondary btn-sm"
                          title="Eliminar producto del carrito"
                          onClick={() => removeDraftItem(item.product.id)}
                        >
                          Quitar
                        </button>
                      </div>
                    </li>
                  ))}
                </ul>

                <div className="cart-total">
                  <span>Total:</span>
                  <strong>{currencyFormatter.format(draftTotal)}</strong>
                </div>

                <div className="inline-form">
                  <select
                    aria-label="Método de pago"
                    value={paymentMethod}
                    onChange={(e) => setPaymentMethod(e.target.value as PaymentMethod)}
                  >
                    <option value="cash">Efectivo</option>
                    <option value="qr">QR</option>
                    <option value="card">Tarjeta</option>
                  </select>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    placeholder="Monto recibido (opcional)"
                    value={receivedAmount}
                    onChange={(e) => setReceivedAmount(e.target.value)}
                  />
                </div>

                <div className="cart-status-actions">
                  <button
                    type="button"
                    className="btn-primary btn-sm"
                    title="Crear comanda, marcarla impresa automáticamente y dejarla por cobrar"
                    disabled={confirmDraftMutation.isPending}
                    onClick={() =>
                      confirmDraftMutation.mutate({
                        targetStatus: "pending_payment",
                        markPrinted: true,
                      })
                    }
                  >
                    Enviar a cocina
                  </button>
                  <button
                    type="button"
                    className="btn-secondary btn-sm"
                    title="Crear comanda en estado Por cobrar sin imprimir"
                    disabled={confirmDraftMutation.isPending}
                    onClick={() =>
                      confirmDraftMutation.mutate({
                        targetStatus: "pending_payment",
                        markPrinted: false,
                      })
                    }
                  >
                    Por cobrar
                  </button>
                  <button
                    type="button"
                    className="btn-primary btn-sm"
                    title="Crear comanda y marcarla como pagada"
                    disabled={confirmDraftMutation.isPending}
                    onClick={() =>
                      confirmDraftMutation.mutate({
                        targetStatus: "paid",
                        markPrinted: false,
                      })
                    }
                  >
                    Pagada
                  </button>
                </div>
              </>
            )}
          </div>
        ) : (
          <div className="cart-detail">
            <div className="cart-meta">
              <span>
                {CHANNEL_LABELS[activeOrder.channel]}
                {activeOrder.table_label ? ` (${activeOrder.table_label})` : ""}
              </span>
              <span className="role-badge">{STATUS_LABELS[activeOrder.status]}</span>
            </div>

            {activeOrder.items.length === 0 ? (
              <p className="muted-text">La comanda no tiene ítems activos.</p>
            ) : (
              <ul className="cart-items-list">
                {activeOrder.items
                  .filter(
                    (item) => !(activeOrder.status === "open" && item.status === "cancelled"),
                  )
                  .map((item) => {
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

            {(activeOrder.status === "open" || activeOrder.status === "pending_payment") && (
              <div className="inline-form">
                <select
                  aria-label="Método de pago"
                  value={paymentMethod}
                  onChange={(e) => setPaymentMethod(e.target.value as PaymentMethod)}
                >
                  <option value="cash">Efectivo</option>
                  <option value="qr">QR</option>
                  <option value="card">Tarjeta</option>
                </select>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  placeholder="Monto recibido (opcional)"
                  value={receivedAmount}
                  onChange={(e) => setReceivedAmount(e.target.value)}
                />
              </div>
            )}

            <div className="cart-status-actions">
              {activeOrder.status === "open" && (
                <>
                  <button
                    type="button"
                    className="btn-primary btn-sm"
                    title="Enviar a cocina, marcar impresa y pasar a Por cobrar"
                    onClick={() =>
                      statusMutation.mutate({
                        orderId: activeOrder.id,
                        status: "pending_payment",
                        markPrinted: true,
                      })
                    }
                  >
                    Enviar a cocina
                  </button>
                  <button
                    type="button"
                    className="btn-secondary btn-sm"
                    title="Pasar comanda a Por cobrar"
                    onClick={() =>
                      statusMutation.mutate({
                        orderId: activeOrder.id,
                        status: "pending_payment",
                      })
                    }
                  >
                    Por cobrar
                  </button>
                </>
              )}
              {(activeOrder.status === "open" || activeOrder.status === "pending_payment") && (
                <button
                  type="button"
                  className="btn-primary btn-sm"
                  title="Cobrar comanda y generar ticket PDF"
                  disabled={payExistingMutation.isPending}
                  onClick={() => payExistingMutation.mutate(activeOrder.id)}
                >
                  Cobrar / Pagada
                </button>
              )}
              {activeOrder.status === "paid" && (
                <button
                  type="button"
                  className="btn-primary btn-sm"
                  title="Abrir ticket PDF de 80mm"
                  onClick={() => void openTicketPdf(token, activeOrder.id)}
                >
                  Ver Ticket PDF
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
