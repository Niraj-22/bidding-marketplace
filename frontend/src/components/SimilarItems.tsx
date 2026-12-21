import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import type { ProductCard } from "../lib/types";
import { ProductCardView } from "./ProductCard";

export function SimilarItems({ productId }: { productId: number }) {
  const { data, loading } = useAsync<ProductCard[]>((s) => api.similar(productId, s), [productId]);
  if (!loading && (!data || data.length === 0)) return null; // optional section: hide on failure/empty
  return (
    <section aria-labelledby="similar-h" className="similar">
      <h2 id="similar-h">Similar items</h2>
      {loading ? (
        <div className="row-scroll" aria-hidden="true">
          {[0, 1, 2, 3].map((i) => (
            <div className="card skeleton-card" key={i}>
              <div className="skeleton card-img" />
              <div className="card-body">
                <div className="skeleton line" />
                <div className="skeleton line short" />
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="row-scroll">
          {data?.map((c) => (
            <ProductCardView key={c.id} card={c} />
          ))}
        </div>
      )}
    </section>
  );
}
