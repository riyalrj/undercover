import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { getInstructions, useApi } from "./api";
import { Problem } from "./Problem";

function Part({ text }: Readonly<{ text: string }>) {
  return (
    <article className="panel prose">
      <Markdown
        remarkPlugins={[remarkGfm]}
        components={{ h1: "h2", h2: "h3", h3: "h4" }}
      >
        {text}
      </Markdown>
    </article>
  );
}

export function InstructionsPage() {
  const { data, error } = useApi(getInstructions);
  return (
    <>
      <title>Agent instructions | UnderCover</title>
      <h1>Agent instructions</h1>
      <p className="lead">
        This is everything the agent is told, first for running the queue and
        then for working a claim. You can read it here, and it can&apos;t be
        changed from this page.
      </p>
      <Problem message={error} />
      {data && (
        <>
          <Part text={data.queue} />
          <Part text={data.claim} />
        </>
      )}
    </>
  );
}
