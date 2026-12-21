/* ============================================================
   FURIX SELECTS — export worker
   解码 / 缩放 / 水印 / 拼图 都在这里做，不占主线程。
   ============================================================ */

const workerVersion = new URL(self.location.href).searchParams.get("v") || "";
importScripts("core.js" + (workerVersion ? "?v=" + encodeURIComponent(workerVersion) : ""));

const F = self.Furix;
const logoCache = new Map();

function dataUrlToBlob(dataUrl) {
  const match = /^data:([^;,]*)(;base64)?,(.*)$/.exec(String(dataUrl || ""));
  if (!match) return null;
  const type = match[1] || "application/octet-stream";
  let bytes;
  if (match[2]) {
    const bin = atob(match[3]);
    bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i += 1) bytes[i] = bin.charCodeAt(i);
  } else {
    bytes = new TextEncoder().encode(decodeURIComponent(match[3]));
  }
  return new Blob([bytes], { type: type });
}

async function bitmapForLogo(dataUrl) {
  if (!dataUrl) return null;
  if (logoCache.has(dataUrl)) return logoCache.get(dataUrl);
  const blob = dataUrlToBlob(dataUrl);
  let bitmap = null;
  if (blob) {
    try {
      bitmap = await createImageBitmap(blob, { imageOrientation: "from-image" });
    } catch (err) {
      try {
        bitmap = await createImageBitmap(blob);
      } catch (err2) {
        bitmap = null;
      }
    }
  }
  if (logoCache.size > 8) logoCache.clear();
  logoCache.set(dataUrl, bitmap);
  return bitmap;
}

async function watermarkOptionsForWorker(options) {
  const out = Object.assign({}, options || {});
  const logoData = out.logoData || "";
  delete out.logoData;
  if (logoData) {
    out.logo = await bitmapForLogo(logoData);
  } else if (!out.logo) {
    out.logo = null;
  }
  return out;
}

async function handleTask(task) {
  const type = task && task.type;
  if (type === "convert") {
    return await F.convertImage(
      task.file,
      task.format,
      task.maxEdge,
      task.quality,
      { rotation: task.rotation, mirror: task.mirror }
    );
  }
  if (type === "watermark") {
    const opts = await watermarkOptionsForWorker(task.options);
    return await F.watermarkBlob(task.file, opts);
  }
  if (type === "collage") {
    const options = Object.assign({}, task.options || {});
    if (options.watermark) {
      options.watermark = await watermarkOptionsForWorker(options.watermark);
    }
    return await F.collageBlob(task.items || [], options);
  }
  throw new Error("未知导出任务类型：" + type);
}

self.onmessage = async (event) => {
  const data = event.data || {};
  const id = data.id;
  try {
    const result = await handleTask(data.task);
    self.postMessage({ id: id, ok: true, result: result });
  } catch (err) {
    self.postMessage({
      id: id,
      ok: false,
      error: err && err.message ? err.message : String(err)
    });
  }
};
