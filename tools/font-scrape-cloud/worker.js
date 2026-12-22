import { DurableObject, WorkerEntrypoint } from "cloudflare:workers";

const runPattern = /^[a-z0-9][a-z0-9-]{0,63}$/;

export class DataGateway extends WorkerEntrypoint {
  async fetch(request) {
    const key = new URL(request.url).pathname.slice(1);
    if (!key || key.includes("..") || !/^[a-zA-Z0-9/_\-.]+$/.test(key)) {
      return new Response("Invalid key", {status: 400});
    }
    if (request.method === "GET" && /^[a-z0-9-]+\/results$/.test(key)) {
      const keys = [];
      let cursor;
      do {
        const page = await this.env.DATA.list({prefix: key + "/", cursor, limit: 1000});
        keys.push(...page.objects.map(object => object.key.split("/").pop()));
        cursor = page.truncated ? page.cursor : undefined;
      } while (cursor);
      return Response.json(keys);
    }
    if (request.method === "GET") {
      const object = await this.env.DATA.get(key);
      return object ? new Response(object.body) : new Response(null, {status: 404});
    }
    if (request.method === "PUT") {
      await this.env.DATA.put(key, request.body);
      return new Response("Saved");
    }
    return new Response("Method not allowed", {status: 405});
  }
}

export class FontRunner extends DurableObject {
  async alarm() {
    const container = this.ctx.container;
    if (container?.running) {
      await container.setInactivityTimeout(5 * 60 * 1000);
      await this.ctx.storage.setAlarm(Date.now() + 60 * 1000);
    }
  }

  async fetch(request) {
    const container = this.ctx.container;
    if (!container.running) {
      await container.interceptOutboundHttp("data.internal", this.ctx.exports.DataGateway({props: {}}));
      container.start({
        image: container.images.base,
        instance: "standard-3",
        enableInternet: true
      });
    }
    await container.setInactivityTimeout(5 * 60 * 1000);
    await this.ctx.storage.setAlarm(Date.now() + 60 * 1000);
    let response;
    for (let attempt = 0; attempt < 90; attempt++) {
      try {
        response = await container.getTcpPort(8080).fetch(request);
        break;
      } catch {
        await new Promise(resolve => setTimeout(resolve, 1000));
      }
    }
    return response || new Response("Container startup timed out", {status: 503});
  }
}

export default {
  async fetch(request, env) {
    if (!env.CONTROL_TOKEN || request.headers.get("Authorization") !== "Bearer " + env.CONTROL_TOKEN) {
      return new Response("Unauthorized", {status: 401});
    }
    const url = new URL(request.url);
    const [action, run, ...rest] = url.pathname.slice(1).split("/");
    if (!runPattern.test(run || "")) return new Response("Invalid run", {status: 400});
    if (action === "seed" && request.method === "PUT" && !rest.length) {
      await env.DATA.put(run + "/seed.json", request.body);
      return new Response("Seed saved");
    }
    if (action === "status" && request.method === "GET" && !rest.length) {
      const obj = await env.DATA.get(run + "/status.json");
      return obj ? new Response(obj.body, {headers: {"Content-Type": "application/json"}})
                 : new Response("No status", {status: 404});
    }
    if (action === "manifest" && request.method === "GET" && !rest.length) {
      const listing = await env.DATA.list({
        prefix: run + "/results/",
        cursor: url.searchParams.get("cursor") || undefined,
        limit: 1000
      });
      return Response.json({
        keys: listing.objects.map(object => object.key.split("/").pop()),
        cursor: listing.truncated ? listing.cursor : null
      });
    }
    if (action === "results" && request.method === "GET" && rest.length === 1) {
      const key = rest[0];
      if (!/^[a-z0-9][a-z0-9-]*\.zip$/.test(key)) return new Response("Invalid result", {status: 400});
      const obj = await env.DATA.get(run + "/results/" + key);
      return obj ? new Response(obj.body) : new Response("Not found", {status: 404});
    }
    if ((action === "run" || action === "stop") && request.method === "POST" && !rest.length) {
      const forwarded = new Request("http://container/" + action + "/" + run + url.search, {method: "POST"});
      return env.RUNNER.get(env.RUNNER.idFromName("main")).fetch(forwarded);
    }
    return new Response("Not found", {status: 404});
  }
};
