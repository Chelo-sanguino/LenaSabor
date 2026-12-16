export interface Category {
  id: number;
  branch_id: number;
  name: string;
  description: string | null;
  sort_order: number;
  active: boolean;
}

export interface ProductModifier {
  id: number;
  branch_id: number;
  product_id: number;
  name: string;
  price_delta: string;
  active: boolean;
}

export interface Product {
  id: number;
  branch_id: number;
  category_id: number;
  name: string;
  sku: string | null;
  description: string | null;
  price: string;
  cost: string;
  is_beverage: boolean;
  active: boolean;
  modifiers: ProductModifier[];
}

export interface CreateCategoryPayload {
  name: string;
  description?: string;
  sort_order?: number;
}

export interface CreateProductPayload {
  category_id: number;
  name: string;
  sku?: string;
  price: string;
  cost: string;
  is_beverage: boolean;
}

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:18000/api/v1";

function authHeaders(token: string): HeadersInit {
  return {
    Authorization: `Bearer ${token}`,
    "Content-Type": "application/json",
  };
}

export async function fetchCategories(token: string): Promise<Category[]> {
  const res = await fetch(`${API_BASE_URL}/categories`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error("No se pudieron cargar las categorías");
  return (await res.json()) as Category[];
}

export async function createCategory(
  token: string,
  payload: CreateCategoryPayload,
): Promise<Category> {
  const res = await fetch(`${API_BASE_URL}/categories`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error("No se pudo crear la categoría");
  return (await res.json()) as Category;
}

export async function fetchProducts(
  token: string,
  params: { q?: string; categoryId?: number | null; onlyBeverages?: boolean },
): Promise<Product[]> {
  const query = new URLSearchParams();
  if (params.q && params.q.trim()) query.set("q", params.q.trim());
  if (params.categoryId) query.set("category_id", String(params.categoryId));
  if (params.onlyBeverages) query.set("is_beverage", "true");
  const qs = query.toString();
  const res = await fetch(`${API_BASE_URL}/products${qs ? `?${qs}` : ""}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error("No se pudieron cargar los productos");
  return (await res.json()) as Product[];
}

export async function createProduct(
  token: string,
  payload: CreateProductPayload,
): Promise<Product> {
  const res = await fetch(`${API_BASE_URL}/products`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error("No se pudo crear el producto");
  return (await res.json()) as Product;
}

export async function deactivateProduct(token: string, productId: number): Promise<Product> {
  const res = await fetch(`${API_BASE_URL}/products/${productId}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error("No se pudo desactivar el producto");
  return (await res.json()) as Product;
}
