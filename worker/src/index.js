// Phục vụ file từ R2 cho người có mã truy cập.
// App gửi mã qua header:  Authorization: Bearer <mã>
// (hoặc ?token=<mã> cho trình phát không gửi được header)

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "Authorization, Range",
  "Access-Control-Expose-Headers": "Content-Length, Content-Range",
};

export default {
  async fetch(request, env, ctx) {
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
    if (request.method !== "GET" && request.method !== "HEAD") {
      return text("Method not allowed", 405);
    }

    const url = new URL(request.url);
    const auth = request.headers.get("Authorization") || "";
    const token = auth.startsWith("Bearer ") ? auth.slice(7) : url.searchParams.get("token");
    const allowed = (env.ACCESS_TOKENS || "").split(",").map((s) => s.trim()).filter(Boolean);
    if (!token || !allowed.includes(token)) return text("Unauthorized", 401);

    const key = decodeURIComponent(url.pathname.replace(/^\/+/, "")) || "catalog.json";
    if (key.includes("..")) return text("Bad request", 400);

    const range = request.headers.get("Range");
    const obj = await env.BUCKET.get(key, range ? { range: request.headers } : {});
    if (!obj) return text("Not found", 404);

    const headers = new Headers(CORS);
    obj.writeHttpMetadata(headers);
    headers.set("ETag", obj.httpEtag);
    headers.set("Accept-Ranges", "bytes");

    let status = 200;
    if (range && obj.range && "offset" in obj.range) {
      const start = obj.range.offset;
      const len = obj.range.length ?? obj.size - start;
      headers.set("Content-Range", `bytes ${start}-${start + len - 1}/${obj.size}`);
      headers.set("Content-Length", String(len));
      status = 206;
    } else {
      headers.set("Content-Length", String(obj.size));
    }
    return new Response(request.method === "HEAD" ? null : obj.body, { status, headers });
  },
};

function text(body, status) {
  return new Response(body, { status, headers: { ...CORS, "Content-Type": "text/plain" } });
}
