/**
 * A stand-in for the judge. It fails on the first explanation it is asked about, and
 * gives every other one a B.
 */
import { createServer } from "node:http";
import { text } from "node:stream/consumers";

const answers = {
  grade: {
    type: "score",
    score: 1.9,
    probabilities: { "0": 0.1, "1": 0.1, "2": 0.6, "3": 0.2 },
  },
  same_grounds: { type: "noul", noul: 0.9 },
  same_section: { type: "noul", noul: 0.2 },
};
const usage = { input_tokens: 300, output_tokens: 3, cost: 0.001 };
const grade = { id: "1", object: "decisions", model: "", answers, usage };
const failure = { error: { code: 500, message: "The judge is away." } };
let asked = 0;

createServer((request, response) => {
  if (request.method === "GET") {
    response.end();
    return;
  }
  void text(request).then(() => {
    asked += 1;
    const [status, reply] = asked === 1 ? [500, failure] : [200, grade];
    response.writeHead(status, { "Content-Type": "application/json" });
    response.end(JSON.stringify(reply));
  });
}).listen(8005, "127.0.0.1");
