export type OrderChannel = "dine_in" | "takeout" | "delivery";
export type OrderStatus = "open" | "pending_payment" | "paid" | "cancelled";
export type PaymentMethod = "cash" | "qr" | "card";

export interface Payment {
  id: number;
  order_id: number;
  method: PaymentMethod;
  amount: string;
  received_amount: string;
  change_amount: string;
  business_date: string;
  created_at: string;
}

export interface OrderItem {
  id: number;
  order_id: number;
  product_id: number;
  product_name_snapshot: string;
  unit_price_snapshot: string;
  quantity: number;
  subtotal: string;
  notes: string | null;
  status: "active" | "cancelled";
}

export interface OrderItemEdit {
  id: number;
  order_item_id: number;
  edited_by: number;
  action: string;
  reason: string;
  created_at: string;
}

export interface Order {
  id: number;
  branch_id: number;
  created_by: number;
  channel: OrderChannel;
  table_label: string | null;
  notes: string | null;
  status: OrderStatus;
  subtotal: string;
  total: string;
  printed_at: string | null;
  cancel_reason: string | null;
  business_date: string | null;
  created_at: string;
  updated_at: string;
  items: OrderItem[];
  edits: OrderItemEdit[];
  payments: Payment[];
}

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:18000/api/v1";

function authHeaders(token: string): HeadersInit {
  return {
    Authorization: `Bearer ${token}`,
    "Content-Type": "application/json",
  };
}

async function parseApiError(res: Response, fallback: string): Promise<string> {
  try {
    const data = (await res.json()) as { error?: { message?: string } };
    return data.error?.message ?? fallback;
  } catch {
    return fallback;
  }
}

export async function fetchOrders(token: string): Promise<Order[]> {
  const res = await fetch(`${API_BASE_URL}/orders`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error(await parseApiError(res, "Error al cargar órdenes"));
  return (await res.json()) as Order[];
}

export async function createOrder(
  token: string,
  payload: { channel: OrderChannel; table_label?: string },
): Promise<Order> {
  const res = await fetch(`${API_BASE_URL}/orders`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseApiError(res, "No se pudo crear la orden"));
  return (await res.json()) as Order;
}

export async function addOrderItem(
  token: string,
  orderId: number,
  payload: { product_id: number; quantity: number },
): Promise<Order> {
  const res = await fetch(`${API_BASE_URL}/orders/${orderId}/items`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseApiError(res, "No se pudo agregar el producto"));
  return (await res.json()) as Order;
}

export async function updateOrderItemQty(
  token: string,
  orderId: number,
  itemId: number,
  quantity: number,
): Promise<Order> {
  const res = await fetch(`${API_BASE_URL}/orders/${orderId}/items/${itemId}`, {
    method: "PATCH",
    headers: authHeaders(token),
    body: JSON.stringify({ quantity }),
  });
  if (!res.ok) throw new Error(await parseApiError(res, "No se pudo actualizar la cantidad"));
  return (await res.json()) as Order;
}

export async function removeOpenOrderItem(
  token: string,
  orderId: number,
  itemId: number,
): Promise<Order> {
  const res = await fetch(`${API_BASE_URL}/orders/${orderId}/items/${itemId}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error(await parseApiError(res, "No se pudo quitar el ítem"));
  return (await res.json()) as Order;
}

export async function cancelOrderItem(
  token: string,
  orderId: number,
  itemId: number,
  reason: string,
): Promise<Order> {
  const res = await fetch(`${API_BASE_URL}/orders/${orderId}/items/${itemId}/cancel`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({ reason }),
  });
  if (!res.ok) throw new Error(await parseApiError(res, "No se pudo cancelar el ítem"));
  return (await res.json()) as Order;
}

export async function transitionOrderStatus(
  token: string,
  orderId: number,
  status: OrderStatus,
  markPrinted = false,
): Promise<Order> {
  const res = await fetch(`${API_BASE_URL}/orders/${orderId}/status`, {
    method: "PATCH",
    headers: authHeaders(token),
    body: JSON.stringify({ status, mark_printed: markPrinted }),
  });
  if (!res.ok) throw new Error(await parseApiError(res, "No se pudo cambiar el estado"));
  return (await res.json()) as Order;
}

export async function markOrderPrinted(token: string, orderId: number): Promise<Order> {
  const res = await fetch(`${API_BASE_URL}/orders/${orderId}/print`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error(await parseApiError(res, "No se pudo marcar como impresa"));
  return (await res.json()) as Order;
}

export async function cancelFullOrder(
  token: string,
  orderId: number,
  reason: string,
): Promise<Order> {
  const res = await fetch(`${API_BASE_URL}/orders/${orderId}/cancel`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({ reason }),
  });
  if (!res.ok) throw new Error(await parseApiError(res, "No se pudo cancelar la comanda"));
  return (await res.json()) as Order;
}

export async function payOrder(
  token: string,
  orderId: number,
  payload: { method: PaymentMethod; received_amount?: string },
  idempotencyKey: string,
): Promise<Order> {
  const res = await fetch(`${API_BASE_URL}/orders/${orderId}/pay`, {
    method: "POST",
    headers: {
      ...authHeaders(token),
      "Idempotency-Key": idempotencyKey,
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseApiError(res, "No se pudo registrar el pago"));
  return (await res.json()) as Order;
}

export async function openTicketPdf(token: string, orderId: number): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/orders/${orderId}/ticket.pdf`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error(await parseApiError(res, "No se pudo descargar el ticket PDF"));
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  window.open(url, "_blank", "noopener,noreferrer");
}
