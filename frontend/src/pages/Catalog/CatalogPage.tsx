import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { UserRole } from "../../api/auth";
import {
  createCategory,
  createProduct,
  deactivateProduct,
  fetchCategories,
  fetchProducts,
} from "../../api/catalog";

interface CatalogPageProps {
  token: string;
  role: UserRole;
}

const currencyFormatter = new Intl.NumberFormat("es-BO", {
  style: "currency",
  currency: "BOB",
});

export function CatalogPage({ token, role }: CatalogPageProps) {
  const queryClient = useQueryClient();
  const canEdit = role === "owner" || role === "manager";

  const [search, setSearch] = useState("");
  const [selectedCategoryId, setSelectedCategoryId] = useState<number | null>(null);
  const [onlyBeverages, setOnlyBeverages] = useState(false);

  const [newCategoryName, setNewCategoryName] = useState("");
  const [newName, setNewName] = useState("");
  const [newSku, setNewSku] = useState("");
  const [newPrice, setNewPrice] = useState("");
  const [newCost, setNewCost] = useState("0.00");
  const [newCategoryId, setNewCategoryId] = useState<string>("");
  const [newIsBeverage, setNewIsBeverage] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const categoriesQuery = useQuery({
    queryKey: ["categories"],
    queryFn: () => fetchCategories(token),
  });

  const productsQuery = useQuery({
    queryKey: ["products", search, selectedCategoryId, onlyBeverages],
    queryFn: () =>
      fetchProducts(token, {
        q: search,
        categoryId: selectedCategoryId,
        onlyBeverages,
      }),
  });

  const createCategoryMutation = useMutation({
    mutationFn: (name: string) => createCategory(token, { name }),
    onSuccess: () => {
      setNewCategoryName("");
      queryClient.invalidateQueries({ queryKey: ["categories"] });
    },
    onError: (err: Error) => setFormError(err.message),
  });

  const createProductMutation = useMutation({
    mutationFn: () =>
      createProduct(token, {
        category_id: Number(newCategoryId || categoriesQuery.data?.[0]?.id),
        name: newName,
        sku: newSku || undefined,
        price: newPrice,
        cost: newCost || "0.00",
        is_beverage: newIsBeverage,
      }),
    onSuccess: () => {
      setNewName("");
      setNewSku("");
      setNewPrice("");
      setNewCost("0.00");
      setNewIsBeverage(false);
      setFormError(null);
      queryClient.invalidateQueries({ queryKey: ["products"] });
    },
    onError: (err: Error) => setFormError(err.message),
  });

  const deactivateMutation = useMutation({
    mutationFn: (id: number) => deactivateProduct(token, id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["products"] }),
  });

  const handleCategorySubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!newCategoryName.trim()) return;
    setFormError(null);
    createCategoryMutation.mutate(newCategoryName.trim());
  };

  const handleProductSubmit = (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    createProductMutation.mutate();
  };

  const categories = categoriesQuery.data ?? [];
  const products = productsQuery.data ?? [];

  return (
    <div className="catalog-layout">
      <section className="status-card">
        <div className="catalog-filters">
          <input
            type="search"
            className="search-input"
            placeholder="Buscar producto (ej. cafe, limonada)..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />

          <select
            value={selectedCategoryId ?? ""}
            onChange={(e) =>
              setSelectedCategoryId(e.target.value ? Number(e.target.value) : null)
            }
          >
            <option value="">Todas las categorías</option>
            {categories.map((cat) => (
              <option key={cat.id} value={cat.id}>
                {cat.name}
              </option>
            ))}
          </select>

          <label className="checkbox-inline">
            <input
              type="checkbox"
              checked={onlyBeverages}
              onChange={(e) => setOnlyBeverages(e.target.checked)}
            />
            <span>Solo bebidas</span>
          </label>
        </div>

        {productsQuery.isLoading && <p>Cargando productos...</p>}
        {productsQuery.isError && <p className="status-error">Error al cargar productos.</p>}

        {!productsQuery.isLoading && products.length === 0 && (
          <p className="muted-text">No hay productos que coincidan con los filtros.</p>
        )}

        {products.length > 0 && (
          <table className="data-table">
            <thead>
              <tr>
                <th>Producto</th>
                <th>SKU</th>
                <th>Tipo</th>
                <th>Precio</th>
                <th>Costo</th>
                {canEdit && <th>Acciones</th>}
              </tr>
            </thead>
            <tbody>
              {products.map((product) => (
                <tr key={product.id}>
                  <td>{product.name}</td>
                  <td>{product.sku ?? "—"}</td>
                  <td>{product.is_beverage ? "Bebida" : "Plato"}</td>
                  <td>{currencyFormatter.format(Number(product.price))}</td>
                  <td>{currencyFormatter.format(Number(product.cost))}</td>
                  {canEdit && (
                    <td>
                      <button
                        type="button"
                        className="btn-secondary btn-sm"
                        onClick={() => deactivateMutation.mutate(product.id)}
                      >
                        Desactivar
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {canEdit && (
        <section className="status-card catalog-forms">
          <h2>Gestión de Catálogo</h2>
          {formError && <p className="status-error">{formError}</p>}

          <form onSubmit={handleCategorySubmit} className="inline-form">
            <input
              type="text"
              placeholder="Nueva categoría..."
              value={newCategoryName}
              onChange={(e) => setNewCategoryName(e.target.value)}
            />
            <button type="submit" className="btn-secondary">
              Agregar categoría
            </button>
          </form>

          <form onSubmit={handleProductSubmit} className="product-form">
            <select
              value={newCategoryId || String(categories[0]?.id ?? "")}
              onChange={(e) => setNewCategoryId(e.target.value)}
              required
            >
              {categories.map((cat) => (
                <option key={cat.id} value={cat.id}>
                  {cat.name}
                </option>
              ))}
            </select>
            <input
              type="text"
              placeholder="Nombre del producto"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              required
            />
            <input
              type="text"
              placeholder="SKU (opcional)"
              value={newSku}
              onChange={(e) => setNewSku(e.target.value)}
            />
            <input
              type="number"
              step="0.01"
              min="0.01"
              placeholder="Precio"
              value={newPrice}
              onChange={(e) => setNewPrice(e.target.value)}
              required
            />
            <input
              type="number"
              step="0.01"
              min="0.00"
              placeholder="Costo"
              value={newCost}
              onChange={(e) => setNewCost(e.target.value)}
            />
            <label className="checkbox-inline">
              <input
                type="checkbox"
                checked={newIsBeverage}
                onChange={(e) => setNewIsBeverage(e.target.checked)}
              />
              <span>Es bebida</span>
            </label>
            <button type="submit" className="btn-primary">
              Crear producto
            </button>
          </form>
        </section>
      )}
    </div>
  );
}
