import { useEffect, useState } from "react";
import { mediaUrl } from "../lib/format";

export function Gallery({ images, title }: { images: string[]; title: string }) {
  const list = images.length ? images : [""];
  const [idx, setIdx] = useState(0);
  useEffect(() => {
    setIdx(0);
  }, [images.join("|")]);
  const current = list[Math.min(idx, list.length - 1)];
  return (
    <div className="gallery">
      <div className="gallery-main">
        <img src={mediaUrl(current)} alt={`${title} — image ${idx + 1} of ${list.length}`} />
      </div>
      {list.length > 1 && (
        <div className="gallery-thumbs" role="group" aria-label="Product images">
          {list.map((src, i) => (
            <button
              key={`${src}-${i}`}
              type="button"
              className={i === idx ? "active" : ""}
              aria-label={`Show image ${i + 1}`}
              aria-pressed={i === idx}
              onClick={() => setIdx(i)}
            >
              <img src={mediaUrl(src)} alt="" loading="lazy" />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
