import { DurableObject } from "cloudflare:workers";

// Secrets/vars set with `wrangler secret put` and forwarded to the Flask container.
const PASSTHROUGH = [
  "SECRET_KEY",
  "DATABASE_URL",
  "R2_BUCKET",
  "R2_ACCOUNT_ID",
  "R2_ACCESS_KEY_ID",
  "R2_SECRET_ACCESS_KEY",
  "FLASK_CORS_ORIGINS",
  "TOKEN_TTL_SECONDS",
] as const;

const PORT = 8000;
const INACTIVITY_TIMEOUT_MS = 10 * 60 * 1000;

interface Env {
  PORTAL: DurableObjectNamespace<PortalContainer>;
  [key: string]: unknown;
}

export class PortalContainer extends DurableObject<Env> {
  private starting: Promise<void> | undefined;

  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    if (ctx.container?.running) {
      void ctx.blockConcurrencyWhile(() =>
        ctx.container!.setInactivityTimeout(INACTIVITY_TIMEOUT_MS),
      );
    }
  }

  async fetch(request: Request): Promise<Response> {
    this.starting ??= this.startAndWait().finally(() => {
      this.starting = undefined;
    });
    await this.starting;
    const url = new URL(request.url);
    const proto = url.protocol.replace(":", "");
    url.protocol = "http:";
    url.host = "container";
    const forwarded = new Request(url, request);
    forwarded.headers.delete("host");
    forwarded.headers.set("X-Forwarded-Proto", proto);
    return this.ctx.container!.getTcpPort(PORT).fetch(forwarded);
  }

  private async startAndWait(): Promise<void> {
    const container = this.ctx.container!;
    if (!container.running) {
      const env: Record<string, string> = { APP_ENV: "production", TRUST_PROXY: "1" };
      for (const k of PASSTHROUGH) {
        const v = this.env[k];
        if (typeof v === "string") env[k] = v;
      }
      container.start({
        image: container.images.base,
        // Internet access is required to reach the external database and R2.
        enableInternet: true,
        env,
      });
    }
    await container.setInactivityTimeout(INACTIVITY_TIMEOUT_MS);
    const port = container.getTcpPort(PORT);
    for (let i = 0; i < 150; i++) {
      try {
        const res = await port.fetch("http://container/api/health", {
          signal: AbortSignal.timeout(1000),
        });
        await res.body?.cancel();
        if (res.ok) return;
      } catch {
        /* not listening yet */
      }
      await scheduler.wait(200);
    }
    throw new Error("Container did not become ready on port 8000");
  }
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    // A single named instance: all traffic goes to one container.
    return env.PORTAL.getByName("portal").fetch(request);
  },
};
