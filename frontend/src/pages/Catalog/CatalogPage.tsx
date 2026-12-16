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

const NEW_CATEGORY_OPTION = "__new__";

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

  const [categorySelection, setCategorySelection] = useState<string>("");
  const [newCategoryName, setNewCategoryName] = useState("");
  const [newName, setNewName] = useState("");
  const [newPrice, setNewPrice] = useState("");
  const [newCost, setNewCost] = useState("0.00");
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

  const categories = categoriesQuery.data ?? [];
  const effectiveCategorySelection =
    categorySelection || (categories[0] ? String(categories[0].id) : NEW_CATEGORY_OPTION);
  const isCreatingNewCategory = effectiveCategorySelection === NEW_CATEGORY_OPTION;

  const createProductMutation = useMutation({
    mutationFn: async () => {
      let targetCategoryId: number;
      if (isCreatingNewCategory) {
        const trimmed = newCategoryName.trim();
        if (!trimmed) {
          throw new Error("Ingresa el nombre de la nueva categoría");
        }
        const createdCategory = await createCategory(token, { name: trimmed });
        targetCategoryId = createdCategory.id;
      } else {
        targetCategoryId = Number(effectiveCategorySelection);
      }

      return createProduct(token, {
        category_id: targetCategoryId,
        name: newName,
        price: newPrice,
        cost: newCost || "0.00",
        is_beverage: newIsBeverage,
      });
    },
    onSuccess: (created) => {
      setCategorySelection(String(created.category_id));
      setNewCategoryName("");
      setNewName("");
      setNewPrice("");
      setNewCost("0.00");
      setNewIsBeverage(false);
      setFormError(null);
      queryClient.invalidateQueries({ queryKey: ["categories"] });
      queryClient.invalidateQueries({ queryKey: ["products"] });
    },
    onError: (err: Error) => setFormError(err.message),
  });

  const deactivateMutation = useMutation({
    mutationFn: (id: number) => deactivateProduct(token, id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["products"] }),
  });

  const handleProductSubmit = (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    createProductMutation.mutate();
  };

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
                        title={`Desactivar ${product.name}`}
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
          <h2>Agregar Producto al Catálogo</h2>
          {formError && <p className="status-error">{formError}</p>}

          <form onSubmit={handleProductSubmit} className="product-form">
            <label className="form-field">
              <span>Categoría</span>
              <select
                value={effectiveCategorySelection}
                onChange={(e) => setCategorySelection(e.target.value)}
                required
              >
                {categories.map((cat) => (
                  <option key={cat.id} value={cat.id}>
                    {cat.name}
                  </option>
                ))}
                <option value={NEW_CATEGORY_OPTION}>+ Nueva categoría...</option>
              </select>
            </label>

            {isCreatingNewCategory && (
              <label className="form-field">
                <span>Nombre de nueva categoría</span>
                <input
                  type="text"
                  placeholder="Ej. Postres"
                  value={newCategoryName}
                  onChange={(e) => setNewCategoryName(e.target.value)}
                  required
                />
              </label>
            )}

            <label className="form-field">
              <span>Nombre del producto</span>
              <input
                type="text"
                placeholder="Ej. Limonada con hierbabuena"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                required
              />
            </label>

            <label className="form-field">
              <span>Precio de venta</span>
              <input
                type="number"
                step="0.01"
                min="0.01"
                placeholder="0.00"
                value={newPrice}
                onChange={(e) => setNewPrice(e.target.value)}
                required
              />
            </label>

            <label className="form-field">
              <span>Costo unitario</span>
              <input
                type="number"
                step="0.01"
                min="0.00"
                placeholder="0.00"
                value={newCost}
                onChange={(e) => setNewCost(e.target.value)}
              />
            </label>

            <label className="form-field checkbox-field">
              <span>Tipo de producto</span>
              <span className="checkbox-inline">
                <input
                  type="checkbox"
                  checked={newIsBeverage}
                  onChange={(e) => setNewIsBeverage(e.target.checked)}
                />
                <span>Es bebida</span>
              </span>
            </label>

            <div className="form-actions">
              <button
                type="submit"
                className="btn-primary"
                title="Guardar nuevo producto en el catálogo"
                disabled={createProductMutation.isPending}
              >
                {createProductMutation.isPending ? "Guardando..." : "Crear producto"}
              </button>
            </div>
          </form>
        </section>
      )}
    </div>
  );
}
