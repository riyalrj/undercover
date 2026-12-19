/**
 * A stand-in for Supabase Auth. It signs in anyone who has the right password, with a
 * key of its own, and serves the public key that checks its tokens.
 */
import { generateKeyPairSync, sign } from "node:crypto";
import { createServer } from "node:http";
import { text } from "node:stream/consumers";

const PASSWORD = "end-to-end";
const HOUR = 3600;
const { privateKey, publicKey } = generateKeyPairSync("ec", {
  namedCurve: "P-256",
});

const encode = (part: object) =>
  Buffer.from(JSON.stringify(part)).toString("base64url");

function session(email: string) {
  const now = Math.floor(Date.now() / 1000);
  const claims = { aud: "authenticated", email, iat: now, exp: now + HOUR };
  const signed = `${encode({ alg: "ES256", kid: "ours" })}.${encode(claims)}`;
  const signature = sign("sha256", Buffer.from(signed), {
    key: privateKey,
    dsaEncoding: "ieee-p1363",
  });
  return {
    access_token: `${signed}.${signature.toString("base64url")}`,
    token_type: "bearer",
    expires_in: HOUR,
    expires_at: claims.exp,
    refresh_token: email,
    user: { id: email, email },
  };
}

function answer(path: string, body: string): [number, object?] {
  if (path.endsWith("/jwks.json")) {
    const key = publicKey.export({ format: "jwk" });
    return [200, { keys: [{ ...key, kid: "ours", alg: "ES256", use: "sig" }] }];
  }
  if (!path.startsWith("/auth/v1/token")) return [204];
  const asked = JSON.parse(body) as Record<string, string>;
  if (asked.refresh_token) return [200, session(asked.refresh_token)];
  if (asked.password === PASSWORD) return [200, session(asked.email)];
  const refusal = { error_code: "invalid_credentials", msg: "No such sign-in" };
  return [400, { code: 400, ...refusal }];
}

createServer((request, response) => {
  // The browser asks first, as the dashboard is at another address.
  response.setHeader("Access-Control-Allow-Origin", "*");
  response.setHeader("Access-Control-Allow-Methods", "*");
  response.setHeader(
    "Access-Control-Allow-Headers",
    request.headers["access-control-request-headers"] ?? "*",
  );
  if (request.method === "OPTIONS") {
    response.writeHead(204).end();
    return;
  }
  void text(request).then((body) => {
    const [status, reply] = answer(request.url ?? "", body);
    response.writeHead(status, { "Content-Type": "application/json" });
    response.end(reply && JSON.stringify(reply));
  });
}).listen(8004, "127.0.0.1");
