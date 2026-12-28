
import { WorkerEntrypoint } from "cloudflare:workers";

interface Env {
  MY_BUCKET: R2Bucket;
  UPLOAD_TOKEN: string;
}

export default class extends WorkerEntrypoint<Env> {
  async fetch(request: Request): Promise<Response> {
    const url = new URL(request.url);
    let key: string;
    try {
      key = decodeURIComponent(url.pathname.slice(1));
    } catch {
      return new Response("Invalid filename encoding", { status: 400 });
    }
    const action = url.searchParams.get("action");

    if (
      !key ||
      key.length > 255 ||
      key.includes("/") ||
      key.includes("\\") ||
      key === "." ||
      key === ".."
    ) {
      return new Response("Invalid filename", { status: 400 });
    }

    if (
      request.headers.get("Authorization") !==
      `Bearer ${this.env.UPLOAD_TOKEN}`
    ) {
      return new Response("Unauthorized", { status: 401 });
    }

    const bucket = this.env.MY_BUCKET;

    try {
      if (request.method === "GET" && action === "mpu-check") {
        const object = await bucket.head(key);

        if (!object) {
          return new Response(null, { status: 404 });
        }

        return Response.json({
          exists: true,
          key: object.key,
          size: object.size,
          etag: object.httpEtag
        });
      }

      if (request.method === "POST" && action === "mpu-create") {
        const upload = await bucket.createMultipartUpload(key);

        return Response.json({
          key: upload.key,
          uploadId: upload.uploadId
        });
      }

      if (request.method === "PUT" && action === "mpu-uploadpart") {
        const uploadId = url.searchParams.get("uploadId");
        const partNumber = Number(url.searchParams.get("partNumber"));

        if (
          !uploadId ||
          !Number.isInteger(partNumber) ||
          partNumber < 1 ||
          partNumber > 10000 ||
          !request.body
        ) {
          return new Response("Invalid upload parameters", {
            status: 400
          });
        }

        const upload = bucket.resumeMultipartUpload(key, uploadId);
        const part = await upload.uploadPart(partNumber, request.body);

        return Response.json(part);
      }

      if (request.method === "POST" && action === "mpu-complete") {
        const uploadId = url.searchParams.get("uploadId");

        if (!uploadId) {
          return new Response("Missing uploadId", { status: 400 });
        }

        const body = await request.json<{
          parts: R2UploadedPart[];
        }>();

        if (!Array.isArray(body.parts) || body.parts.length === 0) {
          return new Response("Missing parts", { status: 400 });
        }

        const upload = bucket.resumeMultipartUpload(key, uploadId);
        const object = await upload.complete(body.parts);

        return Response.json({
          success: true,
          filename: object.key,
          size: object.size,
          etag: object.httpEtag
        });
      }

      if (request.method === "DELETE" && action === "mpu-abort") {
        const uploadId = url.searchParams.get("uploadId");

        if (!uploadId) {
          return new Response("Missing uploadId", { status: 400 });
        }

        const upload = bucket.resumeMultipartUpload(key, uploadId);
        await upload.abort();

        return Response.json({ success: true });
      }

      return new Response("Invalid action", { status: 400 });

    } catch (error) {
      return Response.json({
        error: error instanceof Error
          ? error.message
          : "Upload failed"
      }, { status: 500 });
    }
  }
}
