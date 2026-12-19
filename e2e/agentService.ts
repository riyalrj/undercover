/**
 * A stand-in for the agent's service. It accepts whatever the backend asks of it, and
 * lists what it was asked at GET /asked.
 */
import { createServer } from "node:http";
import { text } from "node:stream/consumers";

const asked: string[] = [];

createServer((request, response) => {
  if (request.method === "GET") {
    response.end(JSON.stringify(asked));
    return;
  }
  void text(request).then((body) => {
    asked.push(`${request.url ?? ""} ${body}`.trim());
    response.writeHead(202).end();
  });
}).listen(8003, "127.0.0.1");
