// Painted sprite atlas shared by the podium, handheld cups and story export.
let pending: Promise<HTMLCanvasElement[]> | undefined;
export function loadAwardParts() {
  return (pending ??= new Promise<HTMLCanvasElement[]>((resolve, reject) => {
    const image = new Image();
    image.src = "/games/awards.png";
    image.onerror = () => {
      pending = undefined;
      reject(Error("gameAssetsFailed"));
    };
    image.onload = () => {
      const parts: HTMLCanvasElement[] = [];
      for (let i = 0; i < 6; i++) {
        const w = image.naturalWidth / 3,
          h = image.naturalHeight / 2,
          c = document.createElement("canvas");
        c.width = w;
        c.height = h;
        const g = c.getContext("2d")!;
        g.imageSmoothingEnabled = false;
        g.drawImage(
          image,
          (i % 3) * w,
          Math.floor(i / 3) * h,
          w,
          h,
          0,
          0,
          w,
          h,
        );
        const data = g.getImageData(0, 0, w, h);
        let left = w,
          top = h,
          right = 0,
          bottom = 0;
        for (let y = 0; y < h; y++)
          for (let x = 0; x < w; x++) {
            const p = (y * w + x) * 4;
            if (data.data[p + 3] < 100) data.data[p + 3] = 0;
            else {
              left = Math.min(left, x);
              right = Math.max(right, x);
              top = Math.min(top, y);
              bottom = Math.max(bottom, y);
            }
          }
        g.putImageData(data, 0, 0);
        const part = document.createElement("canvas");
        part.width = right - left + 1;
        part.height = bottom - top + 1;
        part
          .getContext("2d")!
          .drawImage(
            c,
            left,
            top,
            part.width,
            part.height,
            0,
            0,
            part.width,
            part.height,
          );
        parts.push(part);
      }
      resolve(parts);
    };
  }));
}
